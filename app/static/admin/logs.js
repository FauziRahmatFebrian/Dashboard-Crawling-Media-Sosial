function statusBadge(status) {
  if (status === "success") return '<span class="badge badge-success">Success</span>';
  if (status === "blocked") return '<span class="badge badge-danger">Blocked</span>';
  if (status === "rate_limited") return '<span class="badge badge-danger">Rate Limited</span>';
  return '<span class="badge badge-danger">Error</span>';
}

function sourceBadge(source) {
  return source === "playground"
    ? '<span class="badge badge-muted">Playground</span>'
    : '<span class="badge badge-muted">API</span>';
}

$(function () {
  let currentIp = null;
  let currentLogId = null;

  const table = $("#logsTable").DataTable({
    processing: true,
    serverSide: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: {
      url: "/admin/data/logs",
      dataSrc: "data",
      data: (d) => {
        d.date_from = $("#logsDateFrom").val();
        d.date_to = $("#logsDateTo").val();
        d.api_key_id = $("#logsApiKey").val();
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
      { data: "url", className: "truncate", render: (v) => `<span class="truncate" title="${escapeHtml(v)}">${escapeHtml(v)}</span>` },
      { data: "status", render: statusBadge },
      { data: "duration_seconds", render: (v) => `${v.toFixed(2)}s` },
      { data: "source", render: sourceBadge },
      { data: "ip_address", className: "mono" },
      { data: "api_key_label" },
      { data: "created_at", render: fmtDate },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => `<div class="icon-btn-group"><button class="icon-btn icon-btn-accent" title="Detail" onclick="showLogDetail(${row.id})">${ICONS.eye}</button></div>`,
      },
    ],
  });

  bindCustomSearch(table, "logsSearch");

  adminFetch("/admin/data/keys/options").then(async (res) => {
    if (!res.ok) return;
    const keys = await res.json();
    const select = $("#logsApiKey");
    keys.forEach((k) => select.append(`<option value="${k.id}">${escapeHtml(k.label)}</option>`));
  });

  $("#logsDateFrom, #logsDateTo, #logsApiKey").on("change", () => table.draw());

  $("#btnLogsFilterReset").on("click", () => {
    $("#logsDateFrom").val("");
    $("#logsDateTo").val("");
    $("#logsApiKey").val("");
    table.draw();
  });

  window.showLogDetail = async (id) => {
    const res = await adminFetch(`/admin/data/logs/${id}`);
    if (!res.ok) {
      showToast("Failed to load detail", true);
      return;
    }
    const d = await res.json();
    currentIp = d.ip_address;
    currentLogId = d.id;

    $("#dStatus").html(statusBadge(d.status));
    $("#dDuration").text(`${d.duration_seconds.toFixed(2)}s`);
    $("#dMethod").text(d.extraction_method || "-");
    $("#dApiKey").text(d.api_key_label || "-");
    $("#dIp").html(d.ip_address ? `${escapeHtml(d.ip_address)}${d.ip_blocked ? ' <span class="badge badge-danger">Blocked</span>' : ""}` : "-");
    $("#dSource").html(sourceBadge(d.source));
    $("#dUrl").text(d.url);
    $("#dCreated").text(fmtDate(d.created_at));

    if (d.error_message) {
      $("#dError").text(d.error_message);
      $("#dErrorWrap").show();
    } else {
      $("#dErrorWrap").hide();
    }

    if (d.result_title || d.result_content) {
      $("#dTitle").text(d.result_title || "-");
      $("#dPublished").text(d.result_published_at || "-");
      $("#dUpdated").text(d.result_updated_at || "-");
      $("#dContent").text(d.result_content || "-");
      $("#dResultWrap").show();
    } else {
      $("#dResultWrap").hide();
    }

    $("#btnBlockThisIp").prop("disabled", !d.ip_address || d.ip_blocked).text(d.ip_blocked ? "IP Already Blocked" : "Block This IP");

    openModal("modalLogDetail");
  };

  $("#btnBlockThisIp").on("click", async () => {
    if (!currentIp || !currentLogId) return;
    const ok = await swalConfirm({
      title: "Block this IP?",
      text: `${currentIp} will no longer be able to call /scrape.`,
      confirmText: "Yes, block",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/logs/${currentLogId}/block-ip`, { method: "POST" });
    if (res.ok) {
      showToast(`IP ${currentIp} blocked`);
      closeModal("modalLogDetail");
    } else {
      showToast("Failed to block IP", true);
    }
  });
});

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str || "";
  return div.innerHTML;
}
