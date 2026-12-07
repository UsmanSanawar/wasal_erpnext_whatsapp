from urllib.parse import quote

import frappe
import requests
from frappe import _

TIMEOUT = 60
SEPARATE = "Separate number per company"


class WAsalError(Exception):
	"""A failure with a message that can be shown to the user as is."""

	def __init__(self, message: str, code: str = "error"):
		super().__init__(message)
		self.message = message
		self.code = code


def _friendly(status: int, code: str, body: dict) -> str:
	if code == "subscription_inactive":
		return _("Your WAsal subscription is not active. Please contact your WAsal provider.")
	if status == 401:
		return _("The WAsal API key is not valid. Check WAsal Settings.")
	if code == "whatsapp_not_linked":
		return _("WhatsApp is not connected yet. A System Manager can connect it in WAsal Settings.")
	if code == "site_mismatch":
		return _(
			"This API key is already used by another ERPNext site ({0}). Move the key on your WAsal dashboard first."
		).format(body.get("site"))
	if code == "number_disabled":
		return _("This WhatsApp number is turned off by your WAsal provider.")
	if code == "company_disabled":
		return _("WhatsApp is turned off for this company by your WAsal provider.")
	if code == "number_limit":
		return _(
			"Your WAsal plan allows {0} WhatsApp numbers. Contact your WAsal provider to add more."
		).format(body.get("limit"))
	if code == "not_on_whatsapp":
		return _("This number does not have WhatsApp.")
	if code == "invalid_number":
		return _("The WhatsApp number is not valid.")
	if code == "daily_limit":
		return _("Today's WhatsApp message limit ({0}) is reached. Try again tomorrow.").format(
			body.get("limit")
		)
	if code == "monthly_limit":
		return _("This month's WhatsApp message limit ({0}) is reached.").format(body.get("limit"))
	if status == 413:
		return _("The PDF is too large to send on WhatsApp.")
	return _("WAsal could not complete the request. Please try again later.")


def company_for(doc) -> str:
	"""The company whose WhatsApp number sends this document; "" means the default number."""
	if frappe.get_cached_doc("WAsal Settings").get("number_mode") != SEPARATE:
		return ""
	return doc.get("company") or ""


def call(method: str, path: str, json: dict | None = None, timeout: int = TIMEOUT, company: str = "") -> dict:
	settings = frappe.get_cached_doc("WAsal Settings")
	api_key = settings.get_password("api_key", raise_exception=False)
	if not settings.server_url or not api_key:
		raise WAsalError(_("WAsal is not set up yet. Add the API key in WAsal Settings."), "not_configured")
	try:
		res = requests.request(
			method,
			f"{settings.server_url.rstrip('/')}/api/v1{path}",
			json=json,
			headers={
				"Authorization": f"Bearer {api_key}",
				"X-WAsal-Site": frappe.local.site,
				"X-WAsal-Company": quote(company or ""),
			},
			timeout=timeout,
		)
	except requests.RequestException:
		frappe.log_error(title="WAsal: server not reachable")
		raise WAsalError(
			_("Could not reach the WAsal server. Please try again later."), "unreachable"
		) from None
	try:
		body = res.json()
	except ValueError:
		body = {}
	if res.ok:
		return body
	code = body.get("error", "error") if isinstance(body, dict) else "error"
	if res.status_code >= 500:
		frappe.log_error(
			title=f"WAsal: {method} {path} failed", message=f"{res.status_code} {res.text[:2000]}"
		)
	raise WAsalError(_friendly(res.status_code, code, body if isinstance(body, dict) else {}), code)
