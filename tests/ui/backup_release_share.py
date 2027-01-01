"""Releasedatum en deellink op de wishlist, en een back-up downloaden en terugzetten."""
import base64
import os
from playwright.sync_api import sync_playwright, expect

U = "http://127.0.0.1:8000"
XL = os.environ["TEST_XLSX"]
with sync_playwright() as p:
    b = p.chromium.launch()
    errs = []
    ctx = b.new_context(**p.devices["iPhone 13"], accept_downloads=True)
    ctx.grant_permissions(["clipboard-read", "clipboard-write"])
    pg = ctx.new_page()
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkaPj/HwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    pg.route("https://images.igdb.com/**", lambda r: r.fulfill(body=png, content_type="image/png"))
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    pg.on("dialog", lambda d: d.accept())
    pg.goto(U + "/login")
    pg.fill("[name=username]", "tester")
    pg.fill("[name=password]", "testtest123")
    pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")

    def settings(page):
        pg.click("#menu")
        if pg.locator("#settingsback").is_visible():
            pg.click("#settingsback")
        pg.click(f".settings-nav [data-page={page}]")

    def narrow(name):
        assert pg.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, name

    settings("excel")
    pg.set_input_files("#importform [name=file]", XL)
    pg.check("[name=mode][value=wipe]")
    pg.click("#importform button")
    expect(pg.locator("#count")).to_contain_text("200", timeout=60000)

    # screenshots staan standaard uit: aanzetten
    pg.evaluate("api('/api/preferences/info', 'PUT', {parts: ['released', 'screenshots']})")
    pg.reload()
    pg.wait_for_load_state("load")

    # releasedatum: verschijnt vanzelf op de tegel en in het overzicht
    pg.click("#tab-lists")
    pg.click("#listoverview >> text=★ Wishlist")
    pg.click("#add")
    pg.fill("#itemform [name=title]", "Toekomstspel")
    pg.click("#itemsave")
    expect(pg.locator("#listitems .soon")).to_contain_text("over 90 dagen", timeout=15000)
    pg.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "r1.png"))
    pg.click("#listitems .card")
    expect(pg.locator("#wishsoon")).to_contain_text("Verschijnt")
    narrow("wens")
    pg.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "r2.png"))
    # screenshot groot bekijken, bladeren en met 'terug' weer dicht
    pg.click("#wishview .shots button >> nth=0")
    expect(pg.locator("#shotcount")).to_have_text("1 / 2")
    pg.click("#shotnext")
    expect(pg.locator("#shotcount")).to_have_text("2 / 2")
    assert "t_1080p/sc2abc" in pg.get_attribute("#shotimg", "src")
    narrow("screenshot")
    pg.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "sc.png"))
    pg.wait_for_timeout(150)
    pg.evaluate("history.back()")
    expect(pg.locator("#shotview")).to_be_hidden()
    expect(pg.locator("#wishview")).to_be_visible()
    pg.click("#wishview [data-close]") if pg.locator("#wishview [data-close]").count() else pg.keyboard.press("Escape")

    # deellink, via de knop Delen op het tabblad Lijsten
    pg.click("#tab-lists")
    narrow("lijsten")
    pg.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "s1.png"))
    pg.click("#ownlists .tileshare >> nth=-2")
    expect(pg.locator("#sharetitle")).to_contain_text("Wishlist delen")
    pg.click("text=Link aanmaken")
    link = pg.locator(".sharelink input").input_value()
    assert "/delen/" in link, link
    pg.click("text=Kopiëren")
    expect(pg.locator("#toast")).to_contain_text("Link gekopieerd")
    narrow("delen")
    pg.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "r3.png"))
    guest = b.new_context(**p.devices["iPhone 13"]).new_page()
    guest.on("console", lambda m: m.type == "error" and errs.append(m.text))
    guest.goto(link)
    expect(guest.locator(".card")).to_contain_text("Toekomstspel")
    expect(guest.locator(".card .soon")).to_contain_text("Verschijnt")
    assert guest.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    guest.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "r4.png"))
    pg.click("text=Link uitzetten")
    expect(pg.locator("text=Link aanmaken")).to_be_visible()
    assert guest.goto(link).status == 404
    pg.click("#sharedialog [data-close]")

    # een gameslijst delen en op de gedeelde pagina zoeken
    pg.click("#tab-lists")
    pg.click("#ownlists .tileshare >> nth=0")
    pg.click("#sharebody >> text=Link aanmaken")
    games_link = pg.locator("#sharebody .sharelink input").input_value()
    guest.goto(games_link)
    total = guest.locator(".card").count()
    assert total > 100, total
    guest.fill("#sharedq", guest.locator(".card .title").first.inner_text())
    assert 0 < guest.locator(".card:visible").count() < total
    assert guest.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    guest.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "g1.png"))
    # tegels of lijstvorm, en de keuze blijft bewaard
    guest.fill("#sharedq", "")
    guest.click("#sharedview")
    expect(guest.locator(".sharedpage .list")).to_have_count(1)
    expect(guest.locator(".rowplatform").first).to_be_visible()
    guest.reload()
    expect(guest.locator(".sharedpage .list")).to_have_count(1)
    assert guest.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    guest.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "g2.png"))
    guest.click("#sharedview")
    expect(guest.locator(".sharedpage .grid")).to_have_count(1)
    pg.click("#sharedialog [data-close]")

    # back-up downloaden, iets wissen en terugzetten
    settings("backup")
    narrow("backup")
    pg.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "r5.png"))
    with pg.expect_download() as download:
        pg.click("text=Download back-up >> nth=-1")
    path = os.path.abspath("backup.zip")
    download.value.save_as(path)
    pg.evaluate("""async () => {
        const games = await api('/api/games');
        for (const game of games.slice(0, 5)) await api('/api/games/' + game.id, 'DELETE');
    }""")
    pg.set_input_files("#restoreform [name=file]", path)
    pg.click("#restoreform button")
    expect(pg.locator("#restorestatus")).to_contain_text("games: 200", timeout=60000)
    pg.screenshot(path=os.path.join(os.environ.get("SHOTS", "."), "r6.png"))
    pg.click("#tab-collection")
    assert pg.evaluate("async () => (await api('/api/games')).length") == 200
    assert not [e for e in errs if "404" not in e], errs
