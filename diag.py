import json, time, urllib.parse, urllib.request
import commons

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": commons.AGENT})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()

terms = ["PlayStation 2", "PlayStation 2 console", "PlayStation 2 Slim", "DualShock 2", "Nintendo 64 controller", "Xbox 360 controller"]
for term in terms:
    for attempt in range(3):
        url = commons.API_URL + "?" + urllib.parse.urlencode(dict(action="query", format="json", generator="search",
            gsrnamespace=6, gsrlimit=12, gsrsearch=term + " filetype:bitmap", prop="imageinfo",
            iiprop="url|extmetadata|mime", iiurlwidth=500))
        status, _, body = get(url)
        data = json.loads(body)
        if "error" not in data: break
        print(term, "error", data["error"]["code"]); time.sleep(8)
    pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"])
    print(f"COMMONS {term!r}: status={status} pages={len(pages)} warnings={data.get('warnings')}")
    for p in pages[:6]:
        i = (p.get("imageinfo") or [{}])[0]
        print("    ", p["title"], i.get("mime"), i.get("thumburl", "")[:60])
    time.sleep(3)
for term in terms + ["PlayStation 2 black", "PS2 Slim black"]:
    status, headers, body = get("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q": term, "page_size": 6}))
    try:
        data = json.loads(body)
        print(f"OPENVERSE {term!r}: status={status} count={data.get('result_count')}", {k: v for k, v in headers.items() if 'ratelimit' in k.lower()} if term == terms[0] else "")
        for r in data.get("results", [])[:6]:
            print("    ", r.get("title"), "|", r.get("source"), r.get("license"), r.get("thumbnail"))
        if term == terms[0] and data.get("results"):
            s, h, b = get(data["results"][0]["thumbnail"])
            print("     thumb", s, h.get("Content-Type"), len(b))
    except Exception as e:
        print(term, status, repr(e), body[:200])
    time.sleep(4)
