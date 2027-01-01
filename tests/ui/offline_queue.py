"""Offline wijzigen en daarna versturen, met een conflict."""
import os
from playwright.sync_api import sync_playwright,expect
U="http://127.0.0.1:8000"
XL=os.environ["TEST_XLSX"]
with sync_playwright() as p:
    b=p.chromium.launch(); errs=[]
    ctx=b.new_context(**p.devices['iPhone 13']); pg=ctx.new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m:m.type=="error" and "ERR_" not in m.text and "409" not in m.text and errs.append(m.text)); pg.on("dialog",lambda d:d.accept())
    pg.goto(U+"/login"); pg.fill("[name=username]","tester"); pg.fill("[name=password]","testtest123"); pg.click(".panel button.primary"); pg.wait_for_url("**:8000/")
    def wide(n):
        w=pg.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth"); assert w<=0,(n,w)
    # welkom, menu onderin, instellingen als lijst
    expect(pg.locator(".welcome")).to_be_visible(); wide("welcome"); pg.screenshot(path="v1.png")
    nav=pg.locator("header nav").bounding_box(); h=pg.viewport_size["height"]; assert abs(nav["y"]+nav["height"]-h)<3,(nav,h)
    pg.click(".welcome >> text=Excel importeren"); expect(pg.locator("#importform")).to_be_visible(); expect(pg.locator(".settings-nav")).to_be_hidden()
    pg.click("#settingsback"); expect(pg.locator(".settings-nav")).to_be_visible(); wide("settings"); pg.screenshot(path="v2.png")
    pg.click(".settings-nav [data-page=excel]"); pg.go_back(); expect(pg.locator(".settings-nav")).to_be_visible(); expect(pg.locator("#settings")).to_be_visible()
    pg.click(".settings-nav [data-page=excel]"); pg.set_input_files("#importform [name=file]",XL); pg.check("[name=mode][value=wipe]"); pg.click("#importform button")
    expect(pg.locator("#count")).to_contain_text("200 exemplaren",timeout=60000)
    pg.click("#tab-collection"); expect(pg.locator("#moretools")).to_be_hidden(); pg.click("#morebutton"); expect(pg.locator("#selectbutton")).to_be_visible(); wide("more"); pg.screenshot(path="v3.png")
    pg.click("#selectbutton"); expect(pg.locator("#moretools")).to_be_hidden(); expect(pg.locator("#bulkbar")).to_be_visible(); pg.click("#bulkdone"); expect(pg.locator("#bulkbar")).to_be_hidden()
    pg.click("#view"); expect(pg.locator("#games.list")).to_be_visible(); wide("list"); pg.screenshot(path="v4.png"); pg.click("#view")
    # offline: alles klaarzetten en dan de server stoppen
    pg.reload(); pg.wait_for_function("navigator.serviceWorker.controller")
    pg.wait_for_function("caches.match(location.origin+'/api/games?list=all').then(Boolean)",timeout=30000); pg.wait_for_timeout(4000)
    os.system("kill -STOP $SERVER_PID")   # server onbereikbaar
    ctx.set_offline(True); pg.wait_for_timeout(500)
    card=pg.locator("#games .card").nth(2); title=card.locator(".title").inner_text()
    # bestaande game: locatie aanpassen
    card.click(); pg.locator("#gameview").get_by_role("button",name="Bewerk").click()
    if pg.locator("#unlock").is_visible(): pg.click("#unlock")
    pg.fill("#gameform [name=location]","Beurskist"); pg.click("#save"); expect(pg.locator("#toast")).to_contain_text("Bewaard op dit toestel")
    if pg.locator("#gameview").is_visible(): pg.click("#gameview [data-close] >> nth=0")
    expect(card).to_contain_text("Beurskist"); expect(card).to_contain_text("Nog niet verstuurd"); expect(pg.locator("#pending")).to_contain_text("1 wijziging wacht")
    # nieuwe game en een wens
    pg.click("#add"); pg.fill("#gameform [name=title]","Offline Aankoop"); pg.select_option("#gameform [name=platform]","PS5"); pg.click("#save"); expect(pg.locator("#pending")).to_contain_text("2 wijzigingen")
    pg.click("#scanbutton"); pg.fill("#scancode","5030935999999"); pg.click("#scanform button"); pg.get_by_role("button",name="Op wishlist").click(); pg.fill("#wishform input >> nth=0","Offline Wens"); pg.click("#wishform button"); expect(pg.locator("#pending")).to_contain_text("3 wijzigingen"); 
    if pg.locator("#scan").is_visible(): pg.click("#scan [data-close] >> nth=0")
    pg.click("#pending"); expect(pg.locator("#queueitems li")).to_have_count(3); wide("queue"); pg.screenshot(path="v5.png"); pg.click("#queue [data-close]")
    # herladen zonder bereik: de wachtrij en de aanpassing staan er nog
    pg.reload(); expect(pg.locator("#pending")).to_contain_text("3 wijzigingen",timeout=30000); expect(pg.locator("#games .card").nth(2)).to_contain_text("Beurskist")
    # intussen wijzigt iemand anders dezelfde locatie
    os.system("kill -CONT $SERVER_PID")
    other=b.new_context().new_page(); other.goto(U+"/login"); other.fill("[name=username]","tester"); other.fill("[name=password]","testtest123"); other.click(".panel button.primary"); other.wait_for_url("**:8000/"); other.wait_for_selector("#games .card")
    n=other.evaluate("""async t=>{const g=(await api('/api/games')).find(x=>x.title===t && x.platform); await api('/api/games/'+g.id,'PUT',{...g,location:'Zolder boven'}); return g.id}""",title)
    ctx.set_offline(False); expect(pg.locator("#pending")).to_contain_text("vraagt aandacht",timeout=40000)
    pg.click("#pending"); expect(pg.locator("#queueitems li")).to_have_count(1); expect(pg.locator("#queueitems")).to_contain_text("Zolder boven"); pg.screenshot(path="v6.png")
    pg.click("text=Mijn versie"); expect(pg.locator("#pending")).to_be_hidden(timeout=20000)
    res=other.evaluate("""async id=>{const all=await api('/api/games'); const lists=(await api('/api/lists')).lists; const w=lists.find(l=>l.kind==='wishlist'); return [all.find(g=>g.id===id).location, all.filter(g=>g.title==='Offline Aankoop').length, (await api('/api/lists/'+w.id+'/items')).items.map(i=>i.title)]}""",n)
    assert res==["Beurskist",1,["Offline Wens"]],res
    assert not errs, errs
