import base64
import re

import frappe
from frappe import _
from frappe.utils import now_datetime

import wasal_erpnext
from wasal_erpnext.client import TIMEOUT, WAsalError, call, company_for
from wasal_erpnext.pdf import get_pdf
from wasal_erpnext.phone import is_placeholder, normalize, saudi_mobile

ROLE = "WAsal User"
STATUS = {"sent": "Sent", "delivered": "Delivered", "read": "Read", "failed": "Failed"}
DEFAULT_MESSAGE = "Dear {{ doc.customer_name or doc.party_name }},\nPlease find attached {{ doc.doctype }} {{ doc.name }}.\nThank you."


@frappe.whitelist(methods=["GET"])
def ping() -> dict:
	"""Lets an admin confirm the connector is installed on the site."""
	return {"app": "wasal_erpnext", "version": wasal_erpnext.__version__, "user": frappe.session.user}


def _require_sender():
	if not ({ROLE, "System Manager"} & set(frappe.get_roles())):
		frappe.throw(_("You need the {0} role to send on WhatsApp.").format(ROLE), frappe.PermissionError)


def _check(phone: str, timeout: int = TIMEOUT, company: str = "") -> bool:
	return bool(call("GET", f"/numbers/{phone}", timeout=timeout, company=company).get("onWhatsApp"))


def _mark_customer(customer: str | None, phone: str, on_whatsapp: bool):
	if not customer or normalize(frappe.db.get_value("Customer", customer, "wasal_whatsapp_number")) != phone:
		return
	frappe.db.set_value(
		"Customer",
		customer,
		{
			"wasal_whatsapp_status": "On WhatsApp" if on_whatsapp else "Not on WhatsApp",
			"wasal_whatsapp_checked_on": now_datetime(),
		},
		update_modified=False,
	)


@frappe.whitelist(methods=["POST"])
def check_number(number: str, customer: str | None = None) -> dict:
	"""Asks WhatsApp whether the number has an account. Never raises for expected problems."""
	_require_sender()
	phone = normalize(number)
	if not phone or is_placeholder(number):
		return {
			"ok": False,
			"phone": None,
			"on_whatsapp": False,
			"message": _("Enter a full WhatsApp number."),
		}
	if customer:
		frappe.has_permission("Customer", "read", customer, throw=True)
	try:
		on_whatsapp = _check(phone)
	except WAsalError as e:
		return {"ok": False, "phone": phone, "on_whatsapp": None, "message": e.message}
	_mark_customer(customer, phone, on_whatsapp)
	return {
		"ok": True,
		"phone": phone,
		"on_whatsapp": on_whatsapp,
		"message": _("+{0} is on WhatsApp.").format(phone)
		if on_whatsapp
		else _("+{0} does not have WhatsApp.").format(phone),
	}


def _customer_of(doc) -> str | None:
	if doc.doctype == "Customer":
		return doc.name
	if doc.get("customer"):
		return doc.customer
	if doc.get("party_type") == "Customer":
		return doc.get("party")
	if doc.get("quotation_to") == "Customer":
		return doc.get("party_name")
	return None


def _template(doctype: str):
	settings = frappe.get_cached_doc("WAsal Settings")
	return next((row for row in settings.templates if row.document_type == doctype), None)


def _invoice_types(doc) -> list[str]:
	"""Invoice Types of the print format rules that fit the document, most specific first."""
	b2c = None
	if doc.meta.has_field("custom_b2c"):
		b2c = doc.get("custom_b2c")
	customer = _customer_of(doc)
	if b2c is None and customer and frappe.get_meta("Customer").has_field("custom_b2c"):
		b2c = frappe.db.get_value("Customer", customer, "custom_b2c")
	kind = None if b2c is None else ("B2C" if b2c else "B2B")
	if doc.get("is_return"):
		return [*([f"{kind} Return"] if kind else []), "Return", "All"]
	return [*([kind] if kind else []), "All"]


def _print_format_for(doc) -> str:
	return _default_print_format(doc.doctype, doc.get("company"), _invoice_types(doc))


