from __future__ import annotations

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "storage_state.json"
START_URL = "https://www.cmegroup.com/tools-information/quikstrike/vol2vol-expected-range.html"


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(viewport={"width": 1500, "height": 1000})
        page = await context.new_page()
        await page.goto(START_URL, wait_until="domcontentloaded", timeout=120000)

        print()
        print("1. Login CME/QuikStrike ด้วยตัวเองในหน้าต่าง Browser")
        print("2. เปิดหน้า Vol2Vol จนเห็นกราฟ")
        print("3. กลับมาหน้าต่างนี้แล้วกด Enter")
        input()

        await context.storage_state(path=str(STATE))
        print(f"Saved: {STATE}")
        print("ห้าม commit ไฟล์ storage_state.json ลง GitHub")
        print("ขั้นต่อไปให้ Base64 ไฟล์นี้แล้วใส่ GitHub Secret ชื่อ QS_STORAGE_STATE_B64")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
