"""Meertaligheid. De Nederlandse tekst is de sleutel; lang/en.json geeft het Engels.

Dezelfde woordenlijst gaat naar de browser (static/i18n.js).
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from flask import g, has_request_context, request

LANGUAGES = ("nl", "en")


@lru_cache
def dictionary(lang):
    if lang == "nl":
        return {}
    return json.loads((Path(__file__).parent / "lang" / f"{lang}.json").read_text(encoding="utf-8"))


def browser_language():
    """Voor wie nog niets koos: de taal van de browser; anderstaligen krijgen Engels."""
    if not request.accept_languages:
        return "nl"
    return request.accept_languages.best_match(LANGUAGES) or "en"


def language():
    return g.get("lang", "nl") if has_request_context() else "nl"


def t(text, *args):
    found = dictionary(language()).get(text, text)
    return found.format(*args) if args else found


@lru_cache
def _patterns(lang):
    """Sleutels met {0}: om een al ingevulde melding alsnog te kunnen vertalen."""
    result = []
    for key, value in dictionary(lang).items():
        if re.search(r"\{\d\}", key):
            regex = "".join("(.*?)" if part.startswith("{") else re.escape(part)
                            for part in re.split(r"(\{\d\})", key))
            result.append((re.compile(regex, re.S), value))
    return result


def message(text):
    """Vertaalt een foutmelding of waarschuwing, ook als er al gegevens in zijn gezet."""
    lang = language()
    if lang == "nl" or not isinstance(text, str):
        return text
    if text in dictionary(lang):
        return dictionary(lang)[text]
    for regex, value in _patterns(lang):
        match = regex.fullmatch(text)
        if match:
            return value.format(*match.groups())
    return text


def original(value):
    """De opgeslagen (Nederlandse) waarde bij een vertaalde, bijvoorbeeld uit een Excel."""
    text = str(value or "").strip().lower()
    for lang in LANGUAGES:
        for key, translated in dictionary(lang).items():
            if translated.lower() == text:
                return key
    return value