def _default_print_format(
	doctype: str, company: str | None = None, invoice_types: list[str] | tuple[str, ...] = ("All",)
) -> str:
	"""The best print format rule (company first, then any company), else the Documents default, else the DocType's."""
	settings = frappe.get_cached_doc("WAsal Settings")
	if settings.print_format_per_company:
		rules = {
			(r.rule_company or None, r.invoice_type or "All"): r.print_format
			for r in settings.company_print_formats
			if r.document_type == doctype and r.print_format
		}
		for rule_company in ([company] if company else []) + [None]:
			for invoice_type in invoice_types:
				if (rule_company, invoice_type) in rules:
					return rules[(rule_company, invoice_type)]
	row = _template(doctype)
	if row and row.print_format:
		return row.print_format
	return frappe.get_meta(doctype).default_print_format or "Standard"


@frappe.whitelist(methods=["GET"])
def get_send_defaults(doctype: str, name: str) -> dict:
	"""Number, print format and message to pre-fill the Send on WhatsApp dialog."""
	_require_sender()
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("print")
	return {**_defaults(doc), "from": _sender_label(doc)}


def _sender_label(doc) -> str:
	"""The WhatsApp number this document goes from, e.g. "+9665… (Company)"; empty when unknown."""
	company = company_for(doc)
	try:
		numbers = call("GET", "/whatsapp/numbers").get("numbers", [])
	except WAsalError:
		return ""
	by_company = {n.get("company"): n for n in numbers}
	number = by_company.get(company) if company else None
	number = number or by_company.get("")
	if not number or not number.get("phone"):
		return ""
	label = number.get("company") or _("default number")
	return f"+{number['phone']} ({label})"


def _defaults(doc) -> dict:
	doctype = doc.doctype
	customer = _customer_of(doc)
	number, status = None, None
	if customer:
		number, status = frappe.db.get_value(
			"Customer", customer, ["wasal_whatsapp_number", "wasal_whatsapp_status"]
		) or (None, None)
	number = number or saudi_mobile(doc.get("contact_mobile"))
	row = _template(doctype)
	template = (row.message or "") if row else DEFAULT_MESSAGE
	message = frappe.render_template(template, {"doc": doc}) if template else ""
	return {
		"customer": customer,
		"number": number or "",
		"number_status": status,
		"print_format": _print_format_for(doc),
		"message": message.strip(),
	}


def _safe_filename(name: str) -> str:
	return re.sub(r"[^\w.\- ]+", "-", name).strip("-") + ".pdf"


@frappe.whitelist(methods=["POST"])
def send_document(
	doctype: str, name: str, number: str, message: str = "", print_format: str | None = None
) -> dict:
	"""Sends the document's PDF to a WhatsApp number. Returns {ok, message, log} instead of raising for
	problems the user can fix (no number, not on WhatsApp, limits, subscription)."""
	_require_sender()
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("print")
	return _send(doc, number, message, print_format)


def _send(doc, number: str, message: str = "", print_format: str | None = None, attach: bool = True) -> dict:
	doctype, name = doc.doctype, doc.name
	customer = _customer_of(doc)
	company = company_for(doc)

	phone = normalize(number)
	if not phone or is_placeholder(number):
		return {"ok": False, "message": _("Enter the customer's WhatsApp number first.")}
	if print_format and not frappe.db.exists("Print Format", print_format) and print_format != "Standard":
		return {"ok": False, "message": _("Print Format {0} does not exist.").format(print_format)}

	if not attach and not message:
		return {"ok": False, "message": _("There is no message to send.")}
	filename = _safe_filename(name) if attach else None
	log = frappe.get_doc(
		{
			"doctype": "WAsal Message",
			"reference_doctype": doctype,
			"reference_name": name,
			"customer": customer,
			"company": doc.get("company") if frappe.db.exists("Company", doc.get("company") or "") else None,
			"to_number": phone,
			"filename": filename,
			"message": message,
			"sent_by": frappe.session.user,
		}
	)
	try:
		body = {"to": phone, "reference": name}
		if attach:
			pdf = get_pdf(doctype, name, print_format or _print_format_for(doc))
			body.update(
				caption=message or None,
				document={"filename": filename, "base64": base64.b64encode(pdf).decode()},
			)
		else:
			body["text"] = message
		result = call("POST", "/messages", body, company=company)
	except WAsalError as e:
		if e.code == "not_on_whatsapp":
			_mark_customer(customer, phone, False)
		if e.code in ("not_configured", "unreachable", "subscription_inactive"):
			return {"ok": False, "message": e.message}
		log.update({"status": "Failed", "error": e.message})
		log.insert(ignore_permissions=True)
		return {"ok": False, "message": e.message, "log": log.name}

	sent = result.get("message") or {}
	log.update(
		{
			"status": STATUS.get(sent.get("status"), "Sent"),
			"wasal_id": sent.get("id"),
			"from_number": sent.get("fromNumber"),
		}
	)
	log.insert(ignore_permissions=True)
	_mark_customer(customer, phone, True)
	doc.add_comment("Info", _("Sent on WhatsApp to +{0}").format(phone))
	return {"ok": True, "message": _("Sent on WhatsApp to +{0}.").format(phone), "log": log.name}


