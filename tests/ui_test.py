"""Schermtests: klikt in een echte browser door de app. Verwacht een lege database.

Draait buiten de container, tegen http://127.0.0.1:8000, met Playwright en Chromium.
"""
import os

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8000"
CODE, GEAR_CODE, NEW_CODE = "0711719440017", "4006381333931", "0045496453213"


def run(page):
    def close(dialog):
        page.locator(f"{dialog} [data-close]").first.click()
        expect(page.locator(dialog)).to_be_hidden()

    def scan(code, button="#scanbutton"):
        page.click(button)
        page.fill("#scancode", code)
        page.click("#scanform button")

    def fits(where):
        wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert wide <= 0, f"{where}: {wide}px te breed"

    page.goto(BASE + "/login")
    page.fill("[name=username]", os.environ["ADMIN_USER"])
    page.fill("[name=password]", os.environ["ADMIN_PASSWORD"])
    page.click(".panel button.primary")

    # game toevoegen, met de velden die in groepen zitten
    for title, code in (("Testgame", CODE), ("Tweede game", "")):
        page.click("#add")
        page.fill("#gameform [name=title]", title)
        page.select_option("#gameform [name=platform]", index=1)
        if code:
            page.click("#g-worth summary")
            page.fill("#gameform [name=value]", "24.50")
            page.click("#barcodebox summary")
            page.fill("#gameform [name=barcode]", code)
        page.click("#save")
        expect(page.locator("#editor")).to_be_hidden()
    expect(page.locator("#games .card")).to_have_count(2)
    fits("collectie")

    # overzicht: prijs en streepjescode onder de cover
    page.click("#games .card >> text=Testgame")
    expect(page.locator("#viewprice")).to_contain_text("24,50")
    expect(page.locator("#viewcode svg")).to_be_visible()
    page.click("#viewedit")
    expect(page.locator("#gameform [name=title]")).to_have_value("Testgame")
    close("#editor")

    # filters
    page.click("#filterbutton")
    page.select_option("[data-range=barcode]", "none")
    expect(page.locator("#games .card")).to_have_count(1)
    expect(page.locator("#games .card")).to_contain_text("Tweede game")
    expect(page.locator("#filterbutton")).to_contain_text("(1)")
    page.select_option("[data-range=barcode]", "")
    page.select_option("[data-range=value]", "none")
    expect(page.locator("#games .card")).to_contain_text("Tweede game")
    page.click("#reset")
    expect(page.locator("#games .card")).to_have_count(2)

    # instellingen: prijs en streepjescode uit
    page.click("#menu")
    page.click(".settings-nav [data-page=covers]")
    with page.expect_response("**/api/preferences"):
        page.uncheck("#showbarcodes")
    with page.expect_response("**/api/preferences"):
        page.uncheck("#showprices")
    page.reload()
    page.click("#tab-collection")
    page.click("#games .card >> text=Testgame")
    expect(page.locator("#viewcode")).to_be_hidden()
    expect(page.locator("#viewprice")).to_be_hidden()
    close("#gameview")
    page.click("#menu")
    page.click(".settings-nav [data-page=covers]")
    with page.expect_response("**/api/preferences"):
        page.check("#showbarcodes")
    with page.expect_response("**/api/preferences"):
        page.check("#showprices")
    page.reload()

    # over de app: versie en link naar GitHub
    page.click("#menu")
    page.click(".settings-nav [data-page=about]")
    expect(page.locator("#aboutlinks a").first).to_have_attribute("href", "https://github.com/WouterNab/Bananabox")
    expect(page.locator("#aboutfacts")).to_contain_text("Geïnstalleerde versie")
    fits("over")

    # hardware toevoegen en een onbekende code eraan koppelen
    page.click("#tab-hw")
    page.click("#hwadd")
    page.fill("#hwform [name=name]", "Testconsole")
    page.click("#hwsave")
    expect(page.locator("#hwfile")).to_be_visible()  # na toevoegen blijft het venster open, voor de foto
    close("#hweditor")
    fits("hardware")
    scan(GEAR_CODE, "#hwscanbutton")
    page.click("#scanresults >> text=Het is hardware")
    page.click("#scanresults .duprow >> text=Testconsole")
    expect(page.locator("#hwvcode")).to_contain_text(GEAR_CODE)
    close("#hwview")

    # daarna herkent de scanknop hem, ook vanaf de collectie
    page.click("#tab-collection")
    scan(GEAR_CODE)
    page.click("#scanresults .duprow >> text=Testconsole")
    expect(page.locator("#hwview")).to_be_visible()
    page.click("#hwvedit")
    expect(page.locator("#hwform [name=barcode]")).to_have_value(GEAR_CODE)
    close("#hweditor")

    # nieuwe hardware vanuit een onbekende code, en de filters
    scan(NEW_CODE, "#hwscanbutton")
    page.click("#scanresults >> text=Het is hardware")
    page.click("#scanresults >> text=Nieuwe hardware met deze code")
    expect(page.locator("#hwform [name=barcode]")).to_have_value(NEW_CODE)
    page.fill("#hwform [name=name]", "Testcontroller")
    page.click("#hwsave")
    expect(page.locator("#hwfile")).to_be_visible()
    expect(page.locator("#hwitems .card")).to_have_count(2)
    close("#hweditor")
    page.click("#hwfilterbutton")
    page.select_option("#hwbarcode", "none")
    expect(page.locator("#hwitems .card")).to_have_count(0)
    page.select_option("#hwbarcode", "set")
    page.select_option("#hwvalue", "none")
    expect(page.locator("#hwitems .card")).to_have_count(2)

    # dashboard en lijsten openen zonder fouten
    page.click("#tab-dash")
    expect(page.locator("#dash .tile").first).to_be_visible()
    fits("dashboard")
    page.click("#tab-lists")
    expect(page.locator("#ownlists .listtile").first).to_be_visible()
    fits("lijsten")

    # wishlist: toevoegen, tegel, overzicht, eigen foto en gekocht
    page.click("#listoverview >> text=★ Wishlist")
    page.click("#add")
    page.fill("#itemform [name=title]", "Gewenste game")
    page.select_option("#itemform [name=platform]", index=1)
    page.fill("#itemform [name=max_price]", "40")
    page.click("#wish-barcode summary")
    # zonder doosje: op naam zoeken (het antwoord is hier nagemaakt) en de code kiezen
    page.route("**/api/barcode/search?*", lambda route: route.fulfill(
        json={"results": [{"code": CODE, "name": "Gewenste game"}]}))
    page.click("#wishfindcode")
    page.click("#wishhits .duprow")
    expect(page.locator("#itemform [name=barcode]")).to_have_value(CODE)
    page.unroute("**/api/barcode/search?*")
    page.click("#itemsave")
    expect(page.locator("#listitems .card")).to_have_count(1)
    fits("wishlist")
    page.click("#listitems .card")
    expect(page.locator("#wishprice")).to_contain_text("40")
    expect(page.locator("#wishcode svg")).to_be_visible()
    fits("wens")
    page.click("#wishedit")
    page.click("#wish-photo summary")
    shot = page.screenshot(clip={"x": 0, "y": 0, "width": 300, "height": 400})
    page.set_input_files("#wishfile", files=[{"name": "h.png", "mimeType": "image/png", "buffer": shot}])
    page.click("text=Als cover gebruiken")
    expect(page.locator("#wishimg")).to_be_visible()
    close("#itemeditor")
    expect(page.locator("#listitems .card img")).to_be_visible()
    page.click("#listitems .card")
    page.click("#itembought")
    expect(page.locator("#listitems .card")).to_have_count(0)
    # de keuzelijst op de hoofdpagina: keuze blijft na herladen
    page.click("#tab-collection")
    expect(page.locator("#wishpage")).to_be_visible()
    page.reload()
    expect(page.locator("#wishcount")).to_contain_text("0")
    expect(page.locator("#games")).to_be_hidden()
    page.select_option("#homepick", index=0)
    expect(page.locator("#games .card >> text=Gewenste game")).to_be_visible()
    page.select_option("#homepick", label="★ Wishlist")
    expect(page.locator("#wishpage")).to_be_visible()
    fits("wishlist op de hoofdpagina")

    # hardware-wishlist: los van de games, en gekocht gaat naar de hardware
    page.click("#tab-hw")
    page.select_option("#hwhomepick", label="★ Wishlist")
    page.click("#hwadd")
    page.fill("#itemform [name=title]", "Gewenste controller")
    page.select_option("#itemform [name=kind]", "Controller")
    page.click("#itemsave")
    expect(page.locator("#hwitems .card")).to_have_count(1)
    fits("hardware-wishlist")
    page.click("#tab-collection")
    expect(page.locator("#listitems .card")).to_have_count(0)
    page.click("#tab-hw")
    page.click("#hwitems .card >> text=Gewenste controller")
    page.click("#itembought")
    expect(page.locator("#hwitems .card")).to_have_count(0)
    page.select_option("#hwhomepick", index=0)
    expect(page.locator("#hwitems .card", has_text="Gewenste controller")).to_be_visible()


with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(locale="nl-NL", service_workers="block",
                                  viewport={"width": 360, "height": 780})  # smalle telefoon
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    run(page)
    assert not errors, errors
    browser.close()
print("schermtests: geslaagd")
