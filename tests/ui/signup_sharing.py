"""Zelf aanmelden met Google, goedkeuren, delen en statistieken."""
from playwright.sync_api import sync_playwright,expect
U="http://127.0.0.1:8000"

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
    def page():
        pg=b.new_context(**p.devices['iPhone 13']).new_page()
        pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and errs.append(m.text)); pg.on("dialog",lambda d:d.accept())
        return pg
    def wide(pg, n):
        assert pg.evaluate("document.documentElement.scrollWidth-innerWidth") <= 0, ("te breed", n)
    boss=page(); boss.goto(U+"/login"); boss.fill("[name=username]","tester"); boss.fill("[name=password]","testtest123"); boss.click(".panel button.primary"); boss.wait_for_url("**:8000/")
    boss.click("#menu"); boss.click(".settings-nav [data-page=users]"); boss.select_option("#signupmode","approve"); expect(boss.locator("#toast")).to_contain_text("Opgeslagen")
    pg=page(); pg.goto(U+"/login"); pg.click("text=Inloggen met Google"); expect(pg.locator("h1")).to_contain_text("Account maken"); expect(pg.locator("[name=username]")).to_have_value("sanne"); wide(pg,"signup"); pg.screenshot(path="t1.png")
    pg.fill("[name=username]","Sanne"); pg.click("button.primary"); expect(pg.locator("body")).to_contain_text("aanvraag is verstuurd"); wide(pg,"wait")
    boss.reload(); expect(boss.locator("#menu.waiting")).to_be_visible(); boss.click("#menu"); boss.click(".settings-nav [data-page=users]"); expect(boss.locator("#users")).to_contain_text("wacht op goedkeuring"); wide(boss,"users"); boss.screenshot(path="t2.png")
    boss.click("#users button:has-text('Goedkeuren')"); expect(boss.locator("#toast")).to_contain_text("kan nu inloggen"); expect(boss.locator("#menu.waiting")).to_have_count(0)
    boss.click(".settings-nav [data-page=lists]"); form=boss.locator(".shareadd").first; form.locator("input").fill("sanne"); form.locator("select").select_option("edit"); form.locator("button").click()
    expect(boss.locator("#toast")).to_contain_text("Gedeeld met Sanne"); expect(boss.locator("#managelists")).to_contain_text("Sanne"); wide(boss,"lists"); boss.screenshot(path="t3.png")
    pg.click("text=Inloggen met Google"); expect(pg.locator("#count")).to_be_visible(); pg.click("#tab-lists"); expect(pg.locator("#listoverview")).to_contain_text("tester"); wide(pg,"shared"); pg.screenshot(path="t4.png")
    pg.click("#menu"); expect(pg.locator("text=Wachtwoord wijzigen")).to_have_count(0); expect(pg.locator(".settings-nav [data-page=stats]")).to_have_count(0)
    boss.click(".settings-nav [data-page=stats]"); expect(boss.locator("#stats .tile")).to_have_count(10); expect(boss.locator("#stats .tile").first).to_contain_text("2"); wide(boss,"stats"); boss.screenshot(path="t5.png")
    assert not errs, errs
