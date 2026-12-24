import time, commons
items=[("PS2","PS2","Zwart","Console"),("PS2 Slim","PS2","Zwart","Console"),("DualShock 2","PS2","Zwart","Controller"),
 ("Nintendo 64","N64","Groen","Console"),("Controller","N64","Rood","Controller"),("Xbox 360 controller","XBOX 360","Wit","Controller"),("Wii Remote","WII","Wit","Controller")]
for name,platform,color,kind in items:
    term=commons.suggestion(name,platform,color,kind)
    try:
        r=commons.search(term, commons.alternatives(name,platform,kind), color)
        print(f"RESULT {term!r}: {len(r)}", [x["title"][5:45] for x in r[:5]])
        if r: print("RESULT   download", len(commons.fetch(r[0]["title"])[0]), r[0]["thumb"][:35])
    except Exception as e:
        print(f"RESULT {term!r}: FOUT {e}")
    time.sleep(3)
