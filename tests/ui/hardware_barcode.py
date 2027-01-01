"""Onbekende code aan hardware koppelen en terugvinden."""
from playwright.sync_api import sync_playwright, expect
U="http://127.0.0.1:8000"
with sync_playwright() as p:
    b=p.chromium.launch(); errs=[]
    pg=b.new_context(locale="nl-NL", service_workers="block", viewport={"width":390,"height":844}).new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and errs.append(m.text)); pg.on("dialog",lambda d:d.accept())
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")
    def scan(code, button="#scanbutton"):
        pg.click(button); pg.fill("#scancode",code); pg.click("#scanform button")
    pg.click("#tab-hw"); pg.click("#hwadd"); pg.fill("#hwform [name=name]","Pro Controller"); pg.click("#hwsave"); expect(pg.locator("#hwfile")).to_be_visible(); pg.click("#hweditor [data-close] >> nth=0")
    # onbekende code koppelen aan bestaande hardware
    scan("4006381333931","#hwscanbutton"); pg.click("#scanresults >> text=Het is hardware"); expect(pg.locator("#scanfrontlabel")).to_be_hidden()
    pg.click("#scanresults .duprow >> text=Pro Controller"); expect(pg.locator("#hwview")).to_be_visible(); expect(pg.locator("#hwvcode")).to_contain_text("4006381333931"); pg.click("#hwview [data-close]")
    # daarna herkend, ook vanaf de collectie
    pg.click("#tab-collection"); scan("4006381333931"); expect(pg.locator("#scannote")).to_contain_text("heb je al"); pg.click("#scanresults .duprow >> text=Pro Controller")
    expect(pg.locator("#hwview")).to_be_visible(); expect(pg.locator("#hwitems")).to_be_visible(); pg.click("#hwview [data-close]")
    # nieuwe hardware met code
    pg.click("#tab-collection"); scan("045496453213"); pg.click("#scanresults >> text=Het is hardware"); pg.click("#scanresults >> text=Nieuwe hardware met deze code")
    expect(pg.locator("#hweditor")).to_be_visible(); expect(pg.locator("#hwform [name=barcode]")).to_have_value("0045496453213")
    pg.fill("#hwform [name=name]","Joy-Con"); pg.click("#hwsave"); expect(pg.locator("#hwitems .card")).to_have_count(2)
    assert not errs, errs
