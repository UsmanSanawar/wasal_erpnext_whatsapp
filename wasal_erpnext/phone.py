import re


def normalize(raw: str | None, country_code: str = "966") -> str | None:
	"""Digits-only international number (9665XXXXXXXX), or None when there is no usable number.

	Accepts +966 5..., 00966 5..., 9665..., local numbers with a leading 0 (05...)
	and Saudi mobiles without the 0 (5XXXXXXXX); local numbers get the default country code.
	"""
	text = (raw or "").strip()
	digits = re.sub(r"\D", "", text)
	if not digits:
		return None
	if text.startswith("00"):
		digits = digits[2:]
	elif not text.startswith("+") and digits.startswith("0"):
		digits = country_code + digits.lstrip("0")
	elif not text.startswith("+") and country_code == "966" and re.fullmatch(r"5\d{8}", digits):
		digits = country_code + digits
	if not re.fullmatch(r"[1-9]\d{7,14}", digits):
		return None
	return digits


def is_placeholder(raw: str | None, country_code: str = "966") -> bool:
	"""True for an untouched prefill such as "+966 5": treat it as no number."""
	digits = re.sub(r"\D", "", raw or "")
	return len(digits) <= len(country_code) + 1


def saudi_mobile(raw: str | None) -> str | None:
	"""A Saudi mobile number in the Phone field's format (+966-5XXXXXXXX), or None."""
	phone = normalize(raw)
	return f"+966-{phone[3:]}" if phone and re.fullmatch(r"9665\d{8}", phone) else None
