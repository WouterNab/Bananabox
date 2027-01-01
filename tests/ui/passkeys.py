"""Passkey toevoegen, inloggen en verwijderen."""
import os
from playwright.sync_api import sync_playwright
B = "http://localhost:8000"
with sync_playwright() as p:
    b = p.chromium.launch(); errors = []
    pg = b.new_page(viewport={"width": 390, "height": 800})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("WebAuthn.enable")
    cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal",
        "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True,
        "automaticPresenceSimulation": True}})
    pg.goto(B + "/login")
    pg.fill("[name=username]", "tester"); pg.fill("[name=password]", "testtest123"); pg.click("button.primary")
    pg.wait_for_url("**:8000/"); pg.wait_for_selector("#menu"); pg.click("#menu")
    pg.click('button[data-page=account]')
    pg.fill("#passkeyform [name=password]", "testtest123")
    pg.click("#passkeyform button")
    pg.wait_for_selector("#passkeys li", timeout=5000)
    pg.locator("#passkeyform").scroll_into_view_if_needed()
    pg.screenshot(path="pk-instellingen.png")
    pg.locator('form[action="/logout"] button').click()
    pg.wait_for_selector("#passkeylogin:visible")
    pg.screenshot(path="pk-login.png")
    pg.click("#passkeylogin")
    pg.wait_for_selector("#menu")
    pg.wait_for_load_state("networkidle")  # eerst alle scripts laden
    pg.on("dialog", lambda d: d.accept())
    pg.click("#menu"); pg.click('button[data-page=account]')
    pg.click("#passkeys li button")
    pg.wait_for_selector("#passkeys li", state="detached")
    print("ui11 ok", errors)
    b.close()
