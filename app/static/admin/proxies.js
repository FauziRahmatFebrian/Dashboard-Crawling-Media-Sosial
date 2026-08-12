function proxyStatusBadge(status) {
  if (status === "active") return '<span class="badge badge-success">Active</span>';
  if (status === "error") return '<span class="badge badge-danger">Error</span>';
  return '<span class="badge badge-muted">Unknown</span>';
}

$(function () {
  const table = $("#proxiesTable").DataTable({
    processing: true,
    serverSide: true, // Server-side pagination and search
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: { url: "/admin/data/proxies", dataSrc: "data" },
    order: [[0, "desc"]],
    columns: [
      { data: "id", width: "56px" },
      { data: "provider", className: "font-weight-bold" },
      { data: "proxy", className: "mono" },
      { data: "status", render: proxyStatusBadge },
      { data: "created_at", render: (v) => (v ? fmtDate(v) : '-') },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => {
          let html = '<div class="icon-btn-group">';
          if (row.last_response) {
            html += `<button class="icon-btn icon-btn-accent" title="Last Response" onclick="showProxyResponse(${row.id})">${ICONS.eye}</button>`;
          }
          html += `<button class="icon-btn icon-btn-danger" title="Delete" onclick="deleteProxy(${row.id})">${ICONS.trash}</button>`;
          html += "</div>";
          return html;
        },
      },
    ],
  });

  bindCustomSearch(table, "proxiesSearch");

  let proxyResponses = {};
  table.on("draw", () => {
    const rows = table.rows({ page: "current" }).data().toArray();
    rows.forEach((r) => (proxyResponses[r.id] = r.last_response));
  });

  window.showProxyResponse = (id) => {
    $("#proxyResponseBody").text(proxyResponses[id] || "-");
    openModal("modalProxyResponse");
  };

  $("#btnNewProxy").on("click", () => {
    $("#formNewProxy")[0].reset();
    openModal("modalNewProxy");
  });

  $("#formNewProxy").on("submit", async (e) => {
    e.preventDefault();
    $("#btnSaveProxy").prop("disabled", true).text("Saving...");
    
    const body = new URLSearchParams({
      provider: $("#proxyProvider").val(),
      proxy: $("#proxyString").val()
    });

    try {
      const res = await adminFetch("/admin/data/proxies", { method: "POST", body });
      
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        showToast(err.detail || "Failed to add proxy", true);
        return;
      }
      closeModal("modalNewProxy");
      table.ajax.reload(null, false);
      showToast("Proxy added successfully");
    } finally {
      $("#btnSaveProxy").prop("disabled", false).text("Save");
    }
  });

  window.deleteProxy = async (id) => {
    const ok = await swalConfirm({
      title: "Delete this proxy?",
      text: "This action cannot be undone.",
      confirmText: "Yes, delete",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/proxies/${id}`, { method: "DELETE" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("Proxy deleted");
    } else {
      showToast("Failed to delete proxy", true);
    }
  };
});