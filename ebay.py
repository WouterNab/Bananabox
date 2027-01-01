"""Verbinding met de officiële eBay Browse API, met een proefknop voor de beheerder.

De proef slaat niets op; alleen de zoektekst gaat naar eBay.
Staat aan met EBAY_APP_ID en EBAY_CERT_ID bij de container (de sleutels van 'Production').
"""
import base64
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request

from flask import abort, jsonify, request

from i18n import t
from web import admin_required

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search?"
SCOPE = "https://api.ebay.com/oauth/api_scope"
log = logging.getLogger(__name__)


class Failed(Exception):
    """Melding voor de beheerder."""


def keys():
    return (os.environ.get("EBAY_APP_ID", "").strip(), os.environ.get("EBAY_CERT_ID", "").strip())


def _call(req):
    with urllib.request.urlopen(req, timeout=15) as reply:
        return json.loads(reply.read(2_000_000))


def _reason(error):
    """De uitleg van eBay zelf, kort; bevat geen sleutels."""
    try:
        data = json.loads(error.read(10_000))
        first = (data.get("errors") or [{}])[0]
        text = data.get("error_description") or first.get("longMessage") or first.get("message")
    except (OSError, ValueError, AttributeError, IndexError):
        text = None
    return f"{error.code}: {str(text)[:200]}" if text else str(error.code)


def token():
    app_id, cert_id = keys()
    if not app_id or not cert_id:
        raise Failed(t("Vul EBAY_APP_ID en EBAY_CERT_ID in bij de container in Unraid."))
    login = base64.b64encode(f"{app_id}:{cert_id}".encode()).decode()
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": SCOPE}).encode()
    try:
        return _call(urllib.request.Request(TOKEN_URL, body, {
            "Authorization": "Basic " + login,
            "Content-Type": "application/x-www-form-urlencoded"}))["access_token"]
    except urllib.error.HTTPError as error:
        raise Failed(t("eBay weigert de sleutels ({0}). Gebruik de sleutels van Production, en controleer "
                       "of die niet meer op 'disabled' staan.", _reason(error))) from None


def items(token, query):
    """Aanbiedingen op eBay Nederland voor deze zoekvraag."""
    try:
        data = _call(urllib.request.Request(SEARCH_URL + urllib.parse.urlencode(query), headers={
            "Authorization": "Bearer " + token, "X-EBAY-C-MARKETPLACE-ID": "EBAY_NL"}))
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise Failed(t("De daglimiet van eBay is bereikt. Probeer het morgen.")) from None
        raise Failed(t("De sleutels werken, maar zoeken mag niet ({0}).", _reason(error))) from None
    found = []
    for row in data.get("itemSummaries") or []:
        price = row.get("price") or {}
        found.append({"title": str(row.get("title", ""))[:120], "price": str(price.get("value", "")),
                      "currency": str(price.get("currency", ""))})
    return {"total": int(data.get("total") or 0), "items": found}


def search(text):
    barcode = text.isascii() and text.isdigit() and 8 <= len(text) <= 14
    return items(token(), {"gtin" if barcode else "q": text, "limit": 5})


def register(app):
    @app.post("/api/ebay/test")
    @admin_required
    def ebay_test():
        text = str((request.get_json(silent=True) or {}).get("q") or "").strip()[:100]
        if not text:
            abort(400, "Vul eerst een naam in.")
        try:
            return jsonify(search(text))
        except Failed as error:
            return jsonify(error_text=str(error))
        except (OSError, ValueError, KeyError, TypeError) as error:
            log.warning("eBay-test mislukt: %s", type(error).__name__)
            return jsonify(error_text=t("eBay is niet bereikbaar."))
