$(function () {
  $("#btnPgExtract").on("click", async () => {
    const apiKey = $("#pgApiKey").val().trim();
    const url = $("#pgUrl").val().trim();

    if (!apiKey) {
      showToast("Enter an API key first", true);
      return;
    }
    if (!url) {
      showToast("Enter a URL first", true);
      return;
    }

    $("#btnPgExtract").prop("disabled", true).text("Processing...");
    $("#pgStatus").text("Fetching content...").css("color", "var(--muted)");
    $("#pgResultCard").hide();

    try {
      const res = await fetch("/scrape", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-API-Key": apiKey,
        },
        body: JSON.stringify({ url }),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        let msg = data.detail || "Failed to fetch content";
        if (res.status === 401) msg = "Invalid or revoked API key";
        if (res.status === 403) msg = data.detail || "Access denied (IP blocked)";
        if (res.status === 429) msg = data.detail || "Rate limit reached, try again later";
        $("#pgStatus").text(msg).css("color", "var(--danger)");
        return;
      }

      $("#pgStatus").text("Success.").css("color", "var(--success)");
      $("#pgTitle").text(data.title || "-");
      $("#pgPublished").text(data.published_at || "-");
      $("#pgUpdated").text(data.updated_at || "-");
      $("#pgContent").text(data.content || "-");

      $("#pgResultCard").show();
    } catch (e) {
      $("#pgStatus").text("A network error occurred").css("color", "var(--danger)");
    } finally {
      $("#btnPgExtract").prop("disabled", false).text("Extract");
    }
  });
});
