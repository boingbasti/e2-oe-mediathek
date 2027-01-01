# -*- coding: utf-8 -*-
# filters.py
# Filter fuer Fassungen, Trailer und Sprache
#
# MediathekViewWeb hat kein Feld fuer Sprache, Audiodeskription oder
# Gebaerdensprache. Erkannt wird das an Woertern in Titel, Thema und Beschreibung.

from __future__ import unicode_literals

import re

from downloader import load_settings, save_settings

_FLAGS = re.IGNORECASE | re.UNICODE

_AUDIO_DESCRIPTION = re.compile(r"audio-?\s?des[ck]ription|h(?:ö|oe)r(?:fassung|film)\b|\bmit AD\b", _FLAGS)
_AUDIO_SHORT       = re.compile(r"\(AD\)")  # nur in Grossbuchstaben
_SIGN_LANGUAGE     = re.compile(r"gebärdensprach|\bÖGS\b|\bDGS\b", _FLAGS)
# Nur der Hinweis in Klammern: "Tagesschau mit Gebaerdensprache" ist eine eigene Sendung
_NOTE       = re.compile(r"[(\[][^)\]]*(?:audio-?\s?des[ck]ription|hörfassung|gebärdensprache|\bÖGS\b|\bDGS\b)[^)\]]*[)\]]", _FLAGS)
_NOTE_SHORT = re.compile(r"[(\[][^)\]]*\bAD\b[^)\]]*[)\]]", re.UNICODE)
# Diese Woerter gehen auch an den Server, sonst gibt es je Seite nur wenige Treffer
_WORDS = {"audio": ("Audiodeskription", "Hörfassung"), "sign": ("Gebärdensprache", "ÖGS")}

_ORIGINAL = re.compile(r"\(\s*(?:OV|OmU|OmeU|OmdU)\s*\)|\boriginal(?:version|fassung|ton)\b|\bOmU\b|\bin originalsprache\b", _FLAGS)
_LANGUAGE_CHANNELS = {"ARTE.FR": "fr", "ARTE.EN": "en", "ARTE.ES": "es", "ARTE.PL": "pl", "ARTE.IT": "it"}
_LANGUAGE_NAMES = (
    ("en", "englisch|english"),
    ("fr", "französisch|fran[cç]ais|french"),
    ("es", "spanisch|español|spanish"),
    ("it", "italienisch|italiano|italian"),
    ("pl", "polnisch|polski|polish"),
)
_LANGUAGE_TAGS = [
    (language, re.compile(r"[(\[]\s*(?:(?:OV|OmU)[ ,/-]*)?(?:in |auf )?(?:" + names + r")\s*(?:[ ,/-]*(?:OV|OmU))?\s*[)\]]", _FLAGS))
    for language, names in _LANGUAGE_NAMES
]
# Nur kurze: es gibt auch Sendungen ueber Trailer und eine Serie "Trailer.AT"
_TRAILER = re.compile(r"\b(?:vorschau)?(?:trailer|teaser)\b(?! park)|^vorschau(?::| folge\b| [\"„])", _FLAGS)
_TRAILER_SECONDS = 360

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_COMMON_WORDS = {
    "de": set("der die das und ist nicht ein eine mit von für auf den dem zu sich auch wie im wird hat sind als aus bei nach über zum zur dass werden wurde".split()),
    "en": set("the and of with that are this from they his her their which have you your been would there what about".split()),
    "fr": set("les est une et pour dans pas qui sur avec sont mais cette vous nous ont fait aux ses leur".split()),
    "es": set("los las del una por con para que sus pero como esta está más sobre también entre desde".split()),
    "it": set("gli della che non sono nel anche come più alla delle dei questo essere suo loro".split()),
    "pl": set("nie jest się na że jak ale po przez oraz tego który które jego".split()),
}


def _u(val):
    """Unicode-String in Python 2 und 3."""
    if isinstance(val, bytes):
        return val.decode("utf-8", "replace")
    return val or ""


