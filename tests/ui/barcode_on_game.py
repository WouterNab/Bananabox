"""Streepjescode bij een bestaande game zoeken en scannen."""
from playwright.sync_api import sync_playwright, expect
U="http://127.0.0.1:8000"
with sync_playwright() as p:
    b=p.chromium.launch(); errs=[]
    pg=b.new_context(locale="nl-NL", service_workers="block", viewport={"width":390,"height":844}).new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("dialog",lambda d:d.accept())
    pg.route("**/barcode/search", lambda r: r.fulfill(json={"results":[{"code":"5030935999999","name":"Testspel PS2"}]}))
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")
    csrf=pg.get_attribute("meta[name=csrf]","content")
    assert pg.request.post(U+"/api/games",data={"title":"Testspel","platform":"PS2"},headers={"X-CSRF-Token":csrf}).ok
    pg.reload(); pg.click("#games .card >> nth=0"); expect(pg.locator("#viewbarcode")).to_have_count(0); pg.click("#viewedit")
    code=pg.locator("#barcodebox input[name=barcode]")
    expect(code).to_be_hidden(); pg.click("#barcodebox summary")
    pg.click("#formfind"); pg.click("#barcodehits button"); expect(code).to_have_value("5030935999999")
    pg.click("#formscan"); expect(pg.locator("#scannote")).to_contain_text("van Testspel"); pg.fill("#scancode","4006381333931"); pg.click("#scanform button")
    expect(pg.locator("#scan")).to_be_hidden(); expect(code).to_have_value("4006381333931")
    pg.locator("#barcodebox").scroll_into_view_if_needed(); pg.screenshot(path="x.png")
    pg.click("#save"); expect(pg.locator("#editor")).to_be_hidden()
    assert pg.request.get(U+"/api/games").json()[0]["barcode"]=="4006381333931"
    pg.reload(); pg.click("#scanbutton"); expect(pg.locator("#scanfrontlabel")).to_be_visible()
    assert not errs, errs
