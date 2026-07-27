$(function () {
  const table = $("#blockedTable").DataTable({
    processing: true,
    serverSide: true,
    dom: '<"table-scroll"t><"dt-footer"lip>',
    ajax: { url: "/admin/data/blocked-ips", dataSrc: "data" },
    order: [[0, "desc"]],
    columns: [
      { data: "id", width: "56px" },
      { data: "ip_address", className: "mono" },
      { data: "reason" },
      { data: "created_at", render: fmtDate },
      {
        data: null,
        orderable: false,
        searchable: false,
        render: (row) =>
          `<div class="icon-btn-group"><button class="icon-btn icon-btn-danger" title="Unblock" onclick="unblockIp(${row.id})">${ICONS.trash}</button></div>`,
      },
    ],
  });

  bindCustomSearch(table, "blockedSearch");

  $("#btnBlockIp").on("click", () => {
    $("#formBlockIp")[0].reset();
    openModal("modalBlockIp");
  });

  $("#formBlockIp").on("submit", async (e) => {
    e.preventDefault();
    const body = new URLSearchParams({
      ip_address: $("#blockIpAddress").val(),
      reason: $("#blockIpReason").val(),
    });
    const res = await adminFetch("/admin/data/blocked-ips", { method: "POST", body });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Failed to block IP", true);
      return;
    }
    closeModal("modalBlockIp");
    table.ajax.reload(null, false);
    showToast("IP blocked successfully");
  });

  window.unblockIp = async (id) => {
    const ok = await swalConfirm({
      title: "Unblock this IP?",
      text: "This IP will be able to call /scrape again.",
      confirmText: "Yes, unblock",
    });
    if (!ok) return;
    const res = await adminFetch(`/admin/data/blocked-ips/${id}`, { method: "DELETE" });
    if (res.ok) {
      table.ajax.reload(null, false);
      showToast("IP unblocked");
    } else {
      showToast("Failed to unblock IP", true);
    }
  };
});
