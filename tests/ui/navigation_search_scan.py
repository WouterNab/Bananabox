"""Terugknop, typfouten, sorteren, filteren en scannen."""
import os
from playwright.sync_api import sync_playwright,expect
U="http://127.0.0.1:8000"
XL=os.environ["TEST_XLSX"]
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
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button"); pg.wait_for_url("**:8000/")
    def wide(n):
        w=pg.evaluate("document.documentElement.scrollWidth-innerWidth"); assert w<=0,(n,w)
        for s in ["#gameview","#scan"]:
            assert pg.evaluate(f"(()=>{{const d=document.querySelector('{s}');return d.open?d.scrollWidth-d.clientWidth:0}})()")<=0,(n,s)
    depth=lambda:pg.evaluate("history.state?.depth||0")
    def back():
        pg.wait_for_timeout(150); pg.evaluate("history.back()"); pg.wait_for_timeout(300)
    pg.click("#menu"); pg.click(".settings-nav [data-page=excel]"); pg.set_input_files("#importform [name=file]",XL); pg.check("[name=mode][value=wipe]"); pg.click("#importform button")
    expect(pg.locator("#count")).to_contain_text("200 exemplaren",timeout=60000)
    start=pg.url
    # terugknop: tab
    pg.click("#tab-collection"); pg.wait_for_timeout(200); assert depth()==0
    pg.click("#tab-dash"); pg.wait_for_timeout(200); assert depth()==1
    pg.click("#tab-hw"); pg.wait_for_timeout(200); assert depth()==1
    back(); expect(pg.locator("#collection")).to_be_visible(); assert depth()==0 and pg.url==start
    # venster, en venster dat overgaat in een ander venster
    pg.fill("#q","black flag"); pg.locator("#games .card").first.click()
    if pg.locator("#group").is_visible(): pg.locator("#copies .duprow").first.click()
    expect(pg.locator("#gameview")).to_be_visible(); pg.wait_for_timeout(200); assert depth()==1
    pg.click("#viewedit"); expect(pg.locator("#editor")).to_be_visible(); pg.wait_for_timeout(200); assert depth()==1
    back(); expect(pg.locator("#editor")).to_be_hidden(); assert depth()==0
    # sluiten met kruisje ruimt de geschiedenis op
    pg.click("#add"); pg.wait_for_timeout(200); pg.click("#editor [data-close] >> nth=0"); pg.wait_for_timeout(300); assert depth()==0
    # lijsten: detail -> overzicht -> collectie
    pg.click("#tab-lists"); pg.locator("#ownlists .listtile").nth(-2).click(); expect(pg.locator("#wishpage")).to_be_visible(); pg.wait_for_timeout(200); assert depth()==1,depth()
    back(); expect(pg.locator("#collection")).to_be_visible(); assert depth()==0
    # typfouten
    pg.fill("#q","zelda breth"); expect(pg.locator("#count")).to_contain_text("Niets precies zo gevonden"); expect(pg.locator("#games")).to_contain_text("Breath of the Wild"); wide("typo"); pg.screenshot(path="n1.png")
    pg.fill("#q","asassins creed"); expect(pg.locator("#games")).to_contain_text("Assassin")
    pg.fill("#q","qqqqzzzz"); expect(pg.locator("#games")).to_contain_text("Geen games gevonden")
    pg.click("#reset")
    # sorteren en filteren
    pg.evaluate("document.querySelector('#morefilters').hidden=false"); pg.select_option("#sort","hours"); expect(pg.locator("#count")).to_contain_text("zonder speeltijd")
    pg.select_option("[data-range=value]","set"); expect(pg.locator("#count")).to_contain_text("0 van"); pg.click("#reset")
    pg.click("#menu"); pg.click(".settings-nav [data-page=info]"); expect(pg.locator("#fetchinfo")).to_be_visible(); pg.click("#fetchinfo"); expect(pg.locator("#infostatus")).to_contain_text("Bezig"); wide("info"); pg.screenshot(path="n2.png"); pg.wait_for_timeout(5000); pg.click("#stopinfo"); expect(pg.locator("#fetchinfo")).to_be_visible(timeout=20000)
    pg.click("#tab-collection"); pg.evaluate("document.querySelector('#morefilters').hidden=false"); pg.select_option("[data-range=hours]","0-40"); pg.wait_for_timeout(300); expect(pg.locator("#games .card").first).to_be_visible(); pg.select_option("[data-range=score]","80-"); expect(pg.locator("#games .card").first).to_be_visible(); wide("filters"); pg.screenshot(path="n3.png"); pg.click("#reset")
    pg.select_option("#sort","title")
    # scannen zonder live camera: foto, dan koppelen
    pg.click("#scanbutton"); expect(pg.locator("#scanvideo")).to_be_hidden()
    pg.set_input_files("#scanfile",{"name":"f.png","mimeType":"image/png","buffer":pg.screenshot()})
    expect(pg.locator("#scannote")).to_contain_text("Bij welke game"); expect(pg.locator("#scanform")).to_be_hidden(); expect(pg.locator("#scanresults input")).to_be_focused()
    pg.fill("#scanresults input","zelda breth"); expect(pg.locator("#scanresults .duprow").first).to_contain_text("Breath"); wide("link"); pg.screenshot(path="n4.png")
    pg.locator("#scanresults .duprow").first.click(); expect(pg.locator("#gameview")).to_be_visible(); expect(pg.locator("#scan")).to_be_hidden(); wide("view")
    pg.click("#gameview [data-close] >> nth=0"); pg.click("#scanbutton"); pg.fill("#scancode","4006381333931"); pg.click("#scanform button"); expect(pg.locator("#scannote")).to_contain_text("heb je al"); pg.screenshot(path="n5.png"); pg.get_by_role("button",name="Aan een andere game").click(); pg.fill("#scanresults input","black fl"); expect(pg.locator("#scanresults .duprow").first).to_contain_text("Black Flag"); pg.screenshot(path="n6.png")
    back(); expect(pg.locator("#scan")).to_be_hidden()
    # nieuwe game met code
    pg.click("#scanbutton"); pg.fill("#scancode","5026555423175"); pg.click("#scanform button"); pg.click("#scanresults button.primary"); expect(pg.locator("#gameform [name=barcode]")).to_have_value("5026555423175")
    pg.click("#editor [data-close] >> nth=0")
    # voorkant
    pg.fill("#q",""); pg.click("#scanbutton"); pg.set_input_files("#scanfront",os.environ["TEST_PHOTO"])
    expect(pg.locator("#scannote")).to_contain_text("een van deze",timeout=40000); expect(pg.locator("#scanresults .duprow").first).to_contain_text("Minecraft"); wide("front"); pg.screenshot(path="n8.png")
    pg.locator("#scanresults .duprow").first.click(); expect(pg.locator("#gameview")).to_be_visible(); pg.click("#gameview [data-close] >> nth=0")
    pg.click("#scanbutton"); pg.fill("#scancode","8717418111111"); pg.click("#scanform button"); expect(pg.locator("#scannote")).to_contain_text("Bij welke game"); expect(pg.locator("#scanfrontlabel")).to_be_visible()
    pg.set_input_files("#scanfront",os.environ["TEST_PHOTO"]); expect(pg.locator("#scannote")).to_contain_text("een van deze",timeout=40000)
    pg.locator("#scanresults .duprow").first.click(); expect(pg.locator("#gameview")).to_be_visible(); pg.click("#gameview [data-close] >> nth=0")
    pg.click("#scanbutton"); pg.fill("#scancode","8717418111111"); pg.click("#scanform button"); expect(pg.locator("#scannote")).to_contain_text("heb je al"); pg.click("#scan [data-close]")
    # live camera (nagebootst)
    cam=ctx.new_page(); cam.on("pageerror",lambda e:errs.append(str(e))); cam.add_init_script(CAM); cam.goto(U+"/")
    expect(cam.locator("#count")).to_contain_text("exemplaren")
    cam.click("#scanbutton"); expect(cam.locator("#scanvideo")).to_be_visible()
    cam.click("#scan [data-close]"); cam.wait_for_timeout(300); assert cam.evaluate("__stream.getTracks()[0].readyState")=="ended"
    cam.click("#scanbutton"); cam.evaluate("window.__code='4006381333931'"); expect(cam.locator("#scannote")).to_contain_text("heb je al"); assert cam.evaluate("__stream.getTracks()[0].readyState")=="ended"
    cam.click("#scan [data-close]"); cam.evaluate("window.__code=null"); cam.click("#scanbutton"); expect(cam.locator("#scanvideo")).to_be_visible(); cam.evaluate("window.__code='8717418000000'")
    expect(cam.locator("#scanresults input")).to_be_visible(); cam.fill("#scanresults input","mario kart"); expect(cam.locator("#scanresults .duprow").first).to_contain_text("Mario Kart"); cam.screenshot(path="n7.png")
    assert cam.evaluate("[...document.scripts].every(s=>s.src.includes('?v='))")
    assert not errs, errs
