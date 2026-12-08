import frappe
from frappe import _
from frappe.model.document import Document


class WAsalSettings(Document):
	def validate(self):
		self.server_url = (self.server_url or "").strip().rstrip("/")
		self._validate_company_print_formats()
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

	def _validate_company_print_formats(self):
		seen = set()
		for row in self.company_print_formats:
			key = (row.document_type, row.rule_company or "", row.invoice_type or "All")
			if key in seen:
				frappe.throw(
					_("{0}, {1}, {2} is listed twice in Print Format Rules.").format(
						row.document_type, row.rule_company or _("All Companies"), _(key[2])
					),
					title=_("WAsal Settings"),
				)
			seen.add(key)
			if (
				row.print_format
				and frappe.db.get_value("Print Format", row.print_format, "doc_type") != row.document_type
			):
				frappe.throw(
					_("Print Format {0} is not for {1}.").format(row.print_format, row.document_type),
					title=_("WAsal Settings"),
				)
