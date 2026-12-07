frappe.listview_settings["WAsal Message"] = {
	get_indicator(doc) {
		const colors = { Sent: "blue", Delivered: "green", Read: "green", Failed: "red" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
};
