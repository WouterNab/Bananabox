"""Hardware in Excel, scan naar wishlist, uitloggen en offline bekijken."""
import os
import re
from playwright.sync_api import sync_playwright,expect
U="http://127.0.0.1:8000"
XL=os.environ["TEST_XLSX"]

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
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and "ERR_" not in m.text and "401" not in m.text and errs.append(m.text)); pg.on("dialog",lambda d:d.accept())
    pg.goto(U+"/login"); expect(pg.locator("text=Inloggen met Google")).to_be_visible(); pg.screenshot(path="r1.png")
    pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")
    def wide(n):
        w=pg.evaluate("document.documentElement.scrollWidth-innerWidth"); assert w<=0,(n,w)
        for s in ["#scan"]:
            assert pg.evaluate(f"(()=>{{const d=document.querySelector('{s}');return d.open?d.scrollWidth-d.clientWidth:0}})()")<=0,(n,s)
    def settings(page):
        try: pg.click("#menu",timeout=8000)
        except Exception:
            pg.screenshot(path="dbg.png"); print(pg.evaluate("(()=>{const m=document.querySelector('#menu'),r=m.getBoundingClientRect();return [r.x,r.y,r.width,r.height,innerWidth,innerHeight,scrollY,document.documentElement.scrollWidth,[...document.querySelectorAll('dialog[open]')].map(d=>d.id)]})()"), errs); raise
        pg.click(f".settings-nav [data-page={page}]")
    settings("excel"); pg.set_input_files("#importform [name=file]",XL); pg.check("[name=mode][value=wipe]"); pg.click("#importform button")
    expect(pg.locator("#count")).to_contain_text("200 exemplaren",timeout=60000)
    # hardware toevoegen, downloaden en weer inlezen
    pg.click("#tab-hw"); pg.click("#hwadd"); pg.fill("#hwform [name=name]","PlayStation 2"); pg.click("#hwsave"); expect(pg.locator("#hwfile")).to_be_visible(); expect(pg.locator("#hwitems .card")).to_have_count(1); pg.click("#hweditor [data-close] >> nth=0")
    settings("excel"); wide("excel")
    with pg.expect_download() as d: pg.click("#exportlink")
    d.value.save_as("export.xlsx")
    pg.uncheck("#exporthardware"); assert "hardware" not in pg.get_attribute("#exportlink","href")
    pg.set_input_files("#hwimportform [name=file]","export.xlsx"); pg.click("#hwimportform button"); expect(pg.locator("#toast")).to_contain_text("0 toegevoegd, 1 bijgewerkt"); pg.screenshot(path="r2.png",full_page=True)
    # google-adres bij gebruiker
    # pas invullen als de gebruikerslijst er staat, anders wordt het veld nog ververst
    with pg.expect_response(U+"/api/users"): settings("users")
    pg.fill("#users input[type=email]","ik@gmail.com"); pg.click("#users button:has-text('Bewaar')"); expect(pg.locator("#toast")).to_contain_text("Adres opgeslagen"); expect(pg.locator("#users input[type=email]")).to_have_value("ik@gmail.com"); wide("users"); pg.screenshot(path="r3.png")
    # scannen -> wishlist -> nogmaals scannen
    pg.click("#tab-collection"); pg.click("#scanbutton"); pg.fill("#scancode","5030935999999"); pg.click("#scanform button"); expect(pg.locator("#scannote")).to_contain_text("Bij welke game")
    pg.fill("#scanresults input[type=search]","Heel Nieuw Spel"); pg.get_by_role("button",name="Op wishlist").click(); expect(pg.locator("#wishform input").first).to_have_value("Heel Nieuw Spel"); pg.fill("#wishform input >> nth=1","PS5"); wide("wish"); pg.screenshot(path="r4.png"); pg.click("#wishform button"); expect(pg.locator("#toast")).to_contain_text("wishlist"); expect(pg.locator("#scan")).to_be_hidden()
    pg.click("#scanbutton"); pg.fill("#scancode","5030935999999"); pg.click("#scanform button"); expect(pg.locator("#scannote")).to_contain_text("Staat op je wishlist: Heel Nieuw Spel · PS5"); pg.click("#scan [data-close] >> nth=0")
    # uitloggen wist de bewaarde gegevens
    pg.reload(); pg.wait_for_function("navigator.serviceWorker.controller"); pg.wait_for_function("caches.match(location.origin+'/api/games?list=all').then(Boolean)",timeout=30000)
    pg.evaluate("document.querySelector('form[action=\\'/logout\\']').requestSubmit()"); expect(pg.locator("[name=username]")).to_be_visible(timeout=30000); pg.wait_for_timeout(1000)
    assert not pg.evaluate("caches.match(location.origin+'/api/games?list=all').then(Boolean)")
    pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/"); pg.wait_for_timeout(3000); 
    expect(pg.locator("#count")).to_contain_text("exemplaren",timeout=30000)
    # offline: eerst alles klaarzetten, dan de server echt uitzetten
    pg.reload(); expect(pg.locator("#count")).to_contain_text("200 exemplaren",timeout=30000)
    pg.wait_for_function("navigator.serviceWorker.controller")
    pg.wait_for_function("caches.match(location.origin+'/api/games?list=all').then(Boolean)",timeout=30000); pg.wait_for_timeout(4000)
    expect(pg.locator("#offline")).to_be_hidden()
    os.system("kill $SERVER_PID"); pg.wait_for_timeout(1000)
    pg.reload(); expect(pg.locator("#count")).to_contain_text("200 exemplaren",timeout=30000); expect(pg.locator("#offline")).to_be_visible(); wide("offline")
    pg.fill("#q","zelda breath"); expect(pg.locator("#games")).to_contain_text("Breath of the Wild")
    pg.fill("#q",""); pg.click("#scanbutton"); pg.fill("#scancode","5030935999999"); pg.click("#scanform button"); expect(pg.locator("#scannote")).to_contain_text("Staat op je wishlist"); pg.click("#scan [data-close] >> nth=0")
    pg.click("#tab-hw"); expect(pg.locator("#hwitems .card")).to_have_count(1)
    pg.click("#tab-collection"); pg.screenshot(path="r5.png")
    pg.click("#add"); pg.fill("#gameform [name=title]","X"); pg.select_option("#gameform [name=platform]",index=1); pg.click("#save"); # de toevoeging gaat in de wachtrij, of meldt dat er geen verbinding is
    expect(pg.locator("#toast")).to_contain_text(re.compile("Geen verbinding|Bewaard op dit toestel"))
    assert not errs, errs
