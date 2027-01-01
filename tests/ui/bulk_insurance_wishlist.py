"""Meerdere games aanpassen, verzekeringsoverzicht en wishlist."""
import os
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
    pg=b.new_context(**p.devices['iPhone 13']).new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and errs.append(m.text)); pg.on("dialog",lambda d:d.accept())
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")
    wide=lambda n: (lambda w:None if w<=0 else (_ for _ in ()).throw(AssertionError((n,w))))(pg.evaluate("document.documentElement.scrollWidth-innerWidth"))
    def settings(page): pg.click("#menu"); pg.click(f".settings-nav [data-page={page}]")
    settings("excel"); pg.set_input_files("#importform [name=file]",XL); pg.check("[name=mode][value=wipe]"); pg.click("#importform button")
    expect(pg.locator("#count")).to_contain_text("200 exemplaren",timeout=60000)
    pg.click("#tab-collection")
    # selecteren en aanpassen
    expect(pg.locator("#bulkbar")).to_be_hidden(); pg.click("#selectbutton"); cards=pg.locator("#games .card")
    cards.nth(0).click(); cards.nth(2).click(); cards.nth(3).click(); cards.nth(3).click()  # nth(1) telt dubbel
    expect(pg.locator("#bulkcount")).to_contain_text("2 exemplaren"); expect(pg.locator("#games .card.selected")).to_have_count(2); wide("bar"); pg.screenshot(path="s1.png")
    pg.click("#bulkedit"); pg.fill("#bulkform [name=location]","Testkast"); pg.select_option("#bulkform [name=completion]","Started"); wide("bulk"); pg.screenshot(path="s2.png"); pg.click("#bulkform button.primary")
    expect(pg.locator("#toast")).to_contain_text("2 exemplaren aangepast"); expect(pg.locator("#bulkbar")).to_be_hidden(); expect(cards.nth(0)).to_contain_text("Testkast")
    pg.click("#selectbutton"); pg.click("#bulkall"); expect(pg.locator("#bulkcount")).to_contain_text("200"); pg.click("#bulknone"); expect(pg.locator("#bulkedit")).to_be_disabled()
    pg.click("#tab-dash"); expect(pg.locator("#bulkbar")).to_be_hidden()
    recap=pg.locator(".panel-card",has_text="Jaaroverzicht"); expect(recap).to_be_visible(); recap.scroll_into_view_if_needed(); wide("dash"); recap.screenshot(path="s3.png")
    pg.click("#tab-collection"); pg.click("#selectbutton"); expect(pg.locator("#bulkbar")).to_be_hidden()
    # verzekeringsoverzicht
    assert not pg.locator("#collection >> text=Verzekering").count()
    settings("insurance"); pg.click("text=Overzicht openen"); expect(pg.locator("h1")).to_contain_text("Verzekeringsoverzicht"); w=pg.evaluate("[document.querySelector('table').getBoundingClientRect().right, screen.width]"); assert w[0]<=w[1], w; wide("overview"); pg.screenshot(path="s4.png")
    pg.emulate_media(media="print"); pg.pdf(path="o.pdf",format="A4") if False else None; expect(pg.locator("#print")).to_be_hidden(); pg.emulate_media(media="screen")
    pg.click("text=Alleen de totalen"); expect(pg.locator("table")).to_have_count(1); pg.click("text=← Terug"); expect(pg.locator("#count")).to_contain_text("exemplaren")
    # wishlist
    pg.click("#tab-lists"); pg.click("#listoverview >> text=★ Wishlist"); pg.click("#add"); pg.fill("#itemform [name=title]","Metroid"); pg.select_option("#itemform [name=priority]","1"); pg.fill("#itemform [name=max_price]","40"); wide("item"); pg.click("#itemsave")
    expect(pg.locator("#listitems")).to_contain_text("Prioriteit hoog · max. €"); pg.screenshot(path="s5.png")
    pg.click("#listitems .card"); pg.click("#wishedit"); expect(pg.locator("#itemform [name=priority]")).to_have_value("1"); expect(pg.locator("#itemform [name=max_price]")).to_have_value("40")
    assert not errs, errs
