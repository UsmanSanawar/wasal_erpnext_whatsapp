import frappe
from frappe import _
from frappe.model.document import Document


class WAsalSettings(Document):
	def validate(self):
		self.server_url = (self.server_url or "").strip().rstrip("/")
		seen = set()
		for row in self.templates:
			if row.document_type in seen:
				frappe.throw(
					_("{0} is listed twice in Templates.").format(row.document_type),
					title=_("WAsal Settings"),
				)
			seen.add(row.document_type)
			if (
				row.print_format
				and frappe.db.get_value("Print Format", row.print_format, "doc_type") != row.document_type
			):
				frappe.throw(
					_("Print Format {0} is not for {1}.").format(row.print_format, row.document_type),
					title=_("WAsal Settings"),
				)
