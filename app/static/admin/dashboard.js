$(function () {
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

    const categories = data.series.map((r) => r.date);
    const successes = data.series.map((r) => r.success);
    const failures = data.series.map((r) => r.failure);

    Highcharts.chart("hitsChart", {
      chart: {
        type: "area",
        style: { fontFamily: "inherit" },
        backgroundColor: "transparent",
      },
      title: { text: null },
      credits: { enabled: false },
      xAxis: {
        categories,
        labels: { style: { fontSize: "11px" } },
      },
      yAxis: {
        title: { text: null },
        allowDecimals: false,
        min: 0,
      },
      tooltip: { shared: true },
      legend: { align: "center", verticalAlign: "bottom" },
      plotOptions: {
        area: {
          marker: { radius: 2 },
          lineWidth: 2,
          fillOpacity: 0.15,
        },
      },
      series: [
        { name: "Success", data: successes, color: "#2563eb" },
        { name: "Failed", data: failures, color: "#dc2626" },
      ],
    });
  }

  async function loadSearchStats() {
    const from = $("#dateFrom").val();
    const to = $("#dateTo").val();
    const res = await adminFetch(`/admin/data/dashboard/search-stats?from=${from}&to=${to}`);
    if (!res.ok) {
      showToast("Failed to load search dashboard stats", true);
      return;
    }
    const data = await res.json();

    $("#searchStatTotal").text(data.total.toLocaleString("en-US"));
    $("#searchStatSuccess").text(data.success.toLocaleString("en-US"));
    $("#searchStatFailure").text(data.failure.toLocaleString("en-US"));

    const categories = data.series.map((r) => r.date);
    const successes = data.series.map((r) => r.success);
    const failures = data.series.map((r) => r.failure);

    Highcharts.chart("searchHitsChart", {
      chart: {
        type: "area",
        style: { fontFamily: "inherit" },
        backgroundColor: "transparent",
      },
      title: { text: null },
      credits: { enabled: false },
      xAxis: {
        categories,
        labels: { style: { fontSize: "11px" } },
      },
      yAxis: {
        title: { text: null },
        allowDecimals: false,
        min: 0,
      },
      tooltip: { shared: true },
      legend: { align: "center", verticalAlign: "bottom" },
      plotOptions: {
        area: {
          marker: { radius: 2 },
          lineWidth: 2,
          fillOpacity: 0.15,
        },
      },
      series: [
        { name: "Success", data: successes, color: "#16a34a" },
        { name: "Failed", data: failures, color: "#dc2626" },
      ],
    });
  }

  async function loadSocialStats() {
    const from = $("#dateFrom").val();
    const to = $("#dateTo").val();
    const res = await adminFetch(`/admin/data/dashboard/social-stats?from=${from}&to=${to}`);
    if (!res.ok) {
      showToast("Failed to load social stats", true);
      return;
    }
    const data = await res.json();

    $("#socialStatTotal").text(data.total.toLocaleString("en-US"));
    $("#socialStatSuccess").text(data.success.toLocaleString("en-US"));
    $("#socialStatFailure").text(data.failure.toLocaleString("en-US"));

    const categories = data.series.map((r) => r.date);
    const successes = data.series.map((r) => r.success);
    const failures = data.series.map((r) => r.failure);

    Highcharts.chart("socialHitsChart", {
      chart: {
        type: "area",
        style: { fontFamily: "inherit" },
        backgroundColor: "transparent",
      },
      title: { text: null },
      credits: { enabled: false },
      xAxis: {
        categories,
        labels: { style: { fontSize: "11px" } },
      },
      yAxis: {
        title: { text: null },
        allowDecimals: false,
        min: 0,
      },
      tooltip: { shared: true },
      legend: { align: "center", verticalAlign: "bottom" },
      plotOptions: {
        area: {
          marker: { radius: 2 },
          lineWidth: 2,
          fillOpacity: 0.15,
        },
      },
      series: [
        { name: "Success", data: successes, color: "#9333ea" },
        { name: "Failed", data: failures, color: "#dc2626" },
      ],
    });
  }

  $("#btnApplyRange").on("click", () => {
    loadStats();
    loadSearchStats();
    loadSocialStats();
  });
  loadStats();
  loadSearchStats();
  loadSocialStats();
});