class ProgramFilter(object):
    """Entscheidet, welche Sendungen angezeigt werden. Ohne Argumente gilt der
    Standard des Plugins: nur normale Fassungen, alle Sprachen."""

    def __init__(self, versions="hide", language="all", trailers="all"):
        self.versions = versions
        self.language = language
        self.trailers = trailers
        self.foreign  = language not in ("all", "de")

    def get_queries(self, channel, category):
        words = _WORDS.get(self.versions, ())
        if self.versions == "audio" and (channel == "KiKA" or category):
            # KiKA schreibt nur "(AD)", anderswo wuerde das zu viel anderes finden
            words += ("AD",)
        return [{"fields": ["title", "description"], "query": word} for word in words]

    def is_special_version(self, title):
        title = _u(title)
        return bool(_NOTE.search(title) or _NOTE_SHORT.search(title))

    def is_trailer(self, title, topic, seconds):
        return seconds <= _TRAILER_SECONDS and bool(_TRAILER.search(title) or topic.lower() in ("trailer", "teaser"))

    def get_language(self, title, topic, description, channel):
        """Gibt de, en, fr, es, it, pl oder "original" zurueck (andere Sprache,
        aber nicht bekannt welche)."""
        language = _LANGUAGE_CHANNELS.get(channel.upper())
        if language:
            return language
        head = title + " " + topic
        for language, pattern in _LANGUAGE_TAGS:
            if pattern.search(head):
                return language
        words = _WORD.findall((head + " " + description[:600]).lower())
        counts = dict((name, sum(1 for word in words if word in common)) for name, common in _COMMON_WORDS.items())
        best = max((name for name in sorted(counts) if name != "de"), key=counts.get)
        if counts[best] >= 3 and counts[best] > 2 * counts["de"]:
            return best
        return "original" if _ORIGINAL.search(head) else "de"

    def is_visible(self, title, topic, description, channel, seconds=0):
        title, topic, description, channel = _u(title), _u(topic), _u(description), _u(channel)
        if self.versions == "hide":
            if self.is_special_version(title):
                return False
        elif self.versions == "audio":
            head = title + " " + topic
            if not (_AUDIO_DESCRIPTION.search(head) or _AUDIO_SHORT.search(head)):
                return False
        elif self.versions == "sign":
            if not _SIGN_LANGUAGE.search(title + " " + topic):
                return False
        if self.trailers == "hide" and self.is_trailer(title, topic, seconds):
            return False
        if self.language == "all":
            return True
        language = self.get_language(title, topic, description, channel)
        return language != "de" if self.language == "foreign" else language == self.language


# ------------------------------------------------------------------
# Auswahl des Nutzers, gilt fuer alle Listen ausser Favoriten und ZDF UHD
# (Name, Settings-Schluessel, Ueberschrift, Auswahl) - der erste Wert ist der Standard
# ------------------------------------------------------------------
FILTERS = (
    ("versions", "filter_versions", "Fassungen", (
        ("Nur normale", "hide"),
        ("Alle Fassungen", "all"),
        ("Nur Hörfassungen", "audio"),
        ("Nur Gebärdensprache", "sign"),
    )),
    ("trailers", "filter_trailers", "Trailer", (
        ("Ohne Trailer", "hide"),
        ("Mit Trailern", "all"),
    )),
    ("language", "filter_language", "Sprache", (
        ("Alle Sprachen", "all"),
        ("Deutsch", "de"),
        ("Nicht Deutsch", "foreign"),
        ("Englisch", "en"),
        ("Französisch", "fr"),
        ("Spanisch", "es"),
        ("Italienisch", "it"),
        ("Polnisch", "pl"),
    )),
)


def _get_entry(name):
    return [entry for entry in FILTERS if entry[0] == name][0]


def get_filter_value(name):
    _, key, _, choices = _get_entry(name)
    value = load_settings().get(key)
    return value if value in [choice[1] for choice in choices] else choices[0][1]


def set_filter_value(name, value):
    s = load_settings()
    s[_get_entry(name)[1]] = value
    save_settings(s)


def get_filter_text(name):
    value = get_filter_value(name)
    return [label for label, choice in _get_entry(name)[3] if choice == value][0]


def get_program_filter(search_term=None):
    # Wer nach Trailern sucht, will sie auch sehen
    trailers = "all" if _TRAILER.search(_u(search_term)) else get_filter_value("trailers")
    return ProgramFilter(get_filter_value("versions"), get_filter_value("language"), trailers)


def get_active_filter_text():
    """Was vom Standard abweicht, fuer die Statuszeile."""
    return ", ".join([get_filter_text(entry[0]) for entry in FILTERS if get_filter_value(entry[0]) != entry[3][0][1]])


def is_filter_active():
    return bool(get_active_filter_text())
