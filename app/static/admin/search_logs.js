function searchStatusBadge(status) {
  if (status === "success") return '<span class="badge badge-success">Success</span>';
  if (status === "blocked") return '<span class="badge badge-danger">Blocked</span>';
  if (status === "rate_limited") return '<span class="badge badge-danger">Rate Limited</span>';
  return '<span class="badge badge-danger">Error</span>';
}

function providerBadge(provider) {
  return provider === "google"
    ? '<span class="badge badge-muted">Google Search API</span>'
    : '<span class="badge badge-muted">Serper API</span>';
}

$(function () {
  let currentIp = null;
  let currentLogId = null;

  const table = $("#searchLogsTable").DataTable({
    processing: true,
    serverSide: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: {
      url: "/admin/data/search-logs",
      dataSrc: "data",
      data: (d) => {
        d.date_from = $("#searchLogsDateFrom").val();
        d.date_to = $("#searchLogsDateTo").val();
        d.api_key_id = $("#searchLogsApiKey").val();
      },
    },
    order: [[0, "desc"]],
    columns: [
      {
        data: "id",
        width: "56px",
        render: (data, type, row, meta) =>
          type === "display" ? meta.settings._iDisplayStart + meta.row + 1 : data,
      },
      { data: "query", className: "truncate", render: (v) => `<span class="truncate" title="${escapeHtml(v)}">${escapeHtml(v)}</span>` },
      { data: "context", render: (v) => (v && v !== "-" ? `<span class="badge badge-muted">${escapeHtml(v)}</span>` : '<span style="color:var(--muted);">-</span>') },
      { data: "status", render: searchStatusBadge },
      { data: "provider", render: providerBadge },
      { data: "duration_seconds", render: (v) => `${(v || 0).toFixed(2)}s` },
      { data: "country", className: "mono" },
      { data: "num_results" },
      { data: "source", render: (v) => (v === "playground" ? '<span class="badge badge-muted">Playground</span>' : '<span class="badge badge-muted">API</span>') },
      { data: "ip_address", className: "mono" },
      { data: "api_key_label" },
      { data: "created_at", render: fmtDate },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => `<div class="icon-btn-group"><button class="icon-btn icon-btn-accent" title="Detail" onclick="showSearchLogDetail(${row.id})">${ICONS.eye}</button></div>`,
      },
    ],
  });

  bindCustomSearch(table, "searchLogsSearch");

  adminFetch("/admin/data/keys/options").then(async (res) => {
    if (!res.ok) return;
    const keys = await res.json();
    const select = $("#searchLogsApiKey");
    keys.forEach((k) => select.append(`<option value="${k.id}">${escapeHtml(k.label)}</option>`));
  });

  $("#searchLogsDateFrom, #searchLogsDateTo, #searchLogsApiKey").on("change", () => table.draw());

  $("#btnSearchLogsFilterReset").on("click", () => {
    $("#searchLogsDateFrom").val("");
    $("#searchLogsDateTo").val("");
    $("#searchLogsApiKey").val("");
    table.draw();
  });

  window.showSearchLogDetail = async (id) => {
    const res = await adminFetch(`/admin/data/search-logs/${id}`);
    if (!res.ok) {
      showToast("Failed to load detail", true);
      return;
    }
    const d = await res.json();
    currentIp = d.ip_address;
    currentLogId = d.id;

    $("#sdStatus").html(searchStatusBadge(d.status));
    $("#sdProvider").html(providerBadge(d.provider));
    $("#sdContext").text(d.context || "-");
    $("#sdDuration").text(`${(d.duration_seconds || 0).toFixed(2)}s`);
    $("#sdCountry").text(d.country || "-");
    $("#sdLanguage").text(d.language || "-");
    $("#sdNumPage").text(`${d.num || "-"} / ${d.page || "-"}`);
    $("#sdApiKey").text(d.api_key_label || "-");
    $("#sdIp").html(d.ip_address ? `${escapeHtml(d.ip_address)}${d.ip_blocked ? ' <span class="badge badge-danger">Blocked</span>' : ""}` : "-");
    $("#sdSource").text(d.source === "playground" ? "Playground" : "API");
    $("#sdQuery").text(d.query);
    $("#sdCreated").text(fmtDate(d.created_at));

    if (d.error_message) {
      $("#sdError").text(d.error_message);
      $("#sdErrorWrap").show();
    } else {
      $("#sdErrorWrap").hide();
    }

    if (d.result && d.result.length) {
      $("#sdResult").text(JSON.stringify(d.result, null, 2));
      $("#sdResultWrap").show();
    } else {
      $("#sdResultWrap").hide();
    }

    $("#btnSearchLogBlockIp").prop("disabled", !d.ip_address || d.ip_blocked).text(d.ip_blocked ? "IP Already Blocked" : "Block This IP");

    openModal("modalSearchLogDetail");
  };

  $("#btnSearchLogBlockIp").on("click", async () => {
    if (!currentIp || !currentLogId) return;
    const ok = await swalConfirm({
      title: "Block this IP?",
      text: `${currentIp} will no longer be able to call /search-google.`,
      confirmText: "Yes, block",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/search-logs/${currentLogId}/block-ip`, { method: "POST" });
    if (res.ok) {
      showToast(`IP ${currentIp} blocked`);
      closeModal("modalSearchLogDetail");
    } else {
      showToast("Failed to block IP", true);
    }
  });
});
