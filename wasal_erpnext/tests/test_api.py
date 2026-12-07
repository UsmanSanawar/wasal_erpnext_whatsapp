import frappe
from frappe.tests.utils import FrappeTestCase

import wasal_erpnext
from wasal_erpnext.api import ping

TEST_USER = "wasal-ping@example.com"


class TestPing(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not frappe.db.exists("User", TEST_USER):
			frappe.get_doc(
				{"doctype": "User", "email": TEST_USER, "first_name": "WAsal", "send_welcome_email": 0}
			).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_ping_reports_version_and_user(self):
		frappe.set_user(TEST_USER)
		result = ping()
		self.assertEqual(result["version"], wasal_erpnext.__version__)
		self.assertEqual(result["user"], TEST_USER)

	def test_ping_is_not_open_to_guests(self):
		self.assertNotIn(ping, frappe.guest_methods)
		self.assertIn(ping, frappe.whitelisted)
