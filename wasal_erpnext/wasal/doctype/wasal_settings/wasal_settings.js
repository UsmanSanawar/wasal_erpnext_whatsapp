const WASAL_SEPARATE = "Separate number per company";

frappe.ui.form.on("WAsal Settings", {
	setup(frm) {
		for (const table of ["templates", "company_print_formats"]) {
			frm.set_query("print_format", table, (doc, cdt, cdn) => ({
				filters: { doc_type: locals[cdt][cdn].document_type, disabled: 0 },
			}));
		}
	},

	onload(frm) {
		frm.fields_dict.api_key.disable_password_checks();
	},

	refresh(frm) {
		frm.add_custom_button(__("Sent Messages"), () => frappe.set_route("List", "WAsal Message"));
		wasal_connection.load(frm);
	},

	async print_format_per_company(frm) {
		if (!frm.doc.print_format_per_company || (frm.doc.company_print_formats || []).length) return;
		const companies = await frappe.db.get_list("Company", {
			fields: ["name"],
			limit: 0,
			order_by: "name asc",
		});
		await frappe.model.with_doctype("Sales Invoice");
		const types = frappe.meta.has_field("Sales Invoice", "custom_b2c")
			? ["B2B", "B2C", "B2B Return", "B2C Return"]
			: ["All", "Return"];
		for (const { name } of companies) {
			for (const invoice_type of types) {
				frm.add_child("company_print_formats", {
					document_type: "Sales Invoice",
					rule_company: name,
					invoice_type,
				});
			}
		}
		frm.refresh_field("company_print_formats");
	},

	number_mode(frm) {
		if (wasal_connection.state) wasal_connection.render(frm, wasal_connection.state);
	},
});

