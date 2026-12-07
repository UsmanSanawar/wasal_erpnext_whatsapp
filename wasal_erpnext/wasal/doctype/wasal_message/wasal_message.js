frappe.ui.form.on("WAsal Message", {
	refresh(frm) {
		if (frm.doc.wasal_id && ["Sent", "Delivered"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Refresh Status"), () =>
				frappe
					.call("wasal_erpnext.api.refresh_status", { name: frm.doc.name })
					.then(() => frm.reload_doc()),
			);
		}
	},
});
