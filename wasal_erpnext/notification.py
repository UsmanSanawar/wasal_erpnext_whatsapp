import frappe
from frappe import _
from frappe.core.utils import html2text
from frappe.email.doctype.notification.notification import Notification

from wasal_erpnext.api import _customer_of, _send

CHANNEL = "WhatsApp"


class WAsalNotification(Notification):
	"""Adds the WhatsApp channel to the standard Notification."""

	def send_notification_by_channel(self, doc, context):
		if self.channel != CHANNEL:
			return super().send_notification_by_channel(doc, context)
		try:
			self.send_whatsapp(doc, context)
			if self.send_system_notification:
				self.create_system_notification(doc, context)
		except Exception:
			self.log_error("Failed to send Notification")

	def send_whatsapp(self, doc, context):
		numbers = self.get_receiver_list(doc, context) if self.recipients else []
		if not self.recipients:
			customer = _customer_of(doc)
			if customer:
				numbers.append(frappe.db.get_value("Customer", customer, "wasal_whatsapp_number"))
		numbers = [n for n in dict.fromkeys(numbers) if n]
		if not numbers:
			doc.add_comment(
				"Info", _("Notification {0} was not sent on WhatsApp: no number.").format(self.name)
			)
			return
		text = frappe.render_template(self.message or "", context).strip()
		if self.message_type == "HTML":
			text = html2text(text).strip()
		frappe.enqueue(
			"wasal_erpnext.notification.send_job",
			notification=self.name,
			doctype=doc.doctype,
			name=doc.name,
			numbers=numbers,
			text=text,
			attach=bool(self.attach_print),
			print_format=self.print_format,
			queue="short",
			enqueue_after_commit=True,
		)


def send_job(notification, doctype, name, numbers, text, attach, print_format):
	"""Background job. Problems are noted on the document's timeline instead of raising."""
	doc = frappe.get_doc(doctype, name)
	for number in numbers:
		result = _send(doc, number, text, print_format, attach=attach)
		if not result["ok"]:
			doc.add_comment(
				"Info",
				_("Notification {0} was not sent on WhatsApp to {1}: {2}").format(
					notification, number, result["message"]
				),
			)
