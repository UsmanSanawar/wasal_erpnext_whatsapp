import shutil
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from wasal_erpnext import api, customer, pdf
from wasal_erpnext.client import WAsalError

SENDER = "wasal-sender@example.com"
OUTSIDER = "wasal-outsider@example.com"


def leaf(doctype, name_field, name):
	existing = frappe.db.get_value(doctype, {"is_group": 0})
	if existing:
		return existing
	parent_field = "parent_" + frappe.scrub(doctype)
	root = frappe.db.get_value(doctype, {"is_group": 1})
	frappe.get_doc({"doctype": doctype, name_field: name, "is_group": 0, parent_field: root}).insert(
		ignore_permissions=True
	)
	return name


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "WAsal", "send_welcome_email": 0}
		)
		user.insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.add_roles(*roles)


def make_customer():
	if not frappe.db.exists("Customer", "WAsal Test Customer"):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": "WAsal Test Customer",
				"customer_group": leaf("Customer Group", "customer_group_name", "WAsal Test Group"),
				"territory": leaf("Territory", "territory_name", "WAsal Test Territory"),
			}
		).insert(ignore_permissions=True)
	return "WAsal Test Customer"


class TestWAsal(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(SENDER, ["WAsal User", "Accounts User", "Sales User"])
		make_user(OUTSIDER, ["Accounts User"])
		make_customer()
		cls.quotation = cls._quotation()

	@staticmethod
	def _quotation():
		company = frappe.db.get_value("Company", {}) or None
		if not company:
			return None
		item = "WAsal Test Item"
		if not frappe.db.exists("Item", item):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": item,
					"item_group": leaf("Item Group", "item_group_name", "WAsal Test Items"),
					"stock_uom": "Nos",
					"is_stock_item": 0,
				}
			).insert(ignore_permissions=True)
		q = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Customer",
				"party_name": "WAsal Test Customer",
				"company": company,
				"items": [{"item_code": item, "qty": 1, "rate": 100}],
			}
		)
		q.insert(ignore_permissions=True)
		return q.name

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_setup_created_role_field_and_templates(self):
		self.assertTrue(frappe.db.exists("Role", "WAsal User"))
		self.assertTrue(frappe.get_meta("Customer").has_field("wasal_whatsapp_number"))
		types = [r.document_type for r in frappe.get_single("WAsal Settings").templates]
		self.assertIn("Sales Invoice", types)

	def test_customer_number_is_kept_and_check_reset(self):
		c = frappe.get_doc("Customer", "WAsal Test Customer")
		c.wasal_whatsapp_number = "+971-501234567"
		c.wasal_whatsapp_status = "On WhatsApp"
		c.save(ignore_permissions=True)
		self.assertEqual(c.wasal_whatsapp_number, "+971-501234567")
		self.assertIsNone(c.wasal_whatsapp_status)

		c.wasal_whatsapp_number = "+966-"
		c.save(ignore_permissions=True)
		self.assertIsNone(c.wasal_whatsapp_number)

	def test_customer_number_is_filled_from_contact(self):
		c = frappe.get_doc("Customer", "WAsal Test Customer")
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "WAsal Contact",
				"phone_nos": [{"phone": "0507770000", "is_primary_mobile_no": 1}],
				"links": [{"link_doctype": "Customer", "link_name": c.name}],
			}
		).insert(ignore_permissions=True)
		try:
			c.reload()
			c.wasal_whatsapp_number = None
			c.save(ignore_permissions=True)
			self.assertEqual(c.wasal_whatsapp_number, "+966-507770000")
		finally:
			contact.delete(ignore_permissions=True)

	def test_existing_customers_get_the_number_from_a_contact(self):
		frappe.db.set_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number", None)
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "WAsal Contact",
				"phone_nos": [{"phone": "0559204859", "is_primary_mobile_no": 1}],
				"links": [{"link_doctype": "Customer", "link_name": "WAsal Test Customer"}],
			}
		).insert(ignore_permissions=True)
		try:
			self.assertEqual(
				frappe.db.get_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number"),
				"+966-559204859",
			)
			frappe.db.set_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number", None)
			self.assertGreaterEqual(customer.fill_missing_numbers(), 1)
			self.assertEqual(
				frappe.db.get_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number"),
				"+966-559204859",
			)
		finally:
			contact.delete(ignore_permissions=True)

	def test_customer_number_comes_from_the_address_when_no_contact_has_one(self):
		frappe.db.set_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number", None)
		address = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": "WAsal Address",
				"address_line1": "Street 1",
				"city": "Jeddah",
				"country": "Saudi Arabia",
				"phone": "0558308217",
				"links": [{"link_doctype": "Customer", "link_name": "WAsal Test Customer"}],
			}
		).insert(ignore_permissions=True)
		try:
			self.assertEqual(
				frappe.db.get_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number"),
				"+966-558308217",
			)
		finally:
			address.delete(ignore_permissions=True)

	def test_customer_number_is_checked_after_save_in_the_background(self):
		c = frappe.get_doc("Customer", "WAsal Test Customer")
		c.wasal_whatsapp_number = "+966-507654321"
		with (
			patch("wasal_erpnext.api.call") as call,
			patch("wasal_erpnext.customer.frappe.enqueue") as enqueue,
		):
			c.save(ignore_permissions=True)
		call.assert_not_called()
		self.assertEqual(enqueue.call_args.kwargs["customer"], c.name)

		with patch("wasal_erpnext.api.call", return_value={"onWhatsApp": True}) as call:
			customer.check_number_job(c.name)
		self.assertEqual(call.call_args.args[1], "/numbers/966507654321")
		self.assertEqual(frappe.db.get_value("Customer", c.name, "wasal_whatsapp_status"), "On WhatsApp")

		c.reload()
		with patch("wasal_erpnext.customer.frappe.enqueue") as enqueue:
			c.save(ignore_permissions=True)
		enqueue.assert_not_called()

	def test_check_number_marks_customer(self):
		frappe.db.set_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number", "966501234567")
		frappe.set_user(SENDER)
		with patch("wasal_erpnext.api.call", return_value={"onWhatsApp": False}):
			r = api.check_number("+966501234567", customer="WAsal Test Customer")
		self.assertTrue(r["ok"])
		self.assertFalse(r["on_whatsapp"])
		self.assertEqual(
			frappe.db.get_value("Customer", "WAsal Test Customer", "wasal_whatsapp_status"), "Not on WhatsApp"
		)

	def test_check_number_reports_problems_without_raising(self):
		frappe.set_user(SENDER)
		with patch("wasal_erpnext.api.call", side_effect=WAsalError("WhatsApp is not connected yet.", "x")):
			r = api.check_number("+966501234567")
		self.assertFalse(r["ok"])
		self.assertEqual(r["message"], "WhatsApp is not connected yet.")
		self.assertFalse(api.check_number("+966 5")["ok"])

	def test_only_wasal_users_can_send(self):
		frappe.set_user(OUTSIDER)
		self.assertRaises(frappe.PermissionError, api.check_number, "+966501234567")

	def test_auto_send_on_submit(self):
		if not self.quotation:
			self.skipTest("needs a company and a sales item")
		settings = frappe.get_single("WAsal Settings")
		row = next(r for r in settings.templates if r.document_type == "Quotation")
		doc = frappe.get_doc("Quotation", self.quotation)
		try:
			with patch("wasal_erpnext.api.frappe.enqueue") as enqueue:
				api.on_submit(doc)
			enqueue.assert_not_called()

			row.auto_send = 1
			settings.save(ignore_permissions=True)
			with patch("wasal_erpnext.api.frappe.enqueue") as enqueue:
				api.on_submit(doc)
			self.assertEqual(enqueue.call_args.kwargs["name"], self.quotation)

			frappe.db.set_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number", "966501234567")
			sent = {"message": {"id": "0b5c3b7e-0000-4000-8000-000000000002", "status": "sent"}}
			with (
				patch("wasal_erpnext.api.get_pdf", return_value=b"%PDF-1.4"),
				patch("wasal_erpnext.api.call", return_value=sent) as call,
			):
				api.auto_send("Quotation", self.quotation)
			self.assertEqual(call.call_args.args[2]["to"], "966501234567")
		finally:
			row.auto_send = 0
			settings.save(ignore_permissions=True)

	def test_separate_numbers_send_from_the_document_company(self):
		if not self.quotation:
			self.skipTest("needs a company and a sales item")
		frappe.db.set_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number", "966501234567")
		doc = frappe.get_doc("Quotation", self.quotation)
		sent = {
			"message": {
				"id": "0b5c3b7e-0000-4000-8000-000000000004",
				"status": "sent",
				"fromNumber": "966500000002",
			}
		}
		settings = frappe.get_single("WAsal Settings")
		try:
			for mode, company in (
				("One number for all companies", ""),
				("Separate number per company", doc.company),
			):
				settings.number_mode = mode
				settings.save(ignore_permissions=True)
				with (
					patch("wasal_erpnext.api.get_pdf", return_value=b"%PDF-1.4"),
					patch("wasal_erpnext.api.call", return_value=sent) as call,
				):
					r = api._send(doc, "+966501234567", "Hi")
				self.assertEqual(call.call_args.kwargs["company"], company)
				log = frappe.get_doc("WAsal Message", r["log"])
				self.assertEqual((log.company, log.from_number), (doc.company, "966500000002"))
		finally:
			settings.number_mode = "One number for all companies"
			settings.save(ignore_permissions=True)

	def test_send_document(self):
		if not self.quotation:
			self.skipTest("needs a company and a sales item")
		frappe.db.set_value("Customer", "WAsal Test Customer", "wasal_whatsapp_number", "966501234567")
		frappe.set_user(SENDER)
		defaults = api.get_send_defaults("Quotation", self.quotation)
		self.assertEqual(defaults["number"], "966501234567")
		self.assertIn(self.quotation, defaults["message"])

		sent = {"message": {"id": "0b5c3b7e-0000-4000-8000-000000000001", "status": "sent"}}
		with (
			patch("wasal_erpnext.api.get_pdf", return_value=b"%PDF-1.4"),
			patch("wasal_erpnext.api.call", return_value=sent) as call,
		):
			r = api.send_document("Quotation", self.quotation, "+966501234567", "Hello")
		self.assertTrue(r["ok"], r)
		body = call.call_args.args[2]
		self.assertEqual(body["to"], "966501234567")
		self.assertEqual(body["document"]["base64"], "JVBERi0xLjQ=")
		log = frappe.get_doc("WAsal Message", r["log"])
		self.assertEqual((log.status, log.reference_name, log.sent_by), ("Sent", self.quotation, SENDER))

	def test_send_failure_is_logged_and_friendly(self):
		if not self.quotation:
			self.skipTest("needs a company and a sales item")
		frappe.set_user(SENDER)
		with (
			patch("wasal_erpnext.api.get_pdf", return_value=b"%PDF-1.4"),
			patch(
				"wasal_erpnext.api.call",
				side_effect=WAsalError("This number does not have WhatsApp.", "not_on_whatsapp"),
			),
		):
			r = api.send_document("Quotation", self.quotation, "+966509999999")
		self.assertFalse(r["ok"])
		self.assertEqual(frappe.db.get_value("WAsal Message", r["log"], "status"), "Failed")

		self.assertFalse(api.send_document("Quotation", self.quotation, "+966 5")["ok"])

	def test_pdf_is_made_with_chrome_when_the_server_has_it(self):
		if not self.quotation:
			self.skipTest("no company")
		if not pdf._chrome():
			self.skipTest("no Chrome on this machine")
		html = '<html dir="rtl"><body><h1>فاتورة ضريبية</h1></body></html>'
		with patch("wasal_erpnext.pdf.frappe.get_print", return_value=html) as get_print:
			content = pdf.get_pdf("Quotation", self.quotation, "Standard")
		self.assertTrue(content.startswith(b"%PDF"))
		self.assertIn(b"Skia/PDF", content)
		get_print.assert_called_once_with("Quotation", self.quotation, print_format="Standard")

	def test_pdf_falls_back_to_frappe_without_chrome(self):
		if not self.quotation:
			self.skipTest("no company")
		if not shutil.which("wkhtmltopdf"):
			self.skipTest("no wkhtmltopdf on this machine")
		with patch("wasal_erpnext.pdf._chrome", return_value=None):
			content = pdf.get_pdf("Quotation", self.quotation, "Standard")
		self.assertTrue(content.startswith(b"%PDF"))
		self.assertNotIn(b"Skia/PDF", content)

	def test_company_print_format_comes_before_the_default(self):
		company = frappe.db.get_value("Company", {})
		if not company:
			self.skipTest("no company")
		make_test_print_format()
		settings = frappe.get_doc("WAsal Settings")
		default = api._default_print_format("Quotation")
		settings.print_format_per_company = 1
		settings.append(
			"company_print_formats",
			{"document_type": "Quotation", "rule_company": company, "print_format": "WAsal Test Quotation"},
		)
		settings.save(ignore_permissions=True)
		try:
			self.assertEqual(api._default_print_format("Quotation", company), "WAsal Test Quotation")
			self.assertEqual(api._default_print_format("Quotation", "Some Other Company"), default)
			self.assertEqual(api._default_print_format("Quotation"), default)
			settings.company_print_formats[0].print_format = None
			settings.save(ignore_permissions=True)
			self.assertEqual(api._default_print_format("Quotation", company), default)
			settings.company_print_formats[0].print_format = "WAsal Test Quotation"
			settings.print_format_per_company = 0
			settings.save(ignore_permissions=True)
			self.assertEqual(api._default_print_format("Quotation", company), default)
			settings.print_format_per_company = 1
			settings.append(
				"company_print_formats",
				{
					"document_type": "Quotation",
					"rule_company": company,
					"print_format": "WAsal Test Quotation",
				},
			)
			self.assertRaises(frappe.ValidationError, settings.save, ignore_permissions=True)
		finally:
			settings.reload()
			settings.company_print_formats = []
			settings.print_format_per_company = 0
			settings.save(ignore_permissions=True)

	def test_print_format_rules_pick_the_most_specific_row(self):
		company = frappe.db.get_value("Company", {})
		if not company:
			self.skipTest("no company")
		make_test_print_format()
		settings = frappe.get_doc("WAsal Settings")
		settings.print_format_per_company = 1
		for rule_company, invoice_type in ((None, "B2C"), (None, "Return"), (company, "B2C Return")):
			row = settings.append(
				"company_print_formats",
				{
					"document_type": "Quotation",
					"invoice_type": invoice_type,
					"print_format": "WAsal Test Quotation",
				},
			)
			row.rule_company = rule_company
		settings.save(ignore_permissions=True)
		try:
			pick = api._default_print_format
			self.assertEqual(
				pick("Quotation", company, ["B2C Return", "Return", "All"]), "WAsal Test Quotation"
			)
			self.assertEqual(pick("Quotation", "Other", ["B2C", "All"]), "WAsal Test Quotation")
			self.assertEqual(
				pick("Quotation", "Other", ["B2B Return", "Return", "All"]), "WAsal Test Quotation"
			)
			self.assertNotEqual(pick("Quotation", "Other", ["B2B", "All"]), "WAsal Test Quotation")
			invoice = frappe.new_doc("Sales Invoice")
			invoice.customer = "WAsal Test Customer"
			invoice.is_return = 1
			self.assertEqual(api._invoice_types(invoice)[-2:], ["Return", "All"])
			invoice.is_return = 0
			self.assertEqual(api._invoice_types(invoice)[-1], "All")
		finally:
			settings.reload()
			settings.company_print_formats = []
			settings.print_format_per_company = 0
			settings.save(ignore_permissions=True)


def make_test_print_format():
	if not frappe.db.exists("Print Format", "WAsal Test Quotation"):
		frappe.get_doc(
			{
				"doctype": "Print Format",
				"name": "WAsal Test Quotation",
				"doc_type": "Quotation",
				"module": "WAsal",
				"standard": "No",
				"custom_format": 1,
				"print_format_type": "Jinja",
				"html": "<p>{{ doc.name }}</p>",
			}
		).insert(ignore_permissions=True)
