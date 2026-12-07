(() => {
	if (window.wasal_send_registered) return;
	window.wasal_send_registered = true;
	const SEND_ROLES = ["WAsal User", "System Manager"];

	function can_send(frm) {
		return !frm.is_new() && frm.doc.docstatus < 2 && SEND_ROLES.some((r) => frappe.user.has_role(r));
	}

	function open_dialog(frm) {
		const dialog = new frappe.ui.Dialog({
			title: __("Send on WhatsApp"),
			fields: [
				{ fieldname: "from_html", fieldtype: "HTML" },
				{
					fieldname: "wasal_whatsapp_number",
					fieldtype: "Phone",
					label: __("WhatsApp Number"),
					reqd: 1,
					change: () => check(),
				},
				{ fieldname: "check_html", fieldtype: "HTML" },
				{
					fieldname: "print_format",
					fieldtype: "Link",
					label: __("Print Format"),
					options: "Print Format",
					get_query: () => ({ filters: { doc_type: frm.doctype, disabled: 0 } }),
				},
				{ fieldname: "message", fieldtype: "Small Text", label: __("Message") },
			],
			primary_action_label: __("Send"),
			primary_action: (values) => send(values),
		});

		let on_whatsapp = null;
		let last_checked = null;

		const show = (html) => dialog.fields_dict.check_html.$wrapper.html(html);

		function check() {
			const number = dialog.get_value("wasal_whatsapp_number");
			if (!number || number === last_checked) return;
			last_checked = number;
			on_whatsapp = null;
			show(`<p class="text-muted small">${__("Checking WhatsApp…")}</p>`);
			wasal.call("check_number", { number, customer: dialog.customer }).then((r) => {
				on_whatsapp = r.on_whatsapp;
				const cls = r.on_whatsapp ? "text-success" : r.ok ? "text-danger" : "text-warning";
				show(`<p class="${cls} small">${frappe.utils.escape_html(r.message)}</p>`);
			});
		}

		function send(values) {
			if (on_whatsapp === false) {
				frappe.msgprint({
					title: __("Not sent"),
					message: __("This number does not have WhatsApp. Check the number and try again."),
					indicator: "red",
				});
				return;
			}
			wasal.call(
				"send_document",
				{
					doctype: frm.doctype,
					name: frm.doc.name,
					number: values.wasal_whatsapp_number,
					message: values.message || "",
					print_format: values.print_format || null,
				},
				{ freeze: true, freeze_message: __("Sending on WhatsApp…") },
			).then((r) => {
				if (r.ok) {
					dialog.hide();
					frappe.show_alert({ message: r.message, indicator: "green" }, 7);
					frm.reload_doc();
				} else {
					frappe.msgprint({ title: __("Not sent"), message: r.message, indicator: "red" });
				}
			});
		}

		wasal.call("get_send_defaults", { doctype: frm.doctype, name: frm.doc.name }, { type: "GET" }).then(
			(d) => {
				dialog.customer = d.customer;
				dialog.set_values({ wasal_whatsapp_number: d.number, print_format: d.print_format, message: d.message });
				if (d.from) {
					dialog.fields_dict.from_html.$wrapper.html(
						`<p class="text-muted small">${__("From")}: ${frappe.utils.escape_html(d.from)}</p>`,
					);
				}
				dialog.show();
				if (!d.number) {
					show(
						`<p class="text-warning small">${__(
							"This customer has no WhatsApp Number yet. Enter one here, or add it on the Customer.",
						)}</p>`,
					);
				} else {
					check();
				}
			},
		);
	}

	const handlers = {
		refresh(frm) {
			if (!can_send(frm)) return;
			const $btn = frm.add_custom_button(__("Send on WhatsApp"), () => open_dialog(frm));
			$btn.prepend(wasal.WHATSAPP_ICON);
		},
	};
	for (const doctype of ["Sales Invoice", "Quotation", "Sales Order", "Delivery Note", "Payment Entry"]) {
		frappe.ui.form.on(doctype, handlers);
	}
})();
