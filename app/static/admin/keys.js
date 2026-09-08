$(function () {
  const table = $("#keysTable").DataTable({
    processing: true,
    serverSide: true,
    searching: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: { url: "/admin/data/keys", dataSrc: "data" },
    order: [[5, "desc"]],
    columns: [
      { data: "id", width: "56px" },
      { data: "label" },
      { data: "prefix", className: "mono" },
      {
        data: "context",
        render: (v) => (v && v !== "-") ? `<span class="badge badge-info">${escapeHtml(v)}</span>` : '<span class="badge badge-muted">-</span>',
      },
      {
        data: "is_active",
        render: (v) =>
          v ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-danger">Revoked</span>',
      },
      { data: "created_at", render: fmtDate },
      { data: "last_used_at", render: (v) => (v ? fmtDate(v) : '<span class="badge badge-muted">Never</span>') },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => {
          let html = '<div class="icon-btn-group">';
          if (row.is_active) {
            html += `<button class="icon-btn icon-btn-danger" title="Revoke" onclick="revokeKey(${row.id})">${ICONS.ban}</button>`;
          }
          html += `<button class="icon-btn icon-btn-danger" title="Delete" onclick="deleteKey(${row.id})">${ICONS.trash}</button>`;
          html += "</div>";
          return html;
        },
      },
    ],
  });

  bindCustomSearch(table, "keysSearch");

  $("#btnNewKey").on("click", () => {
    $("#newKeyLabel").val("");
    $("#newKeyContext").val("");
    $("#rawKeyWrap").hide();
    $("#btnGenerate").prop("disabled", false).text("Generate");
    openModal("modalNewKey");
  });

  $("#formNewKey").on("submit", async (e) => {
    e.preventDefault();
    const label = $("#newKeyLabel").val();
    const context = $("#newKeyContext").val();
    const res = await adminFetch("/admin/data/keys", {
      method: "POST",
      body: new URLSearchParams({ label, context }),
    });
    if (!res.ok) {
      showToast("Failed to create API key", true);
      return;
    }
    const data = await res.json();
    $("#rawKeyBox").text(data.api_key);
    $("#rawKeyWrap").show();
    $("#btnGenerate").prop("disabled", true).text("Created");
    table.ajax.reload(null, false);
    showToast("API key created successfully");
  });

  window.revokeKey = async (id) => {
    const ok = await swalConfirm({
      title: "Revoke this API key?",
      text: "It will no longer work for calling /scrape.",
      confirmText: "Yes, revoke",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/keys/${id}/revoke`, { method: "POST" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("API key revoked");
    } else {
      showToast("Failed to revoke key", true);
    }
  };

  window.deleteKey = async (id) => {
    const ok = await swalConfirm({
      title: "Delete this API key?",
      text: "This action cannot be undone.",
      confirmText: "Yes, delete",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/keys/${id}`, { method: "DELETE" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("API key deleted");
    } else {
      showToast("Failed to delete key", true);
    }
  };
});
