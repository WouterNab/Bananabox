"""Hardware: foto, waarde, barcode, koppelen en filteren."""
import io
from playwright.sync_api import sync_playwright, expect
from PIL import Image, ImageDraw
U="http://127.0.0.1:8000"
def pic():
    im=Image.new("RGB",(600,400),"white"); ImageDraw.Draw(im).rounded_rectangle((60,90,540,310),60,fill="#222"); b=io.BytesIO(); im.save(b,"JPEG"); return b.getvalue()
with sync_playwright() as p:
    b=p.chromium.launch(); errs=[]
    pg=b.new_context(locale="nl-NL", service_workers="block", viewport={"width":390,"height":844}).new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and errs.append(m.text))
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")
    pg.click("#tab-hw"); pg.click("#hwadd"); pg.fill("#hwform [name=name]","PlayStation 5"); pg.click("#hwsave")
    expect(pg.locator("#hwfile")).to_be_visible(); pg.set_input_files("#hwfile",files=[{"name":"a.jpg","mimeType":"image/jpeg","buffer":pic()}]); expect(pg.locator("#hwimg")).to_be_visible()
    pg.click("#hw-worth summary"); pg.fill("#hwform [name=value]","399"); pg.fill("#hwform [name=price]","450"); pg.click("#hwsave"); expect(pg.locator("#hweditor")).to_be_hidden()
    pg.wait_for_timeout(500); pg.screenshot(path="h1.png")
    pg.click("#hwitems .card"); expect(pg.locator("#hwvprice")).to_contain_text("399"); expect(pg.locator("#hwvfacts")).to_contain_text("450"); expect(pg.locator("#hwvcode")).to_be_hidden(); pg.click("#hwvedit"); pg.click("#hw-barcode summary"); pg.click("#hwscan"); pg.fill("#scancode","045496453213"); pg.click("#scanform button"); expect(pg.locator("#hwform [name=barcode]")).to_have_value("0045496453213"); pg.click("#hwsave"); expect(pg.locator("#hweditor")).to_be_hidden(); pg.click("#hwitems .card"); expect(pg.locator("#hwvcode svg")).to_be_visible(); pg.screenshot(path="h4.png"); pg.click("#linkadd"); pg.fill("#hwform [name=name]","DualSense"); pg.click("#hwsave"); expect(pg.locator("#hwfile")).to_be_visible(); pg.click("#hweditor [data-close] >> nth=0")
    pg.click("#hwitems .card >> text=PlayStation 5"); expect(pg.locator("#linkedlist")).to_contain_text("DualSense"); pg.wait_for_timeout(500); pg.screenshot(path="h2.png")
    pg.click("#hwvedit"); pg.wait_for_timeout(500); pg.screenshot(path="h3.png"); pg.click("#hweditor [data-close] >> nth=0")
    pg.click("#hwfilterbutton"); pg.select_option("#hwkind","Controller"); expect(pg.locator("#hwfilterbutton")).to_contain_text("(1)"); expect(pg.locator("#hwitems .card")).to_have_count(1)
    assert not errs, errs
