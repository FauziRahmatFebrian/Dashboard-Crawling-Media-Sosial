$(function () {
  let searchSelect2Ready = false;

  function initSearchSelect2() {
    if (searchSelect2Ready) return;
    searchSelect2Ready = true;
    $("#pgCountry").select2({ width: "100%", placeholder: "Select country", dropdownParent: $("#pgSearchFields") });
    $("#pgLanguage").select2({ width: "100%", placeholder: "Select language", dropdownParent: $("#pgSearchFields") });
    $("#pgContext").select2({ width: "100%", placeholder: "Select context (optional)", allowClear: true, dropdownParent: $("#pgSearchFields") });
  }

  adminFetch("/admin/data/contexts/options").then(async (res) => {
    if (!res.ok) return;
    const contexts = await res.json();
    const select = $("#pgContext");
    select.empty().append('<option value=""></option>');
    contexts.forEach((c) => {
      const opt = $("<option></option>").attr("value", c.name).text(c.name);
      select.append(opt);
    });
    select.trigger("change");
  });

  adminFetch("/admin/data/search-countries").then(async (res) => {
    if (!res.ok) return;
    const countries = await res.json();
    const select = $("#pgCountry");
    countries.forEach((c) => {
      const opt = $("<option></option>").attr("value", c.code).text(`${c.name} (${c.code})`);
      if (c.is_default) opt.attr("selected", "selected");
      select.append(opt);
    });
    select.trigger("change");
  });

  adminFetch("/admin/data/search-languages").then(async (res) => {
    if (!res.ok) return;
    const languages = await res.json();
    const select = $("#pgLanguage");
    languages.forEach((l) => {
      const opt = $("<option></option>").attr("value", l.code).text(`${l.name} (${l.code})`);
      if (l.is_default) opt.attr("selected", "selected");
      select.append(opt);
    });
    select.trigger("change");
  });

  $("#pgMode").on("change", () => {
    const mode = $("#pgMode").val();
    $("#pgScrapeFields").toggle(mode === "scrape");
    $("#pgSearchFields").toggle(mode === "search");
    $("#pgSocialFields").toggle(mode === "social"); 

    $("#pgResultCard").hide();
    $("#pgSearchResultCard").hide();
    $("#pgSocialResultCard").hide(); 
    $("#pgStatus").text("");
    
    if (mode === "social") {
        $("#pgSocialPlatform").trigger("change");
    }
    
    if (mode === "search") initSearchSelect2();
  });

  $("#btnPgSearch").on("click", async () => {
    const apiKey = $("#pgApiKey").val().trim();
    const query = $("#pgQuery").val().trim();
    const contextVal = $("#pgContext").val();
    const context = contextVal ? contextVal.trim() : null;
    const country = $("#pgCountry").val();
    const language = $("#pgLanguage").val();
    const num = parseInt($("#pgNum").val(), 10) || 10;
    const page = parseInt($("#pgPage").val(), 10) || 1;

    if (!apiKey) {
      showToast("Enter an API key first", true);
      return;
    }
    if (!query) {
      showToast("Enter a search query first", true);
      return;
    }

    $("#btnPgSearch").prop("disabled", true).text("Processing...");
    $("#pgStatus").text("Searching...").css("color", "var(--muted)");
    $("#pgSearchResultCard").hide();

    const searchPayload = { query, num, country, language, page };
    if (context) searchPayload.context = context;

    try {
      const res = await fetch("/search-google", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-API-Key": apiKey,
        },
        body: JSON.stringify(searchPayload),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        let msg = data.detail || "Failed to fetch search results";
        if (res.status === 401) msg = "Invalid or revoked API key";
        if (res.status === 403) msg = data.detail || "Access denied (IP blocked)";
        if (res.status === 429) msg = data.detail || "Rate limit reached, try again later";
        $("#pgStatus").text(msg).css("color", "var(--danger)");
        return;
      }

      const results = Array.isArray(data) ? data : [];
      $("#pgStatus").text(`Success. ${results.length} result(s).`).css("color", "var(--success)");

      const container = $("#pgSearchResults").empty();
      if (!results.length) {
        container.append('<p style="color:var(--muted);">No results.</p>');
      } else {
        results.forEach((r) => {
          container.append(`
            <div style="padding:12px 0; border-bottom:1px solid var(--border);">
              <div style="font-weight:600; margin-bottom:4px;"><a href="${r.link}" target="_blank" rel="noopener">${escapeHtml(r.title || "-")}</a></div>
              <div style="font-size:12.5px; color:var(--muted); word-break:break-all; margin-bottom:4px;">${escapeHtml(r.link || "-")}</div>
              <div style="font-size:13.5px; line-height:1.5;">${escapeHtml(r.description || "-")}</div>
            </div>
          `);
        });
      }
      $("#pgSearchResultCard").show();
    } catch (e) {
      $("#pgStatus").text("A network error occurred").css("color", "var(--danger)");
    } finally {
      $("#btnPgSearch").prop("disabled", false).text("Search");
    }
  });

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

  $("#pgSocialPlatform").on("change", () => {
    $("#pgSocialResultCard").hide();
    $("#pgSocialJson").text("");
    $("#pgStatus").text("");
    const platform = $("#pgSocialPlatform").val();
    let placeholderTxt = "Masukkan username atau URL...";
    
    const tipeSelect = $("#pgSocialTipe");
    tipeSelect.empty(); 

    if (platform === "facebook") {
        placeholderTxt = "e.g. jeand.dev atau https://facebook.com/jeand.dev";
        tipeSelect.append('<option value="profile" selected>Profile</option>');
        tipeSelect.append('<option value="posts">Posts / Posting</option>');
        tipeSelect.append('<option value="friend">Friend</option>');
    } 
    else if (platform === "instagram") {
        placeholderTxt = "e.g. jennierubyjane atau https://instagram.com/jennierubyjane";
        tipeSelect.append('<option value="profile" selected>Profile</option>');
        tipeSelect.append('<option value="following">Following</option>');
        tipeSelect.append('<option value="followers">Followers</option>');
        tipeSelect.append('<option value="posts">Posts</option>');
    } 
    else if (platform === "x") {
        placeholderTxt = "e.g. elonmusk atau https://x.com/elonmusk";
        tipeSelect.append('<option value="profile" selected>Profile</option>');
        tipeSelect.append('<option value="following">Following</option>');
        tipeSelect.append('<option value="followers">Followers</option>');
        tipeSelect.append('<option value="posts">Posts</option>');
    }
    else if (platform === "linkedin") {
        placeholderTxt = "e.g. williamhgates atau https://linkedin.com/in/williamhgates/recent-activity/all/";
        tipeSelect.append('<option value="profile" selected>Profile</option>');
        tipeSelect.append('<option value="posting">Posting (All Activity)</option>');
        tipeSelect.append('<option value="komentar">Komentar (Comments)</option>');
        tipeSelect.append('<option value="video">Video</option>');
        tipeSelect.append('<option value="gambar">Gambar (Images)</option>');
        tipeSelect.append('<option value="article">Article</option>');
        tipeSelect.append('<option value="newslater">Newsletter</option>');
        tipeSelect.append('<option value="dokument">Dokumen (Documents)</option>');
        tipeSelect.append('<option value="reaction">Reaction</option>');
    } 
    else if (platform === "tiktok") {
        placeholderTxt = "e.g. prabowo atau https://www.tiktok.com/@scout2015/video/6718335390845095173";
        tipeSelect.append('<option value="profile" selected>Profile</option>');
        tipeSelect.append('<option value="posts">Posts / Posting</option>');
        tipeSelect.append('<option value="post_detail">Post Detail (Video URL)</option>');
    }
    
    $("#pgSocialUsername").attr("placeholder", placeholderTxt);
    tipeSelect.trigger("change"); // Trigger logic limit box
  });

  $("#pgSocialTipe").on("change", () => {
    const val = $("#pgSocialTipe").val();
    if (val && !["profile", "post_detail", "detail"].includes(val)) {
      $("#pgSocialLimitGroup").show();
    } else {
      $("#pgSocialLimitGroup").hide();
    }
  });

  $("#btnPgSocialScrape").on("click", async () => {
    const apiKey = $("#pgApiKey").val().trim();
    const platform = $("#pgSocialPlatform").val();
    const tipe = $("#pgSocialTipe").val();
    const username = $("#pgSocialUsername").val().trim();
    const limit_count = parseInt($("#pgSocialLimit").val(), 10) || 10;

    if (!apiKey) {
      showToast("Enter an API key first", true);
      return;
    }
    if (!username) {
      showToast("Enter a username or URL first", true);
      return;
    }

    $("#btnPgSocialScrape").prop("disabled", true).text("Processing...");
    $("#pgStatus").text(`Scraping ${platform} ${tipe}...`).css("color", "var(--muted)");
    $("#pgSocialResultCard").hide();

    try {
      const res = await fetch("/scrape-social-media", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-API-Key": apiKey,
        },
        body: JSON.stringify({ platform, tipe, username, limit_count }),
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        let msg = data.detail || "Failed to fetch social media profile";
        if (res.status === 401) msg = "Invalid or revoked API key";
        if (res.status === 403) msg = data.detail || "Access denied (IP blocked)";
        if (res.status === 429) msg = data.detail || "Rate limit reached, try again later";
        $("#pgStatus").text(msg).css("color", "var(--danger)");
        return;
      }

      $("#pgStatus").text("Success.").css("color", "var(--success)");
      
      $("#pgSocialJson").text(JSON.stringify(data.data, null, 2));

      $("#pgSocialResultCard").show();
    } catch (e) {
      $("#pgStatus").text("A network error occurred").css("color", "var(--danger)");
    } finally {
      $("#btnPgSocialScrape").prop("disabled", false).text("Scrape Data");
    }
  });
});