def on_submit(doc, method=None):
	"""doc_events hook: queues the automatic send for document types marked Automatically Send."""
	row = _template(doc.doctype)
	if row and row.auto_send:
		frappe.enqueue(
			"wasal_erpnext.api.auto_send",
			doctype=doc.doctype,
			name=doc.name,
			queue="short",
			enqueue_after_commit=True,
		)


def auto_send(doctype: str, name: str):
	"""Background job. Problems are noted on the document's timeline instead of raising."""
	doc = frappe.get_doc(doctype, name)
	defaults = _defaults(doc)
	if not defaults["number"]:
		result = {"ok": False, "message": _("The customer has no WhatsApp number.")}
	else:
		result = _send(doc, defaults["number"], defaults["message"], defaults["print_format"])
	if not result["ok"]:
		doc.add_comment("Info", _("Not sent on WhatsApp automatically: {0}").format(result["message"]))


@frappe.whitelist(methods=["POST"])
def refresh_status(name: str) -> str:
	log = frappe.get_doc("WAsal Message", name)
	log.check_permission("read")
	_refresh(log)
	return log.status


def _refresh(log) -> None:
	try:
		sent = call("GET", f"/messages/{log.wasal_id}").get("message") or {}
	except WAsalError:
		return
	status = STATUS.get(sent.get("status"))
	if status and status != log.status:
		log.db_set("status", status, update_modified=False)


def refresh_recent_statuses():
	"""Scheduler: keeps delivered/read statuses of the last two days up to date."""
	names = frappe.get_all(
		"WAsal Message",
		filters={
			"status": ["in", ["Sent", "Delivered"]],
			"wasal_id": ["is", "set"],
			"creation": [">", frappe.utils.add_days(now_datetime(), -2)],
		},
		pluck="name",
		limit=200,
	)
	for name in names:
		_refresh(frappe.get_doc("WAsal Message", name))


def _system_manager():
	frappe.only_for("System Manager")


@frappe.whitelist(methods=["GET"])
def get_connection() -> dict:
	"""Subscription, WhatsApp numbers and the site's companies for WAsal Settings."""
	_system_manager()
	companies = frappe.get_all("Company", pluck="name", order_by="name")
	try:
		_report_site(companies)
		account = call("GET", "/account")
		numbers = call("GET", "/whatsapp/numbers")
	except WAsalError as e:
		return {"ok": False, "message": e.message, "code": e.code}
	return {
		"ok": True,
		"account": account,
		"numbers": numbers.get("numbers", []),
		"max_numbers": numbers.get("maxNumbers"),
		"blocked": numbers.get("blockedCompanies", []),
		"companies": companies,
		"mode": frappe.db.get_single_value("WAsal Settings", "number_mode"),
	}


def _report_site(companies: list[str]):
	versions = {app: info.get("version") for app, info in _app_versions().items()}
	call(
		"POST",
		"/site",
		{
			"site": frappe.local.site,
			"connectorVersion": wasal_erpnext.__version__,
			"frappeVersion": versions.get("frappe"),
			"erpnextVersion": versions.get("erpnext"),
			"companies": companies,
		},
	)


def _app_versions() -> dict:
	from frappe.utils.change_log import get_versions

	return get_versions()


@frappe.whitelist(methods=["POST"])
def link_whatsapp(company: str = "") -> dict:
	_system_manager()
	try:
		return {"ok": True, "whatsapp": call("POST", "/whatsapp/link", company=company)}
	except WAsalError as e:
		return {"ok": False, "message": e.message}


@frappe.whitelist(methods=["POST"])
def unlink_whatsapp(company: str = "") -> dict:
	_system_manager()
	try:
		return {"ok": True, "whatsapp": call("POST", "/whatsapp/unlink", company=company)}
	except WAsalError as e:
		return {"ok": False, "message": e.message}
