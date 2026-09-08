$(function () {
  $("#formSettings").on("submit", async (e) => {
    e.preventDefault();

    const formData = new FormData();
    formData.append("site_name", $("#siteName").val());
    formData.append("scrape_rate_limit_per_minute", $("#scrapeRateLimit").val());
    formData.append("default_search_provider", $("#defaultSearchProvider").val());

    const logoFile = $("#logoFile")[0].files[0];
    const faviconFile = $("#faviconFile")[0].files[0];
    if (logoFile) formData.append("logo", logoFile);
    if (faviconFile) formData.append("favicon", faviconFile);

    const res = await adminFetch("/admin/data/settings", { method: "POST", body: formData });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Failed to save settings", true);
      return;
    }
    showToast("Settings saved. Reloading...");
    setTimeout(() => window.location.reload(), 700);
  });
});
