"""Tekst comprimeren, zodat de collectie en de scripts sneller op je telefoon staan."""
import gzip

from flask import request

TYPES = ("text/", "application/json", "application/javascript", "application/manifest+json",
         "image/svg+xml")


def register(app):
    cache = {}  # vaste bestanden hoeven maar één keer ingepakt te worden

    @app.after_request
    def compress(response):
        if (response.status_code != 200 or "Content-Encoding" in response.headers
                or not (response.mimetype or "").startswith(TYPES)):
            return response
        response.vary.add("Accept-Encoding")
        if "gzip" not in request.accept_encodings or request.method == "HEAD":
            return response
        static = request.path.startswith("/static/")
        response.direct_passthrough = False  # bestanden eerst inlezen
        data = response.get_data()
        if len(data) < 1000:
            return response
        key = (request.path, response.headers.get("ETag")) if static else None
        packed = cache.get(key) if key else None
        if packed is None:
            packed = gzip.compress(data, compresslevel=6, mtime=0)
            if key:
                cache[key] = packed
        response.set_data(packed)
        response.headers["Content-Encoding"] = "gzip"
        response.headers.pop("Accept-Ranges", None)
        etag = response.get_etag()[0]
        if etag:  # zelfde inhoud, andere verpakking
            response.set_etag(etag, weak=True)
        return response
