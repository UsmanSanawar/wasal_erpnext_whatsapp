import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from wasal_erpnext.api import DEFAULT_MESSAGE, ROLE

SEND_DOCTYPES = ("Sales Invoice", "Quotation", "Sales Order", "Delivery Note", "Payment Entry")

CUSTOM_FIELDS = {
	"Customer": [
		{
			"fieldname": "wasal_whatsapp_section",
			"label": "WhatsApp",
			"fieldtype": "Section Break",
			"insert_after": "primary_address",
		},
		{
			"fieldname": "wasal_whatsapp_number",
			"label": "WhatsApp Number",
			"fieldtype": "Phone",
			"insert_after": "wasal_whatsapp_section",
			"description": "WhatsApp messages to this customer go to this number.",
			"translatable": 0,
			"allow_in_quick_entry": 1,
		},
		{
			"fieldname": "wasal_whatsapp_column",
			"fieldtype": "Column Break",
			"insert_after": "wasal_whatsapp_number",
		},
		{
			"fieldname": "wasal_whatsapp_status",
			"label": "WhatsApp Check",
			"fieldtype": "Select",
			"options": "\nOn WhatsApp\nNot on WhatsApp",
			"insert_after": "wasal_whatsapp_column",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "wasal_whatsapp_checked_on",
			"label": "WhatsApp Checked On",
			"fieldtype": "Datetime",
			"insert_after": "wasal_whatsapp_status",
			"read_only": 1,
			"no_copy": 1,
			"hidden": 1,
		},
	]
}


def after_install():
	"""Frappe marks the app's patches as done on a new install, so the contact number fill runs here."""
	from wasal_erpnext.customer import fill_missing_numbers

	setup()
	fill_missing_numbers()


def setup():
	"""Idempotent: runs after install and after every migrate."""
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)
	create_custom_fields(CUSTOM_FIELDS, update=True)
	_add_notification_channel()

	settings = frappe.get_single("WAsal Settings")
	if not settings.templates:
		for doctype in SEND_DOCTYPES:
			settings.append("templates", {"document_type": doctype, "message": DEFAULT_MESSAGE})
		settings.flags.ignore_mandatory = True
		settings.save(ignore_permissions=True)


def _add_notification_channel():
	"""Offers WhatsApp in Notification > Channel. Recipients stay optional: without them the
	customer's WhatsApp number is used."""
	options = (frappe.get_meta("Notification").get_field("channel").options or "").split("\n")
	if "WhatsApp" not in options:
		make_property_setter(
			"Notification",
			"channel",
			"options",
			"\n".join([*options, "WhatsApp"]),
			"Text",
			validate_fields_for_doctype=False,
		)
	condition = "eval:!in_list(['Slack', 'WhatsApp'], doc.channel) && !doc.send_to_all_assignees"
	if frappe.get_meta("Notification").get_field("recipients").mandatory_depends_on != condition:
		make_property_setter(
			"Notification",
			"recipients",
			"mandatory_depends_on",
			condition,
			"Data",
			validate_fields_for_doctype=False,
		)
