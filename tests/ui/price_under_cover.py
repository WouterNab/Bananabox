"""Prijs en streepjescode onder de cover, aan en uit."""
import io
from playwright.sync_api import sync_playwright, expect
U="http://127.0.0.1:8000"
with sync_playwright() as p:
    b=p.chromium.launch(); errs=[]
    pg=b.new_context(locale="nl-NL", service_workers="block", viewport={"width":390,"height":844}).new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and errs.append(m.text))
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")
    csrf=pg.get_attribute("meta[name=csrf]","content")
    assert pg.request.post(U+"/api/games",data={"title":"Testspel","platform":"PS4","barcode":"0711719440017","value":24.5},headers={"X-CSRF-Token":csrf}).ok
    pg.reload(); pg.click("#games .card >> nth=0"); expect(pg.locator("#viewcode")).to_be_visible(); expect(pg.locator("#viewcode span")).to_have_text("0711719440017")
    expect(pg.locator("#viewprice")).to_contain_text("24,50"); pg.locator("#viewcode").screenshot(path="code.png"); pg.screenshot(path="view.png")
    pg.click("#gameview [data-close] >> nth=0"); pg.click("#menu"); pg.click(".settings-nav [data-page=covers]"); pg.locator("#showbarcodes").uncheck(); pg.locator("#showprices").uncheck(); pg.wait_for_timeout(800)
    pg.reload(); pg.click("#tab-collection"); pg.click("#games .card >> nth=0"); expect(pg.locator("#viewcode")).to_be_hidden(); expect(pg.locator("#viewprice")).to_be_hidden()
    assert not errs, errs
