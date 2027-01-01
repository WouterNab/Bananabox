"""Het aanbod voor een passkey na het inloggen."""
from playwright.sync_api import sync_playwright
B = "http://localhost:8000"
with sync_playwright() as p:
    b = p.chromium.launch(); errors = []
    def page():
        pg = b.new_page(viewport={"width": 390, "height": 800})
        pg.on("pageerror", lambda e: errors.append(str(e)))
        cdp = pg.context.new_cdp_session(pg)
        cdp.send("WebAuthn.enable")
        cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal",
            "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True,
            "automaticPresenceSimulation": True}})
        return pg
    def login(pg):
        pg.goto(B + "/login")
        pg.fill("[name=username]", "tester"); pg.fill("[name=password]", "testtest123")
        pg.click("form button.primary"); pg.wait_for_url("**:8000/"); pg.wait_for_selector("#menu")
    one = page(); login(one)
    one.wait_for_selector("#passkeyoffer")
    one.screenshot(path="pk-aanbod.png")
    one.click("#passkeyyes"); one.wait_for_selector("#passkeyoffer", state="hidden")
    one.reload(); one.wait_for_timeout(1000); assert not one.is_visible("#passkeyoffer")
    two = page(); login(two)
    two.wait_for_selector("#passkeyoffer"); two.click("#passkeyno")
    login(two); two.wait_for_timeout(1000); assert not two.is_visible("#passkeyoffer")
    print("ui12 ok", errors)
    b.close()
