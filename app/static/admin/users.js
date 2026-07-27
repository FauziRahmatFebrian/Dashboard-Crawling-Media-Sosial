$(function () {
  const table = $("#usersTable").DataTable({
    processing: true,
    serverSide: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: { url: "/admin/data/users", dataSrc: "data" },
    order: [[0, "asc"]],
    columns: [
      { data: "id", width: "56px" },
      { data: "email" },
      { data: "name" },
      {
        data: "is_active",
        render: (v) =>
          v ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-muted">Inactive</span>',
      },
      { data: "created_at", render: fmtDate },
      { data: "last_login_at", render: (v) => (v ? fmtDate(v) : '<span class="badge badge-muted">Never</span>') },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => `
          <div class="icon-btn-group">
            <button class="icon-btn icon-btn-accent" title="${row.is_active ? "Deactivate" : "Activate"}" onclick="toggleUser(${row.id})">${ICONS.power}</button>
            <button class="icon-btn icon-btn-accent" title="Reset Password" onclick="openResetPassword(${row.id})">${ICONS.key}</button>
            <button class="icon-btn icon-btn-danger" title="Delete" onclick="deleteUser(${row.id})">${ICONS.trash}</button>
          </div>
        `,
      },
    ],
  });

  bindCustomSearch(table, "usersSearch");

  $("#btnNewUser").on("click", () => {
    $("#formNewUser")[0].reset();
    openModal("modalNewUser");
  });

  $("#formNewUser").on("submit", async (e) => {
    e.preventDefault();
    const body = new URLSearchParams({
      email: $("#newUserEmail").val(),
      name: $("#newUserName").val(),
      password: $("#newUserPassword").val(),
    });
    const res = await adminFetch("/admin/data/users", { method: "POST", body });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Failed to create user", true);
      return;
    }
    closeModal("modalNewUser");
    table.ajax.reload(null, false);
    showToast("User created successfully");
  });

  window.toggleUser = async (id) => {
    const res = await adminFetch(`/admin/data/users/${id}/toggle-active`, { method: "POST" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("User status updated");
    } else {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Failed to update status", true);
    }
  };

  window.deleteUser = async (id) => {
    const ok = await swalConfirm({
      title: "Delete this user?",
      text: "This action cannot be undone.",
      confirmText: "Yes, delete",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/users/${id}`, { method: "DELETE" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("User deleted");
    } else {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Failed to delete user", true);
    }
  };

  window.openResetPassword = (id) => {
    $("#resetUserId").val(id);
    $("#resetPassword").val("");
    openModal("modalResetPassword");
  };

  $("#formResetPassword").on("submit", async (e) => {
    e.preventDefault();
    const id = $("#resetUserId").val();
    const body = new URLSearchParams({ password: $("#resetPassword").val() });
    const res = await adminFetch(`/admin/data/users/${id}/reset-password`, { method: "POST", body });
    if (res.ok) {
      closeModal("modalResetPassword");
      showToast("Password reset successfully");
    } else {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Failed to reset password", true);
    }
  });
});
