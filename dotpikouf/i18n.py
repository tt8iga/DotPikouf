"""The editor defaults to English. User-authored names and strings are preserved."""

from .locale_text import ENGLISH

_language = "en"


def set_language(code):
    global _language
    _language = code if code in ("en", "ja") else "en"


def language():
    return _language


def loc(english, japanese):
    return japanese if _language == "ja" else english


def english(message):
    return ENGLISH.get(message, message)


def tr(message, *values):
    text = message if _language == "ja" else english(message)
    return text.format(*values) if values else text
