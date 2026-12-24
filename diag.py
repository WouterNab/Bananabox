import time, urllib.parse
import commons

terms = ["PlayStation 2 black", "PlayStation 2", "PS2 Slim black", "PS2 Slim Zwart", "PlayStation 2 Slim",
         "PlayStation 2 DualShock 2 controller black", "DualShock 2", "Nintendo 64 controller green",
         "Xbox 360 controller white", "Wii Remote white"]
for term in terms:
    try:
        found = commons.search(term)
        print(f"{term!r}: {len(found)}", [r["title"] for r in found[:4]])
    except Exception as error:
        print(f"{term!r}: FOUT {error!r} {error.__context__!r}")
    time.sleep(1)
url = commons.API_URL + "?" + urllib.parse.urlencode(dict(action="query", format="json", generator="search",
    gsrnamespace=6, gsrlimit=2, gsrsearch="PlayStation 2 filetype:bitmap", prop="imageinfo",
    iiprop="url|extmetadata|mime", iiurlwidth=500))
print(commons._http(url)[:1500])
try:
    r = commons.search("PlayStation 2")
    print("download", len(commons.fetch(r[0]["title"])[0]))
except Exception as error:
    print("download FOUT", repr(error), repr(error.__context__))
