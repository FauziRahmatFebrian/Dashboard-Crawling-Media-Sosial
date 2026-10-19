function cookieStatusBadge(status) {
  if (status === "active") return '<span class="badge badge-success">Active</span>';
  if (status === "expired") return '<span class="badge badge-danger">Expired</span>';
  return '<span class="badge badge-muted">Unknown</span>';
}

$(function () {
  const table = $("#cookiesTable").DataTable({
    processing: true,
    serverSide: false, // Karena data mungkin sedikit, client side search aman (atau sesuaikan bila serverSide:true)
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: { url: "/admin/data/social-cookies", dataSrc: "data" },
    order: [[0, "desc"]],
    columns: [
      { data: "id", width: "56px" },
      { data: "tipe", className: "font-weight-bold" },
      { data: "file_path", className: "mono" },
      { data: "status", render: cookieStatusBadge },
      { data: "created_at", render: (v) => (v ? fmtDate(v) : '-') },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) => {
          let html = '<div class="icon-btn-group">';
          if (row.last_response) {
            html += `<button class="icon-btn icon-btn-accent" title="Last Response" onclick="showCookieResponse(${row.id})">${ICONS.eye}</button>`;
          }
          html += `<button class="icon-btn ${row.status === 'active' ? 'icon-btn-accent' : ''}" title="${row.status === 'active' ? 'Deactivate' : 'Activate'}" onclick="toggleCookie(${row.id})">${ICONS.power}</button>`;
          html += `<button class="icon-btn icon-btn-danger" title="Delete" onclick="deleteCookie(${row.id})">${ICONS.trash}</button>`;
          html += "</div>";
          return html;
        },
      },
    ],
  });

  bindCustomSearch(table, "cookiesSearch");

  let cookieResponses = {};
  table.on("draw", () => {
    const rows = table.rows({ page: "current" }).data().toArray();
    rows.forEach((r) => (cookieResponses[r.id] = r.last_response));
  });

  window.showCookieResponse = (id) => {
    $("#cookieResponseBody").text(cookieResponses[id] || "-");
    openModal("modalCookieResponse");
  };

  $("#btnNewCookie").on("click", () => {
    $("#formNewCookie")[0].reset();
    openModal("modalNewCookie");
  });

  // Handle Form Upload
  $("#formNewCookie").on("submit", async (e) => {
    e.preventDefault();
    $("#btnSaveCookie").prop("disabled", true).text("Uploading...");
    
    // Kita pakai FormData untuk mengirim File + Text
    const formData = new FormData();
    formData.append("tipe", $("#cookieTipe").val());
    formData.append("file", $("#cookieFile")[0].files[0]);

    try {
      // Perhatikan tidak pakai header Content-Type agar browser set boundary otomatis
      const res = await fetch("/admin/data/social-cookies", { 
          method: "POST", 
          body: formData 
      });
      
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        showToast(err.detail || "Failed to add cookie", true);
        return;
      }
      closeModal("modalNewCookie");
      table.ajax.reload(null, false);
      showToast("Cookie added successfully");
    } catch(err) {
      showToast("Network error", true);
    } finally {
      $("#btnSaveCookie").prop("disabled", false).text("Upload");
    }
  });

  // Handle Delete
  window.deleteCookie = async (id) => {
    const ok = await swalConfirm({
      title: "Delete this cookie?",
      text: "This action cannot be undone and the file will be deleted.",
      confirmText: "Yes, delete",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/social-cookies/${id}`, { method: "DELETE" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("Cookie deleted");
    } else {
      showToast("Failed to delete cookie", true);
    }
  };

  // Handle Toggle Active/Expired
  window.toggleCookie = async (id) => {
    const res = await adminFetch(`/admin/data/social-cookies/${id}/toggle`, { method: "POST" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("Cookie status updated");
    } else {
      showToast("Failed to update cookie status", true);
    }
  };
});