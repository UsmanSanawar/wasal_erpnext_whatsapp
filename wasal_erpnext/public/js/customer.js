frappe.ui.form.on("Customer", {
	setup(frm) {
		frappe.realtime.on("wasal_number_checked", (data) => {
			if (data.customer !== frm.doc.name || frm.is_dirty()) return;
			frappe.db
				.get_value("Customer", frm.doc.name, ["wasal_whatsapp_status", "wasal_whatsapp_checked_on"])
				.then((r) => {
					Object.assign(frm.doc, r.message || {});
					wasal_show_check(frm);
				});
		});
	},

	refresh(frm) {
		wasal_show_check(frm);
		if (!frm.is_new() && frm.doc.wasal_whatsapp_number) {
			frm.add_custom_button(__("Check WhatsApp"), () => wasal_check_number(frm), __("WhatsApp"));
		}
	},

	wasal_whatsapp_number(frm) {
		wasal_show_check(frm);
	},
});

function wasal_show_check(frm) {
	const field = frm.fields_dict.wasal_whatsapp_number;
	if (!field) return;
	let note = __("WhatsApp messages to this customer go to this number.");
	if (frm.doc.wasal_whatsapp_status === "On WhatsApp") {
		note = `<span class="text-success">${__("On WhatsApp")} ✓</span>`;
	} else if (frm.doc.wasal_whatsapp_number && !frm.is_dirty() && !frm.is_new() && !frm.doc.wasal_whatsapp_status) {
		note = `<span class="text-muted">${__("Checking WhatsApp…")}</span>`;
	} else if (frm.doc.wasal_whatsapp_status === "Not on WhatsApp") {
		note = `<span class="text-danger">${__("This number does not have WhatsApp")}</span>`;
	}
	field.set_description(note);
}

function wasal_check_number(frm) {
	if (frm.is_dirty()) {
		frappe.show_alert({ message: __("Save the customer first."), indicator: "orange" });
		return;
	}
	wasal.call("check_number", { number: frm.doc.wasal_whatsapp_number, customer: frm.doc.name }).then((r) => {
		const indicator = r.on_whatsapp ? "green" : r.ok ? "red" : "orange";
		frappe.show_alert({ message: r.message, indicator }, 7);
		if (r.ok) frm.reload_doc();
	});
}
