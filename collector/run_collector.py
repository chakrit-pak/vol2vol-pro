from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright, Page, Frame, Locator

from common import normalize_chart, save_json, safe_slug, utc_now

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DEBUG_DIR = ROOT / "debug"
PRODUCTS_PATH = ROOT / "config" / "products.json"
HIGHCHARTS_SCRIPT = (ROOT / "collector" / "highcharts.js").read_text(encoding="utf-8")
START_URL = os.getenv(
    "QS_START_URL",
    "https://www.cmegroup.com/tools-information/quikstrike/vol2vol-expected-range.html",
)


def write_storage_state_from_secret() -> Path:
    target = ROOT / ".runtime_storage_state.json"

    b64 = os.getenv("QS_STORAGE_STATE_B64", "").strip()
    raw = os.getenv("QS_STORAGE_STATE_JSON", "").strip()

    if b64:
        target.write_bytes(base64.b64decode(b64))
    elif raw:
        json.loads(raw)
        target.write_text(raw, encoding="utf-8")
    elif (ROOT / "storage_state.json").exists():
        target.write_text((ROOT / "storage_state.json").read_text(encoding="utf-8"), encoding="utf-8")
    else:
        raise RuntimeError(
            "Missing session. Set QS_STORAGE_STATE_B64 or QS_STORAGE_STATE_JSON."
        )

    return target


async def evaluate_all_frames(page: Page) -> list[tuple[Frame, dict[str, Any]]]:
    found = []
    for frame in page.frames:
        try:
            result = await frame.evaluate(HIGHCHARTS_SCRIPT)
            if result.get("ok"):
                found.append((frame, result))
        except Exception:
            continue
    return found


async def wait_for_highcharts(page: Page, timeout_seconds: int = 60) -> tuple[Frame, dict[str, Any]]:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    while asyncio.get_running_loop().time() < deadline:
        found = await evaluate_all_frames(page)
        if found:
            return max(
                found,
                key=lambda pair: sum(
                    len(s.get("points", []))
                    for chart in pair[1].get("charts", [])
                    for s in chart.get("series", [])
                ),
            )
        await asyncio.sleep(1)
    raise RuntimeError("Highcharts not found in any frame")


async def visible_first(locator: Locator, limit: int = 30) -> Locator | None:
    try:
        count = await locator.count()
        for i in range(min(count, limit)):
            item = locator.nth(i)
            if await item.is_visible():
                return item
    except Exception:
        pass
    return None


async def click_text_any_frame(page: Page, texts: list[str], exact: bool = True) -> bool:
    for frame in page.frames:
        for text in texts:
            candidates = [
                frame.get_by_text(text, exact=exact),
                frame.locator("button,a,li,div,span,label").filter(
                    has_text=re.compile(rf"^\s*{re.escape(text)}\s*$", re.I)
                ),
            ]
            for candidate in candidates:
                item = await visible_first(candidate)
                if item:
                    try:
                        await item.scroll_into_view_if_needed()
                        await item.click(timeout=7000)
                        return True
                    except Exception:
                        continue
    return False


async def fill_product_search(page: Page, terms: list[str]) -> bool:
    # Strategy 1: Click a visible product dropdown/button first.
    await click_text_any_frame(
        page,
        ["Product", "Select Product", "Choose Product", "Products"],
        exact=False,
    )
    await asyncio.sleep(1)

    for frame in page.frames:
        # Strategy 2: comboboxes and search inputs.
        selectors = [
            "input[placeholder*='product' i]",
            "input[placeholder*='search' i]",
            "input[aria-label*='product' i]",
            "[role='combobox'] input",
            "select",
        ]
        for selector in selectors:
            try:
                loc = frame.locator(selector)
                count = await loc.count()
                for i in range(min(count, 20)):
                    item = loc.nth(i)
                    if not await item.is_visible():
                        continue

                    tag = await item.evaluate("(el) => el.tagName.toLowerCase()")
                    for term in terms:
                        try:
                            if tag == "select":
                                options = await item.locator("option").all_text_contents()
                                match = next((o for o in options if term.lower() in o.lower()), None)
                                if match:
                                    await item.select_option(label=match)
                                    return True
                            else:
                                await item.fill(term)
                                await asyncio.sleep(1)
                                if await click_text_any_frame(page, [term], exact=False):
                                    return True
                                await item.press("ArrowDown")
                                await item.press("Enter")
                                return True
                        except Exception:
                            continue
            except Exception:
                continue

    # Strategy 3: Directly click the product name if already visible.
    return await click_text_any_frame(page, terms, exact=False)