const wasal_connection = {
	timer: null,
	state: null,

	call(method, args = {}, type = "POST") {
		return new Promise((resolve) =>
			frappe.call({
				method: `wasal_erpnext.api.${method}`,
				args,
				type,
				callback: (r) => resolve(r.message),
			}),
		);
	},

	show($wrapper, html) {
		$wrapper.html(`<label class="control-label">${__("WhatsApp")}</label>${html}`);
	},

	stop() {
		clearTimeout(this.timer);
		this.timer = null;
	},

	on_settings() {
		const route = frappe.get_route();
		return route[0] === "Form" && route[1] === "WAsal Settings";
	},

	load(frm) {
		this.stop();
		const $w = frm.get_field("whatsapp_html").$wrapper;
		if (!frm.doc.api_key) {
			this.show($w, `<p class="text-muted">${__("Add the API key and save to connect WhatsApp.")}</p>`);
			return;
		}
		this.show($w, `<p class="text-muted">${__("Loading…")}</p>`);
		this.call("get_connection", {}, "GET").then((state) => {
			this.state = state;
			this.lock_key(frm, state.ok);
			this.render(frm, state);
		});
	},

	lock_key(frm, accepted) {
		frm.set_df_property("api_key", "read_only", accepted && !frm.wasal_change_key ? 1 : 0);
		if (accepted && !frm.wasal_change_key) {
			frm.page.add_menu_item(__("Change API Key"), () => {
				frm.wasal_change_key = true;
				frm.set_df_property("api_key", "read_only", 0);
			});
		}
	},

	number_of(state, company) {
		return (state.numbers || []).find((n) => n.company === company) || null;
	},

	pill(n) {
		const status = n ? n.status : "NOT_CREATED";
		if (n && n.disabled) return `<span class="indicator-pill gray">${__("Turned off")}</span>`;
		if (status === "WORKING") return `<span class="indicator-pill green">${__("Connected")}</span>`;
		if (status === "SCAN_QR_CODE" || status === "STARTING")
			return `<span class="indicator-pill orange">${__("Waiting for scan")}</span>`;
		if (n && status !== "NOT_CREATED")
			return `<span class="indicator-pill red">${__("Logged out")}</span>`;
		return `<span class="indicator-pill gray">${__("Not connected")}</span>`;
	},

	render(frm, state) {
		const esc = frappe.utils.escape_html;
		const $w = frm.get_field("whatsapp_html").$wrapper;
		if (!state.ok) {
			this.show($w, `<p class="text-muted">${esc(state.message)}</p>`);
			return;
		}
		const a = state.account || {};
		const numbers = state.numbers || [];
		const connected = numbers.filter((n) => n.status === "WORKING");
		const usage = connected.length
			? `<p class="text-muted small">${__("Numbers")}: <b>${numbers.length} / ${state.max_numbers}</b> · ${__(
					"Messages this month",
				)}: <b>${a.messagesThisMonth} / ${a.monthlyLimit}</b></p>`
			: "";

		if (frm.doc.number_mode === WASAL_SEPARATE) {
			this.render_table(frm, state, $w, usage);
		} else {
			this.render_single(frm, state, $w, usage);
		}
	},

	render_single(frm, state, $w, usage) {
		const esc = frappe.utils.escape_html;
		const n = this.number_of(state, "");
		let html;
		let button = null;
		if (n && n.disabled) {
			html = `<p>${this.pill(n)}</p>
				<p class="text-muted small">${__("This WhatsApp number is turned off by your WAsal provider.")}</p>`;
		} else if (n && n.status === "WORKING") {
			html = `<p>${this.pill(n)} <b class="ml-2">+${esc(n.phone || "")}</b> ${
				n.name ? `<span class="text-muted">(${esc(n.name)})</span>` : ""
			}</p>
				<p class="text-muted small">${__("Invoices and other documents are sent from this number.")}</p>`;
			button = { label: __("Disconnect"), action: () => this.unlink(frm, "") };
		} else {
			html = `<p>${this.pill(n)}</p>
				<p class="text-muted small">${__(
					"Connect the company's WhatsApp number to send invoices and documents to customers. Use a WhatsApp Business number, not a personal one.",
				)}</p>`;
			button = { label: __("Connect WhatsApp"), action: () => this.connect(frm, "") };
		}
		this.show($w, html + usage);
		if (button) {
			$(`<button class="btn btn-default btn-sm">${button.label}</button>`)
				.on("click", button.action)
				.appendTo($w);
		}
	},

	render_table(frm, state, $w, usage) {
		const esc = frappe.utils.escape_html;
		const full = (state.numbers || []).length >= state.max_numbers;
		const rows = [["", __("Default (all other companies)")], ...state.companies.map((c) => [c, c])];
		const $table = $(
			`<table class="table table-sm small"><tbody></tbody></table>`,
		);
		for (const [company, label] of rows) {
			const n = this.number_of(state, company);
			const phone = n && n.phone ? `+${esc(n.phone)}` : "";
			const blocked = (state.blocked || []).includes(company);
			const pill = blocked ? `<span class="indicator-pill gray">${__("Turned off")}</span>` : this.pill(n);
			const $row = $(`<tr>
				<td>${esc(label)}</td>
				<td>${pill} <span class="ml-1">${phone}</span></td>
				<td class="text-right"></td>
			</tr>`);
			const $cell = $row.find("td").last();
			if (blocked || (n && n.disabled)) {
				$cell.html(`<span class="text-muted">${__("Turned off by your WAsal provider")}</span>`);
			} else if (n && n.status !== "NOT_CREATED" && n.status !== "STOPPED") {
				$(`<button class="btn btn-default btn-xs">${__("Disconnect")}</button>`)
					.on("click", () => this.unlink(frm, company, label))
					.appendTo($cell);
			} else {
				const $btn = $(`<button class="btn btn-default btn-xs">${__("Connect")}</button>`)
					.on("click", () => this.connect(frm, company, label))
					.appendTo($cell);
				if (!n && full) {
					$btn.prop("disabled", true).attr(
						"title",
						__("Your plan allows {0} numbers. Contact your WAsal provider to add more.", [
							state.max_numbers,
						]),
					);
				}
			}
			$table.find("tbody").append($row);
		}
		this.show(
			$w,
			`<p class="text-muted small">${__(
				"Each company sends from its own number. Companies without one use the default number.",
			)}</p>`,
		);
		$w.append($table);
		if (full) {
			$w.append(
				`<p class="text-muted small">${__(
					"Your plan allows {0} numbers. Contact your WAsal provider to add more.",
					[state.max_numbers],
				)}</p>`,
			);
		}
		$w.append(usage);
	},

	unlink(frm, company, label) {
		frappe.confirm(
			label
				? __("Disconnect the WhatsApp number of {0}?", [frappe.utils.escape_html(label)])
				: __("Disconnect this WhatsApp number from ERPNext?"),
			() => this.call("unlink_whatsapp", { company }).then(() => this.load(frm)),
		);
	},

	connect(frm, company, label) {
		this.stop();
		const dialog = new frappe.ui.Dialog({
			title: label ? __("Connect WhatsApp: {0}", [label]) : __("Connect WhatsApp"),
			fields: [{ fieldname: "qr_html", fieldtype: "HTML" }],
		});
		const $qr = dialog.fields_dict.qr_html.$wrapper;
		let open = true;
		dialog.onhide = () => {
			open = false;
			this.stop();
			this.load(frm);
		};
		const step = () => {
			if (!open) return;
			this.call("link_whatsapp", { company }).then((r) => {
				if (!open) return;
				if (!r.ok) {
					$qr.html(`<p class="text-muted">${frappe.utils.escape_html(r.message)}</p>`);
					return;
				}
				const w = r.whatsapp;
				if (w.status === "WORKING") {
					frappe.show_alert({ message: __("WhatsApp connected"), indicator: "green" });
					dialog.hide();
					return;
				}
				if (w.status === "SCAN_QR_CODE" && w.qr) {
					$qr.html(`<ol class="text-muted small">
							<li>${__("Open WhatsApp on the company phone.")}</li>
							<li>${__("Tap Settings (or ⋮) then Linked devices, then Link a device.")}</li>
							<li>${__("Point the phone at this code.")}</li>
						</ol>
						<div class="text-center"><img src="${w.qr}" alt="QR" width="240" height="240"></div>
						<p class="text-muted small text-center">${__("The code refreshes automatically.")}</p>`);
					this.timer = setTimeout(step, 15000);
				} else {
					$qr.html(`<p class="text-muted">${__("Getting a QR code, please wait…")}</p>`);
					this.timer = setTimeout(step, 3000);
				}
			});
		};
		$qr.html(`<p class="text-muted">${__("Getting a QR code, please wait…")}</p>`);
		dialog.show();
		step();
	},
};
