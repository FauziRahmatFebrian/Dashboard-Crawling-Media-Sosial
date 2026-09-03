$(function () {
  let contextsById = {};

  const table = $("#contextsTable").DataTable({
    processing: true,
    serverSide: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: { url: "/admin/data/contexts", dataSrc: "data" },
    order: [[0, "desc"]],
    columns: [
      { data: "id", width: "56px" },
      { data: "name", className: "font-semibold" },
      { data: "description" },
      {
        data: "is_active",
        render: (v) =>
          v ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-muted">Inactive</span>',
      },
      { data: "created_at", render: fmtDate },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => `
          <div class="icon-btn-group">
            <button class="icon-btn icon-btn-accent" title="Edit" onclick="openEditContext(${row.id})">${ICONS.edit}</button>
            <button class="icon-btn icon-btn-accent" title="${row.is_active ? "Deactivate" : "Activate"}" onclick="toggleContext(${row.id})">${ICONS.power}</button>
            <button class="icon-btn icon-btn-danger" title="Delete" onclick="deleteContext(${row.id})">${ICONS.trash}</button>
          </div>
        `,
      },
    ],
  });

  table.on("draw", () => {
    table
      .rows({ page: "current" })
      .data()
      .toArray()
      .forEach((r) => (contextsById[r.id] = r));
  });

  bindCustomSearch(table, "contextsSearch");

  $("#btnNewContext").on("click", () => {
    $("#formNewContext")[0].reset();
    openModal("modalNewContext");
  });

  $("#formNewContext").on("submit", async (e) => {
    e.preventDefault();
    const body = new URLSearchParams({
      name: $("#newContextName").val(),
      description: $("#newContextDesc").val(),
    });
    const res = await adminFetch("/admin/data/contexts", { method: "POST", body });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Gagal menambahkan context", true);
      return;
    }
    closeModal("modalNewContext");
    table.ajax.reload(null, false);
    showToast("Context berhasil ditambahkan");
  });

  window.openEditContext = (id) => {
    const c = contextsById[id];
    if (!c) return;
    $("#editContextId").val(c.id);
    $("#editContextName").val(c.name);
    $("#editContextDesc").val(c.description === "-" ? "" : c.description);
    $("#editContextActive").prop("checked", !!c.is_active);
    openModal("modalEditContext");
  };

  $("#formEditContext").on("submit", async (e) => {
    e.preventDefault();
    const id = $("#editContextId").val();
    const body = new URLSearchParams({
      name: $("#editContextName").val(),
      description: $("#editContextDesc").val(),
      is_active: $("#editContextActive").is(":checked"),
    });
    const res = await adminFetch(`/admin/data/contexts/${id}`, { method: "POST", body });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Gagal mengupdate context", true);
      return;
    }
    closeModal("modalEditContext");
    table.ajax.reload(null, false);
    showToast("Context berhasil diperbarui");
  });

  window.toggleContext = async (id) => {
    const res = await adminFetch(`/admin/data/contexts/${id}/toggle`, { method: "POST" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("Status context diperbarui");
    } else {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Gagal memperbarui status context", true);
    }
  };

  window.deleteContext = async (id) => {
    const ok = await swalConfirm({
      title: "Hapus Context ini?",
      text: "Data yang dihapus tidak dapat dikembalikan.",
      confirmText: "Ya, hapus",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/contexts/${id}`, { method: "DELETE" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("Context berhasil dihapus");
    } else {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Gagal menghapus context", true);
    }
  };
});
