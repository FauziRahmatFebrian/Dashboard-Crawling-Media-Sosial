function tokenStatusBadge(status) {
  if (status === "active") return '<span class="badge badge-success">Active</span>';
  if (status === "expired") return '<span class="badge badge-danger">Expired</span>';
  if (status === "error") return '<span class="badge badge-danger">Error</span>';
  return '<span class="badge badge-muted">Unknown</span>';
}

$(function () {
  const table = $("#tokensTable").DataTable({
    processing: true,
    serverSide: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: { url: "/admin/data/google-tokens", dataSrc: "data" },
    order: [[0, "desc"]],
    columns: [
      { data: "id", width: "56px" },
      { data: "label" },
      { data: "api_key_preview", className: "mono" },
      { data: "cx", className: "mono" },
      { data: "status", render: tokenStatusBadge },
      {
        data: "is_active",
        render: (v) =>
          v ? '<span class="badge badge-success">Enabled</span>' : '<span class="badge badge-danger">Disabled</span>',
      },
      { data: "created_at", render: fmtDate },
      { data: "last_used_at", render: (v) => (v ? fmtDate(v) : '<span class="badge badge-muted">Never</span>') },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => {
          let html = '<div class="icon-btn-group">';
          if (row.last_response) {
            html += `<button class="icon-btn icon-btn-accent" title="Last Response" onclick="showTokenResponse(${row.id})">${ICONS.eye}</button>`;
          }
          html += `<button class="icon-btn" title="${row.is_active ? "Disable" : "Enable"}" onclick="toggleToken(${row.id})">${ICONS.power}</button>`;
          html += `<button class="icon-btn icon-btn-danger" title="Delete" onclick="deleteToken(${row.id})">${ICONS.trash}</button>`;
          html += "</div>";
          return html;
        },
      },
    ],
  });

  bindCustomSearch(table, "tokensSearch");

  let tokenResponses = {};
  table.on("draw", () => {
    const rows = table.rows({ page: "current" }).data().toArray();
    rows.forEach((r) => (tokenResponses[r.id] = r.last_response));
  });

  window.showTokenResponse = (id) => {
    $("#tokenResponseBody").text(tokenResponses[id] || "-");
    openModal("modalTokenResponse");
  };

  $("#btnNewToken").on("click", () => {
    $("#formNewToken")[0].reset();
    openModal("modalNewToken");
  });

  $("#formNewToken").on("submit", async (e) => {
    e.preventDefault();
    const body = new URLSearchParams({
      api_key: $("#newTokenApiKey").val(),
      cx: $("#newTokenCx").val(),
      label: $("#newTokenLabel").val(),
    });
    $("#btnSaveToken").prop("disabled", true).text("Validating...");
    try {
      const res = await adminFetch("/admin/data/google-tokens", { method: "POST", body });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        showToast(err.detail || "Failed to add token", true);
        return;
      }
      closeModal("modalNewToken");
      table.ajax.reload(null, false);
      showToast("Token added successfully");
    } finally {
      $("#btnSaveToken").prop("disabled", false).text("Add");
    }
  });

  window.toggleToken = async (id) => {
    const res = await adminFetch(`/admin/data/google-tokens/${id}/toggle-active`, { method: "POST" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("Token status updated");
    } else {
      showToast("Failed to update token", true);
    }
  };

  window.deleteToken = async (id) => {
    const ok = await swalConfirm({
      title: "Delete this token?",
      text: "This action cannot be undone.",
      confirmText: "Yes, delete",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/google-tokens/${id}`, { method: "DELETE" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("Token deleted");
    } else {
      showToast("Failed to delete token", true);
    }
  };
});
