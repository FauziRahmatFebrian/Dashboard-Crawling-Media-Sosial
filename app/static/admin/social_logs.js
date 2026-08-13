function statusBadge(status) {
  if (status === "success") return '<span class="badge badge-success">Success</span>';
  if (status === "blocked") return '<span class="badge badge-danger">Blocked</span>';
  if (status === "rate_limited") return '<span class="badge badge-danger">Rate Limited</span>';
  return '<span class="badge badge-danger">Error</span>';
}

function sourceBadge(source) {
  return source.includes("playground")
    ? '<span class="badge badge-muted">Playground</span>'
    : '<span class="badge badge-muted">API</span>';
}

$(function () {
  let currentIp = null;
  let currentLogId = null;

  const table = $("#socialLogsTable").DataTable({
    processing: true,
    serverSide: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: {
      url: "/admin/data/social-logs",
      dataSrc: "data",
      data: (d) => {
        d.date_from = $("#logsDateFrom").val();
        d.date_to = $("#logsDateTo").val();
        d.api_key_id = $("#logsApiKey").val();
        d.platform = $("#logsPlatform").val();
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
      { data: "platform", render: (v) => `<b>${escapeHtml(v)}</b>` },
      { data: "tipe" },
      { data: "username", className: "truncate", render: (v) => `<span class="truncate" title="${escapeHtml(v)}">${escapeHtml(v)}</span>` },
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

  $("#logsDateFrom, #logsDateTo, #logsApiKey, #logsPlatform").on("change", () => table.draw());

  $("#btnLogsFilterReset").on("click", () => {
    $("#logsDateFrom").val("");
    $("#logsDateTo").val("");
    $("#logsApiKey").val("");
    $("#logsPlatform").val("");
    table.draw();
  });

  window.showLogDetail = async (id) => {
    const res = await adminFetch(`/admin/data/social-logs/${id}`);
    if (!res.ok) {
      showToast("Failed to load detail", true);
      return;
    }
    const d = await res.json();
    currentIp = d.ip_address;
    currentLogId = d.id;

    $("#dStatus").html(statusBadge(d.status));
    $("#dPlatform").text(d.platform);
    $("#dType").text(d.tipe);
    $("#dDuration").text(`${d.duration_seconds.toFixed(2)}s`);
    $("#dMethod").text(d.extraction_method || "-");
    $("#dApiKey").text(d.api_key_label || "-");
    $("#dIp").html(d.ip_address ? `${escapeHtml(d.ip_address)}${d.ip_blocked ? ' <span class="badge badge-danger">Blocked</span>' : ""}` : "-");
    $("#dSource").html(sourceBadge(d.source));
    $("#dUsername").text(d.username);
    $("#dLimit").text(d.limitCount || "-");
    $("#dCreated").text(fmtDate(d.created_at));

    if (d.error_message) {
      $("#dError").text(d.error_message);
      $("#dErrorWrap").show();
    } else {
      $("#dErrorWrap").hide();
    }

    if (d.result_json) {
      // Print JSON Format 
      $("#dContent").text(JSON.stringify(d.result_json, null, 2));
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
      text: `${currentIp} will no longer be able to call /scrape-social-media.`,
      confirmText: "Yes, block",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/social-logs/${currentLogId}/block-ip`, { method: "POST" });
    if (res.ok) {
      showToast(`IP ${currentIp} blocked`);
      closeModal("modalLogDetail");
    } else {
      showToast("Failed to block IP", true);
    }
  });
});