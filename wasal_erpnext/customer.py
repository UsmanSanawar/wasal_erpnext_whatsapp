import frappe
from frappe import _

from wasal_erpnext.client import WAsalError
from wasal_erpnext.phone import is_placeholder, normalize, saudi_mobile


def validate(doc, method=None):
	"""Fills an empty WhatsApp number from the customer's contacts or addresses and forgets an old check result."""
	raw = doc.get("wasal_whatsapp_number")
	if not raw or is_placeholder(raw):
		doc.wasal_whatsapp_number = _number_from_contacts(doc)
	if doc.is_new() or doc.has_value_changed("wasal_whatsapp_number"):
		doc.wasal_whatsapp_status = None
		doc.wasal_whatsapp_checked_on = None


def on_update(doc, method=None):
	"""Checks a new or changed number in the background, so saving never waits for WhatsApp."""
	if doc.wasal_whatsapp_number and not doc.wasal_whatsapp_status:
		frappe.enqueue(
			"wasal_erpnext.customer.check_number_job",
			customer=doc.name,
			queue="short",
			enqueue_after_commit=True,
		)


def fill_missing_numbers(customers: list[str] | None = None) -> int:
	"""Copies a Saudi mobile from the customer, its contacts or its addresses into empty WhatsApp numbers. Returns how many were filled."""
	filters = {}
	if customers is not None:
		if not customers:
			return 0
		filters["name"] = ["in", customers]
	filled = 0
	fields = [
		"name",
		"mobile_no",
		"customer_primary_contact",
		"customer_primary_address",
		"wasal_whatsapp_number",
	]
	for row in frappe.get_all("Customer", filters=filters, fields=fields):
		if row.wasal_whatsapp_number and not is_placeholder(row.wasal_whatsapp_number):
			continue
		phone = _number_from_contacts(row)
		if phone:
			frappe.db.set_value("Customer", row.name, "wasal_whatsapp_number", phone, update_modified=False)
			filled += 1
	return filled


def contact_on_update(doc, method=None):
	"""A contact's or address's new number fills the WhatsApp number of its customers that have none."""
	fill_missing_numbers([link.link_name for link in doc.links if link.link_doctype == "Customer"])


def _number_from_contacts(doc) -> str | None:
	"""First usable mobile or phone from the customer, its contacts (primary first), then its addresses (primary first)."""
	candidates = [doc.get("mobile_no")]
	contacts = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Customer", "link_name": doc.name, "parenttype": "Contact"},
		pluck="parent",
	)
	if doc.get("customer_primary_contact"):
		contacts.insert(0, doc.customer_primary_contact)
	for contact in dict.fromkeys(contacts):
		candidates += frappe.get_all(
			"Contact Phone",
			filters={"parent": contact, "parenttype": "Contact"},
			order_by="is_primary_mobile_no desc, is_primary_phone desc, idx asc",
			pluck="phone",
		)
	addresses = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Customer", "link_name": doc.name, "parenttype": "Address"},
		pluck="parent",
	)
	if doc.get("customer_primary_address"):
		addresses.insert(0, doc.customer_primary_address)
	for address in dict.fromkeys(addresses):
		candidates.append(frappe.db.get_value("Address", address, "phone"))
	for raw in candidates:
		phone = saudi_mobile(raw)
		if phone:
			return phone
	return None


def check_number_job(customer: str):
	"""Background job. Best effort: when WAsal is not set up or not reachable, the number stays unchecked."""
	from wasal_erpnext.api import _check, _mark_customer

	phone = normalize(frappe.db.get_value("Customer", customer, "wasal_whatsapp_number"))
	if not phone:
		return
	try:
		on_whatsapp = _check(phone)
	except WAsalError:
		return
	_mark_customer(customer, phone, on_whatsapp)
	frappe.publish_realtime(
		"wasal_number_checked",
		{"customer": customer},
		doctype="Customer",
		docname=customer,
		after_commit=True,
	)
