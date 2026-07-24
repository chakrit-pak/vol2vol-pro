() => {
  if (!window.Highcharts || !Array.isArray(window.Highcharts.charts)) {
    return { ok: false, reason: "Highcharts not found", charts: [] };
  }

  const charts = window.Highcharts.charts
    .filter(Boolean)
    .map((chart, chartIndex) => ({
      chartIndex,
      title: chart.title?.textStr || chart.options?.title?.text || null,
      subtitle: chart.subtitle?.textStr || chart.options?.subtitle?.text || null,
      series: (chart.series || []).map((s, seriesIndex) => ({
        seriesIndex,
        name: s.name,
        type: s.type,
        visible: s.visible,
        points: (s.points || []).map((p, pointIndex) => ({
          pointIndex,
          x: p.x,
          y: p.y,
          category: p.category ?? null,
          name: p.name ?? null,
          low: p.low ?? null,
          high: p.high ?? null
        }))
      }))
    }));

  return {
    ok: charts.length > 0,
    url: location.href,
    pageTitle: document.title,
    bodyText: document.body?.innerText?.slice(0, 30000) || "",
    charts
  };
}
