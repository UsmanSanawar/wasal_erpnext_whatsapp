import frappe
from frappe.model.utils.rename_field import rename_field


def execute():
	if frappe.db.has_column("WAsal Company Print Format", "company"):
		rename_field("WAsal Company Print Format", "company", "rule_company")
