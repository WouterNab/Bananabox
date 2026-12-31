"""Beoordelen, spelen, eigen foto als cover, reeks scannen en dashboard."""
import os
from playwright.sync_api import sync_playwright,expect
U="http://127.0.0.1:8000"
XL=os.environ["TEST_XLSX"]
PHOTO=os.environ["TEST_PHOTO"]
CAM="""window.BarcodeDetector=class{async detect(){return window.__code?[{rawValue:window.__code}]:[]}};
navigator.mediaDevices.getUserMedia=async()=>{const c=document.createElement('canvas');c.width=320;c.height=240;c.getContext('2d').fillRect(0,0,9,9);window.__stream=c.captureStream(5);return window.__stream};"""

def _click(self, selector, **kw):
    # Nieuw scherm: instellingen eerst terug naar de lijst, extra knoppen onder 'Meer'.
    if ".settings-nav" in selector and self.locator("#settingsback").is_visible(): _orig(self, "#settingsback")
    if selector in ("#playbutton","#seriesbutton","#loanbutton","#selectbutton") and not self.locator(selector).is_visible(): _orig(self, "#morebutton")
    return _orig(self, selector, **kw)
from playwright.sync_api import Page as _Page
_orig = _Page.click
_Page.click = _click
with sync_playwright() as p:
    b=p.chromium.launch(); errs=[]
    ctx=b.new_context(**p.devices['iPhone 13'])
    pg=ctx.new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and "ERR_" not in m.text and errs.append(m.text)); pg.on("dialog",lambda d:d.accept())
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button")
    def wide(n):
        w=pg.evaluate("document.documentElement.scrollWidth-innerWidth"); assert w<=0,(n,w)
        for s in ["#gameview","#scan"]:
            assert pg.evaluate(f"(()=>{{const d=document.querySelector('{s}');return d.open?d.scrollWidth-d.clientWidth:0}})()")<=0,(n,s)
    depth=lambda:pg.evaluate("history.state?.depth||0")
    def back():
        pg.wait_for_timeout(150); pg.evaluate("history.back()"); pg.wait_for_timeout(300)
    pg.wait_for_url(U+"/"); pg.wait_for_load_state("load")  # pas klikken als de scripts draaien
    pg.click("#menu"); pg.click(".settings-nav [data-page=excel]"); pg.set_input_files("#importform [name=file]",XL); pg.check("[name=mode][value=wipe]"); pg.click("#importform button")
    expect(pg.locator("#count")).to_contain_text("200 exemplaren",timeout=60000)
    expect(pg.locator("#nowplaying")).to_be_hidden()
    def open_game(q):
        pg.fill("#q",q); pg.locator("#games .card").first.click()
        if pg.locator("#group").is_visible(): pg.locator("#copies .duprow").first.click()
        expect(pg.locator("#gameview")).to_be_visible()
    close=lambda: pg.click("#gameview [data-close] >> nth=0")
    open_game("2dark")
    pg.locator("#viewstars button").nth(3).click(); expect(pg.locator("#viewstars button.on")).to_have_count(4)
    pg.click("#viewplaying"); expect(pg.locator("#viewplaying")).to_contain_text("✓"); expect(pg.locator("#viewfacts")).to_contain_text("Begonnen"); wide("own"); pg.screenshot(path="m1.png")
    close(); pg.click("#reset"); pg.click("#playbutton"); expect(pg.locator("#playresult strong")).to_be_visible(); pg.click("#playagain"); expect(pg.locator("#playresult strong")).to_be_visible(); pg.click("#play [data-close]"); open_game("2dark")
    pg.click("#viewedit"); expect(pg.locator("#gameform [name=rating]")).to_have_value("4"); expect(pg.locator("#gameform [name=playing]")).to_be_checked(); pg.click("#save"); expect(pg.locator("#toast")).to_contain_text("Opgeslagen")
    pg.click("#reset"); expect(pg.locator("#playingrow .playing")).to_have_count(1); wide("now"); pg.screenshot(path="m2.png")
    pg.evaluate("document.querySelector('#morefilters').hidden=false"); pg.select_option("#sort","rating"); expect(pg.locator("#games .card").first).to_contain_text("2Dark"); expect(pg.locator("#games .card").first).to_contain_text("★★★★"); pg.select_option("#sort","title")
    # voorkant -> eigen foto als cover
    pg.click("#scanbutton"); pg.wait_for_timeout(500); pg.set_input_files("#scanfront",PHOTO); expect(pg.locator("#scannote")).to_contain_text("een van deze",timeout=40000)
    pg.locator("#scanresults .duprow").first.click(); expect(pg.locator("#viewshot")).to_be_visible(); pg.click("#viewshot"); expect(pg.locator("#crop")).to_be_visible()
    box=pg.locator("#cropbox").bounding_box()
    h=pg.locator("#cropbox [data-corner=nw]").bounding_box()
    pg.mouse.move(h["x"]+16,h["y"]+16); pg.mouse.down(); pg.mouse.move(h["x"]+46,h["y"]+56,steps=4); pg.mouse.up()
    after=pg.locator("#cropbox").bounding_box(); assert after["width"]<box["width"]-20 and after["height"]<box["height"]-30,(box,after)
    wide("crop"); pg.screenshot(path="m3.png")
    pg.click("#cropok"); expect(pg.locator("#toast")).to_contain_text("Cover opgeslagen"); expect(pg.locator("#viewart img")).to_be_visible(); expect(pg.locator("#viewshot")).to_be_hidden(); close()
    # annuleren laat alles zoals het was
    open_game("2dark"); pg.click("#viewedit"); pg.click("#coverbox summary"); pg.set_input_files("#coverfile",PHOTO); expect(pg.locator("#crop")).to_be_visible(); pg.click("#crop button:has-text('Annuleren')"); expect(pg.locator("#crop")).to_be_hidden(); expect(pg.locator("#viewart img")).to_have_count(0); pg.click("#editor [data-close] >> nth=0"); pg.click("#reset")
    # reeks scannen met het nummer
    pg.click("#scanbutton"); pg.check("#scanseries")
    def code(c): pg.fill("#scancode",c); pg.click("#scanform button")
    code("5030935111118"); expect(pg.locator("#scannote")).to_contain_text("Bij welke game"); pg.fill("#scanresults input","zelda breath"); pg.locator("#scanresults .duprow").first.click()
    expect(pg.locator("#scanlogtitle")).to_have_text("1 gescand · 1 gekoppeld"); expect(pg.locator("#scan")).to_be_visible(); expect(pg.locator("#gameview")).to_be_hidden()
    code("5030935111118"); expect(pg.locator("#scanlogtitle")).to_contain_text("2 gescand"); expect(pg.locator("#scanlog li").first).to_contain_text("Heb je al")
    code("8717418999999"); expect(pg.locator("#scannote")).to_contain_text("Bij welke game"); pg.get_by_role("button",name="Nog een scannen").click(); expect(pg.locator("#scanlog li").first).to_contain_text("Overgeslagen"); wide("series"); pg.screenshot(path="m4.png")
    pg.click("#scan [data-close] >> nth=0"); pg.uncheck("#scanseries") if False else None
    # dashboard
    pg.click("#menu"); pg.click(".settings-nav [data-page=info]"); pg.click("#fetchinfo"); expect(pg.locator("#stopinfo")).to_be_visible(); pg.wait_for_timeout(6000); pg.click("#stopinfo"); expect(pg.locator("#fetchinfo")).to_be_visible(timeout=20000)
    pg.click("#tab-dash"); d=pg.locator("#dash")
    for t in ("Nog te spelen","Compleetheid","Genres","Jaar van uitgave","Adventure","2010–2014","Boekje ontbreekt"): expect(d).to_contain_text(t)
    wide("dash"); pg.screenshot(path="m5.png",full_page=True)
    pg.locator("#dash .barrow:has-text('Boekje ontbreekt')").click(); expect(pg.locator("#count")).to_contain_text("15 exemplaren")
    # reeks met live camera (nagebootst): blijft doorlopen, zelfde doosje telt niet dubbel
    cam=ctx.new_page(); cam.on("pageerror",lambda e:errs.append(str(e))); cam.add_init_script(CAM); cam.goto(U+"/")
    expect(cam.locator("#count")).to_contain_text("exemplaren"); cam.click("#scanbutton"); cam.check("#scanseries"); cam.evaluate("window.__code='5030935111118'")
    expect(cam.locator("#scanlogtitle")).to_have_text("1 gescand"); cam.wait_for_timeout(1500); expect(cam.locator("#scanlogtitle")).to_have_text("1 gescand"); expect(cam.locator("#scanvideo")).to_be_visible()
    cam.evaluate("window.__code='8717418999999'"); expect(cam.locator("#scannote")).to_contain_text("Bij welke game"); expect(cam.locator("#scanvideo")).to_be_hidden(); cam.screenshot(path="m6.png")
    assert not errs, errs
