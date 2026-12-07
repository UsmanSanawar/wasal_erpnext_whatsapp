from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from wasal_erpnext import notification
from wasal_erpnext.tests.test_send import make_customer


class TestWhatsAppNotification(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		name = make_customer()
		frappe.db.set_value("Customer", name, "wasal_whatsapp_number", "966501234567")
		self.customer = frappe.get_doc("Customer", name)

	def make(self, **kwargs):
		return frappe.get_doc(
			{
				"doctype": "Notification",
				"name": f"WAsal Test {frappe.generate_hash(length=6)}",
				"document_type": "Customer",
				"event": "Save",
				"channel": "WhatsApp",
				"message": "Hello {{ doc.customer_name }}",
				**kwargs,
			}
		).insert(ignore_permissions=True)

	def test_channel_is_offered(self):
		options = frappe.get_meta("Notification").get_field("channel").options.split("\n")
		self.assertIn("WhatsApp", options)

	def test_sends_to_the_customer_without_recipients(self):
		alert = self.make()
		self.assertIsInstance(alert, notification.WAsalNotification)
		with patch("wasal_erpnext.notification.frappe.enqueue") as enqueue:
			alert.send(self.customer)
		kwargs = enqueue.call_args.kwargs
		self.assertEqual(kwargs["numbers"], ["966501234567"])
		self.assertEqual(kwargs["text"], f"Hello {self.customer.customer_name}")
		self.assertFalse(kwargs["attach"])

		sent = {"message": {"id": "0b5c3b7e-0000-4000-8000-000000000003", "status": "sent"}}
		with patch("wasal_erpnext.api.call", return_value=sent) as call:
			notification.send_job(
				alert.name, "Customer", self.customer.name, kwargs["numbers"], kwargs["text"], False, None
			)
		self.assertEqual(
			call.call_args.args[2],
			{"to": "966501234567", "reference": self.customer.name, "text": kwargs["text"]},
		)

	def test_other_channels_are_untouched(self):
		alert = self.make(channel="System Notification", subject="Hi")
		with (
			patch("wasal_erpnext.notification.frappe.enqueue") as enqueue,
			patch.object(notification.WAsalNotification, "create_system_notification") as system,
		):
			alert.send(self.customer)
		enqueue.assert_not_called()
		system.assert_called_once()
