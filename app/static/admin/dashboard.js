$(function () {
  let chart = null;

  function toDateInputValue(d) {
    return d.toISOString().slice(0, 10);
  }

  function defaultRange() {
    const to = new Date();
    const from = new Date();
    from.setDate(from.getDate() - 13);
    return { from: toDateInputValue(from), to: toDateInputValue(to) };
  }

  const range = defaultRange();
  $("#dateFrom").val(range.from);
  $("#dateTo").val(range.to);

  async function loadStats() {
    const from = $("#dateFrom").val();
    const to = $("#dateTo").val();
    const res = await adminFetch(`/admin/data/dashboard/stats?from=${from}&to=${to}`);
    if (!res.ok) {
      showToast("Failed to load dashboard stats", true);
      return;
    }
    const data = await res.json();

    $("#statTotal").text(data.total.toLocaleString("en-US"));
    $("#statSuccess").text(data.success.toLocaleString("en-US"));
    $("#statFailure").text(data.failure.toLocaleString("en-US"));

    const labels = data.series.map((r) => r.date);
    const totals = data.series.map((r) => r.total);
    const failures = data.series.map((r) => r.failure);

    const ctx = document.getElementById("hitsChart").getContext("2d");
    if (chart) chart.destroy();
    chart = new Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Total Hits",
            data: totals,
            borderColor: "#111827",
            backgroundColor: "rgba(17, 24, 39, 0.10)",
            fill: true,
            tension: 0.35,
            pointRadius: 2,
          },
          {
            label: "Failed",
            data: failures,
            borderColor: "#dc2626",
            backgroundColor: "rgba(220, 38, 38, 0.08)",
            fill: true,
            tension: 0.35,
            pointRadius: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { position: "bottom" } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    });
  }

  $("#btnApplyRange").on("click", loadStats);
  loadStats();
});
