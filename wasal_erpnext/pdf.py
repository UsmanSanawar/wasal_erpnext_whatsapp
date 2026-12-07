import os
import shutil
import subprocess
import tempfile

import frappe
from frappe.utils import scrub_urls
from frappe.utils.pdf import inline_private_images

CHROME_BINARIES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")


def get_pdf(doctype: str, name: str, print_format: str) -> bytes:
	"""The document's PDF, made with headless Chrome when the server has it, else with Frappe's own PDF."""
	chrome = _chrome()
	if chrome and not _uses_own_generator(print_format):
		html = frappe.get_print(doctype, name, print_format=print_format)
		try:
			return _render(chrome, html)
		except (OSError, subprocess.SubprocessError):
			frappe.log_error(title="WAsal: Chrome could not make the PDF")
	return frappe.get_print(doctype, name, print_format=print_format, as_pdf=True)


def _chrome() -> str | None:
	return next(filter(None, map(shutil.which, CHROME_BINARIES)), None)


def _uses_own_generator(print_format: str) -> bool:
	"""Print formats that pick a PDF generator themselves (Frappe v15+) keep it."""
	if not frappe.get_meta("Print Format").has_field("pdf_generator"):
		return False
	return frappe.db.get_value("Print Format", print_format, "pdf_generator") not in (None, "", "wkhtmltopdf")


def _page_style() -> str:
	settings = frappe.get_cached_doc("Print Settings")
	size = settings.pdf_page_size or "A4"
	if size == "Custom" and settings.pdf_page_width and settings.pdf_page_height:
		size = f"{settings.pdf_page_width}mm {settings.pdf_page_height}mm"
	elif size == "Custom":
		size = "A4"
	return f"<style>@page {{ size: {size}; margin: 10mm 15mm; }}</style>"


def _render(chrome: str, html: str) -> bytes:
	html = inline_private_images(scrub_urls(html))
	with tempfile.TemporaryDirectory(prefix="wasal-pdf-") as folder:
		source = os.path.join(folder, "print.html")
		target = os.path.join(folder, "print.pdf")
		with open(source, "w", encoding="utf-8") as f:
			f.write(_page_style() + html)
		subprocess.run(
			[
				chrome,
				"--headless",
				"--disable-gpu",
				"--no-sandbox",
				"--no-pdf-header-footer",
				"--run-all-compositor-stages-before-draw",
				f"--user-data-dir={os.path.join(folder, 'profile')}",
				f"--print-to-pdf={target}",
				source,
			],
			check=True,
			capture_output=True,
			timeout=120,
		)
		with open(target, "rb") as f:
			return f.read()
