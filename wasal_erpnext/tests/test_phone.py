import unittest

from wasal_erpnext.phone import is_placeholder, normalize, saudi_mobile


class TestPhone(unittest.TestCase):
	def test_international_and_local_numbers(self):
		self.assertEqual(normalize("+966 50 123 4567"), "966501234567")
		self.assertEqual(normalize("00966-50-123-4567"), "966501234567")
		self.assertEqual(normalize("966501234567"), "966501234567")
		self.assertEqual(normalize("0501234567"), "966501234567")
		self.assertEqual(normalize("0501234567", "971"), "971501234567")
		self.assertEqual(normalize("501234567"), "966501234567")
		self.assertEqual(normalize("+501234567"), "501234567")

	def test_bad_numbers(self):
		self.assertIsNone(normalize(""))
		self.assertIsNone(normalize(None))
		self.assertIsNone(normalize("12345"))
		self.assertIsNone(normalize("abc"))

	def test_untouched_prefill_is_no_number(self):
		self.assertTrue(is_placeholder("+966 5"))
		self.assertTrue(is_placeholder(""))
		self.assertFalse(is_placeholder("+966 501234567"))

	def test_saudi_mobile(self):
		self.assertEqual(saudi_mobile("+966 50 123 4567"), "+966-501234567")
		self.assertEqual(saudi_mobile("501234567"), "+966-501234567")
		self.assertIsNone(saudi_mobile("+971501234567"))
		self.assertIsNone(saudi_mobile("0112345678"))
