// Grafik verisi sayfadaki tablolardan okunur; tablo aynı zamanda grafiğin erişilebilir hâlidir.
const styles = getComputedStyle(document.documentElement);
const color = (name) => styles.getPropertyValue(name).trim();

function drawBars(canvas) {
  const rows = [...document.querySelectorAll(`#${canvas.dataset.table} tbody tr`)];
  const isPercent = canvas.dataset.unit === "percent";
  const format = (value) => (isPercent ? `%${Math.round(value)}` : `${value} randevu`);

  new Chart(canvas, {
    type: "bar",
    data: {
      labels: rows.map((row) => row.cells[0].textContent.trim()),
      datasets: [
        {
          data: rows.map((row) => Number(row.cells[1].dataset.value)),
          backgroundColor: color("--primary"),
          hoverBackgroundColor: color("--primary-dark"),
          borderRadius: 4,
          maxBarThickness: 32,
        },
      ],
    },
    options: {
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          displayColors: false,
          callbacks: { label: (item) => format(item.parsed.y) },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: color("--muted") } },
        y: {
          beginAtZero: true,
          max: isPercent ? 100 : undefined,
          border: { display: false },
          grid: { color: color("--border") },
          ticks: {
            color: color("--muted"),
            precision: 0,
            maxTicksLimit: 6,
            callback: (value) => (isPercent ? `%${value}` : value),
          },
        },
      },
    },
  });
}

// CDN'e ulaşılamazsa grafik yerine tablolar açılır.
if (window.Chart) {
  document.querySelectorAll("canvas[data-table]").forEach(drawBars);
} else {
  document.querySelectorAll(".chart-box").forEach((box) => box.remove());
  document.querySelectorAll("details.chart-data").forEach((item) => (item.open = true));
}
