"""Niets steekt buiten een smal scherm."""
import os
from playwright.sync_api import sync_playwright,expect
U="http://127.0.0.1:8000"
XL=os.environ["TEST_XLSX"]
with sync_playwright() as p:
    b=p.chromium.launch(); errs=[]; bad=[]
    for width in (390,320):
        ctx=b.new_context(**{**p.devices['iPhone 13'],"viewport":{"width":width,"height":664}}); pg=ctx.new_page()
        pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("dialog",lambda d:d.accept())
        pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/"); pg.wait_for_selector("#games")
        def wide(n):
            pg.wait_for_timeout(300)
            w=pg.evaluate("Math.max(document.documentElement.scrollWidth, innerWidth)")
            if w>width: bad.append((width,n,w,pg.evaluate("[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>"+str(width)+"+1 && !e.closest('.filters,.tabs,#playingrow')).slice(0,5).map(e=>e.tagName+'#'+e.id+'.'+e.className)")))
        if width==390:
            pg.click("#menu"); pg.click(".settings-nav [data-page=excel]"); pg.set_input_files("#importform [name=file]",XL); pg.check("[name=mode][value=wipe]"); pg.click("#importform button"); expect(pg.locator("#count")).to_contain_text("200",timeout=60000)
        for tab in ("collection","hw","lists","dash"): pg.click("#tab-"+tab); wide(tab)
        pg.click("#menu"); wide("settings")
        for page in pg.eval_on_selector_all(".settings-nav button","l=>l.map(b=>b.dataset.page)"):
            pg.click(f".settings-nav [data-page={page}]"); wide(page)
            if pg.locator("#settingsback").is_visible(): pg.click("#settingsback",timeout=8000)
            else: bad.append((width,page,"geen terugknop"))
        ctx.close()
    assert not bad and not errs, (bad, errs)