async def select_nearest_expiration(page: Page) -> bool:
    await click_text_any_frame(
        page,
        ["Expiration", "Select Expiration", "Expiry", "Contract"],
        exact=False,
    )
    await asyncio.sleep(1)

    # Prefer a select element whose surrounding content suggests expiration.
    for frame in page.frames:
        try:
            selects = frame.locator("select")
            for i in range(min(await selects.count(), 20)):
                select = selects.nth(i)
                if not await select.is_visible():
                    continue
                options = await select.locator("option").all()
                for opt in options:
                    value = await opt.get_attribute("value")
                    text = (await opt.inner_text()).strip()
                    if value and text and not re.search(r"select|choose", text, re.I):
                        await select.select_option(value=value)
                        return True
        except Exception:
            continue

    # Click first visible menu item resembling a dated contract.
    date_pattern = re.compile(
        r"(20\d{2}|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)",
        re.I,
    )
    for frame in page.frames:
        try:
            loc = frame.locator("[role='option'],li,a,button,div").filter(has_text=date_pattern)
            item = await visible_first(loc, limit=80)
            if item:
                await item.click(timeout=7000)
                return True
        except Exception:
            continue

    # Expiration may already be selected by default.
    return True


async def click_mode(page: Page, mode: str) -> None:
    aliases = {
        "Intraday": ["Intraday"],
        "OI": ["OI", "Open Interest"],
        "OI Change": ["OI Change", "Open Interest Change"],
    }[mode]

    if not await click_text_any_frame(page, aliases, exact=True):
        if not await click_text_any_frame(page, aliases, exact=False):
            raise RuntimeError(f"Mode control not found: {mode}")


async def save_debug(page: Page, name: str) -> None:
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=str(DEBUG_DIR / f"{safe_slug(name)}.png"), full_page=True)
    html = await page.content()
    (DEBUG_DIR / f"{safe_slug(name)}.html").write_text(html, encoding="utf-8")


async def collect_product(page: Page, product: dict[str, Any], modes: list[str]) -> dict[str, Any]:
    symbol = product["symbol"]
    terms = product["product_search_terms"]

    print(f"Selecting product: {symbol}")
    if not await fill_product_search(page, terms):
        raise RuntimeError(f"Could not select product {symbol}")

    await asyncio.sleep(4)
    await select_nearest_expiration(page)
    await asyncio.sleep(4)

    results: dict[str, Any] = {
        "symbol": symbol,
        "updated_at_utc": utc_now(),
        "modes": {},
    }

    for mode in modes:
        print(f"Collecting {symbol} {mode}")
        await click_mode(page, mode)
        await asyncio.sleep(5)
        _frame, raw = await wait_for_highcharts(page)
        dataset = normalize_chart(raw, symbol, mode)

        key = {
            "Intraday": "intraday",
            "OI": "oi",
            "OI Change": "oi_change",
        }[mode]

        results["modes"][key] = dataset
        save_json(DATA_DIR / symbol / f"{key}.json", dataset)

    summary = {
        "schema_version": 1,
        "symbol": symbol,
        "updated_at_utc": results["updated_at_utc"],
        "intraday": results["modes"].get("intraday", {}).get("metrics", {}),
        "open_interest": results["modes"].get("oi", {}).get("metrics", {}),
        "oi_change": results["modes"].get("oi_change", {}).get("metrics", {}),
        "chart_titles": {
            k: v.get("chart_title")
            for k, v in results["modes"].items()
        },
    }
    save_json(DATA_DIR / f"{symbol}.json", summary)
    return summary


async def main() -> None:
    config = json.loads(PRODUCTS_PATH.read_text(encoding="utf-8"))
    products = [p for p in config["products"] if p.get("enabled", True)]
    modes = config["modes"]
    state_path = write_storage_state_from_secret()

    DATA_DIR.mkdir(exist_ok=True)

    run_summary: dict[str, Any] = {
        "started_at_utc": utc_now(),
        "success": [],
        "errors": [],
    }

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--disable-dev-shm-usage",
                "--no-sandbox",
                "--disable-setuid-sandbox",
            ],
        )
        context = await browser.new_context(
            storage_state=str(state_path),
            viewport={"width": 1600, "height": 1200},
            locale="en-US",
        )
        page = await context.new_page()

        try:
            await page.goto(START_URL, wait_until="domcontentloaded", timeout=120000)
            await asyncio.sleep(8)

            body_text = (await page.locator("body").inner_text()).lower()
            if "access to quikstrike has been denied" in body_text:
                raise RuntimeError("QuikStrike access denied")
            if "sign in" in body_text and "quikstrike" not in body_text:
                print("Warning: page may require a fresh login session")

            for product in products:
                try:
                    summary = await collect_product(page, product, modes)
                    run_summary["success"].append(summary)
                except Exception as exc:
                    run_summary["errors"].append({
                        "symbol": product["symbol"],
                        "error": str(exc),
                    })
                    await save_debug(page, f"{product['symbol']}_failure")
                    print(f"ERROR {product['symbol']}: {exc}", file=sys.stderr)

        finally:
            await context.close()
            await browser.close()

    run_summary["finished_at_utc"] = utc_now()
    save_json(DATA_DIR / "run_summary.json", run_summary)

    if run_summary["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
