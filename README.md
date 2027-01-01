# Bananabox

Je eigen gamecollectie op je Unraid-server: zoeken op computer en telefoon,
beheren, een dashboard met grafieken en import/export met Excel.

Bananabox is één container. De database regel je zelf: je hebt een
**PostgreSQL**-server nodig (versie 13 of nieuwer). MariaDB en MySQL werken niet.

## 1. Database klaarzetten

Heb je nog geen PostgreSQL, installeer er dan een via **Apps** in Unraid.

Maak daarna een eigen gebruiker en database voor Bananabox. Open in het
Docker-scherm de **Console** van je PostgreSQL-container en voer uit
(vervang `KIES-EEN-WACHTWOORD`; heet je beheerdergebruiker niet `postgres`,
gebruik dan die naam na `-U`):

```bash
psql -U postgres -c "CREATE USER bananabox WITH PASSWORD 'KIES-EEN-WACHTWOORD';"
psql -U postgres -c "CREATE DATABASE bananabox OWNER bananabox;"
```

## 2. Bananabox installeren

1. Open de Unraid-terminal (`>_` rechtsboven) en haal eenmalig het sjabloon op:

   ```bash
   cd /boot/config/plugins/dockerMan/templates-user
   wget -O my-Bananabox.xml https://raw.githubusercontent.com/wouternab/bananabox/main/unraid/bananabox.xml
   ```

2. Ga naar **Docker → Add Container**, kies bij **Template** `Bananabox` en vul in:
   - **Database-adres** en **Databasepoort** van je PostgreSQL
   - **Databasewachtwoord** uit stap 1
   - **Admin-naam** en **Admin-wachtwoord**: kies zelf
3. Open `http://IP-VAN-JE-SERVER:8095`, log in en importeer je Excel via **☰**.

Zet in het Docker-scherm **autostart** aan, met de database boven Bananabox.

Is van een game de streepjescode bekend, dan staat die als scanbare streepjes onder de
cover. Een prijsvakje erboven toont **Waarde nu**, of anders de aankoopprijs.
Dit werkt ook bij hardware: daar scan of typ je de code via **Bewerken → Barcode**.
De knop **📷 Scan** vindt games en hardware; een onbekende code koppel je met **🎮 Het is hardware**. Beide zet je uit
bij **☰ → Cover art**.

## Automatische cover art (optioneel)

1. Maak een Twitch-account en zet tweestapsverificatie aan.
2. Registreer op https://dev.twitch.tv/console een applicatie
   (redirect-URL `http://localhost`, type *Confidential*).
3. Vul de **Client ID** en **Client Secret** in bij de Bananabox-container.
   Had je Bananabox al geïnstalleerd: klik op de container → **Edit** →
   **Add another Path, Port, Variable, Label or Device**, kies *Variable* en voeg
   toe met als *Key* `IGDB_CLIENT_ID` en daarna `IGDB_CLIENT_SECRET`.
4. In de app: **☰ → Ontbrekende covers ophalen**.

Alleen exacte titels op een bekend platform worden automatisch gekoppeld. De rest
kies je per game met **Zoek cover**. Eigen foto's worden niet overschreven.

Onder ☰ → **Over Bananabox** zie je welke versie draait, of er een nieuwere is
(daarvoor vraagt de app het aan GitHub) en de link naar dit project.

## Lijsten

Alles staat in een lijst van het soort **games** of **hardware**. Je begint met
*Mijn collectie* en *Mijn hardware*; die kun je hernoemen. Nieuwe lijsten maak je
via **☰ → Lijsten**. Bovenaan Collectie, Hardware en Dashboard kies je welke
lijst je ziet, of al je lijsten samen.

- Een game hoort in één lijst, en kun je daarnaast **ook op andere lijsten**
  zetten (bijv. *Favorieten*).
- **Een lijst verwijderen** verwijdert ook de games of hardware die daarin thuishoren.
- **Delen** kan met andere gebruikers: *alleen lezen* (zonder locatie en
  opmerkingen) of *lezen en bewerken* (games of hardware in die lijst toevoegen,
  wijzigen en verwijderen).
- De **wishlist** is voor wat je nog niet hebt. Met **Gekocht** verhuist het naar
  een lijst naar keuze. Een wens heeft net als een game een cover of foto,
  barcode, maximumprijs en game-informatie; die verhuizen bij **Gekocht** mee.
  Je opent de wishlist via dezelfde keuzelijst als je collecties. Hardwarewensen
  staan los, in de keuzelijst op het tabblad Hardware.

## Uitlenen, waarde, spelen en series

- **Uitlenen:** vul bij een game of hardware *Uitgeleend aan* in. De knop
  **Uitgeleend** boven je collectie toont alles wat nog niet terug is.
- **Waarde:** *Aankoopprijs* en *Waarde nu* vul je zelf in; het dashboard telt ze op.
- **Wat zal ik spelen?** kiest een nog niet gespeelde game uit de lijst die je bekijkt.
- **Series aanvullen** toont welke delen je mist (vereist de IGDB-sleutel
  van de cover art). Met **+ Wishlist** zet je een deel op je wishlist.

Prijzen en uitleen van games staan ook in de Excel-export. **Eerst wissen** met een
bestand zonder die kolommen verwijdert ze.

## Game-informatie

Tik op een game voor het overzicht: uitspeeltijd, score, uitgever, ontwikkelaar,
release, omschrijving en meer. Met **Bewerken** pas je je eigen gegevens aan. Via
**☰ → Game-informatie** kies je wat je wilt zien.

- De informatie komt van IGDB en gebruikt dezelfde sleutel als de cover art.
- **Metacritic-score (optioneel):** vraag een gratis sleutel aan op
  https://rawg.io/apidocs (alleen niet-commercieel gebruik) en voeg bij de
  container de variabele `RAWG_API_KEY` toe. Zonder sleutel zie je de
  critici-score van IGDB.
- Gegevens worden bij het eerste openen opgehaald en in je database bewaard.
  Klopt de game niet, kies dan de juiste via **Bewerken → Andere game kiezen**.
- HowLongToBeat heeft geen officiële API; je krijgt een zoeklink.

## Scannen, zoeken en sorteren

**📷 Scan** in de collectie leest de streepjescode van een doosje en laat zien of je
de game al hebt. Een onbekende code koppel je één keer aan een game (of je maakt er
een nieuwe game mee). Bij **Bewerken** staat een onderdeel **Barcode**: daar scan je de code van die game
of typ je het nummer. Op Android (Chrome) kijkt de camera direct mee; op iPhone maak
je een foto van de code. Rechtstreeks meekijken werkt alleen via https.

Je kunt ook een **foto van de voorkant** maken: Bananabox leest de tekst op het
hoesje en toont de games die erbij passen. Dat gebeurt op je eigen server. Houd het
doosje recht en goed verlicht; bij sierletters lukt het niet altijd.

Zoeken verdraagt typfouten: vindt de gewone zoekopdracht niets, dan zie je wat erop
lijkt. Sorteren en filteren kan op waarde, score en speeltijd. Score en speeltijd
komen uit de game-informatie: haal die voor al je games op via **☰ →
Game-informatie** (bij een grote collectie ongeveer een uur).

De terugknop van je telefoon sluit eerst het geopende venster.

### Onbekende codes opzoeken (optioneel)

Maak een account op [scandex.gamery.app](https://scandex.gamery.app) en voeg in
Unraid bij de container de variabele `SCANDEX_TOKEN` toe met je *Access Token*.
Scan je dan een onbekende code, dan zoekt Bananabox hem op bij ScanDex en anders
bij UPCitemdb, en stelt de game voor. Alleen de streepjescode wordt verstuurd.
Zonder deze variabele worden gescande codes niet naar buiten gestuurd.

Heb je het doosje niet bij de hand, tik dan in datzelfde onderdeel op
**🔎 Zoek streepjescode online**. Titel en platform gaan dan naar UPCitemdb (gratis,
beperkt aantal zoekopdrachten per dag). Jij kiest zelf de juiste code.

### Waarde via eBay (optioneel)

Maak op [developer.ebay.com](https://developer.ebay.com) een **Production**-sleutelset,
rond daar de vraag over *Marketplace Account Deletion* af (anders blijft de sleutel
uitgeschakeld) en voeg bij de container `EBAY_APP_ID` en `EBAY_CERT_ID` toe. Test de
sleutels als beheerder via **☰ → Prijzen → eBay-koppeling testen** en haal daarna met
**Prijzen ophalen** voor al je games de gemiddelde vraagprijs op eBay Nederland op
(goedkoopste en duurste 20% tellen niet mee, minstens 3 aanbiedingen). Alleen lege
waarden en eerder opgehaalde waarden worden ingevuld. Titel, platform en streepjescode
gaan naar eBay. Let zelf op de voorwaarden van je eBay-account.

## Spelen, sterren en eigen foto's

Open een game om 1 tot 5 **sterren** te geven (je kunt erop sorteren) of om hem op
**Nu aan het spelen** te zetten; die staan bovenaan de collectie. Heeft een game nog
geen cover, dan maak je er zelf een foto van via **Bewerken → Hoesfoto** en snijd je die bij.

Bij het zoeken staan de lijst en het platform in beeld; de andere filters en het sorteren
zitten achter **Filters**. Op het dashboard verschijnt een overzicht pas als er gegevens voor zijn.

Bij **📷 Scan** zet je **Reeks scannen** aan om doosje na doosje te verwerken zonder
het venster opnieuw te openen.

Het dashboard toont ook hoe compleet je games zijn (game, doosje, boekje), wat je
nog moet spelen en uit welke genres en jaren je collectie komt.

## Waarde van je collectie

In het gamescherm staan zoeklinks naar eBay (verkochte items), Marktplaats en
PriceCharting. Vul het bedrag in bij **Waarde nu**. Het dashboard toont het
totaal en de waarde per platform, voor de lijst die je kiest.

## Inloggen met een passkey

Na het inloggen biedt de app zelf aan een passkey in te stellen. Passkeys (Face ID,
vingerafdruk of pincode) werken zodra bij de container
`PUBLIC_URL` is ingevuld met je https-adres. Log eerst gewoon in en kies
**☰ → Account → Passkeys → Dit toestel toevoegen**. Daarna staat op het
inlogscherm **Inloggen met passkey**. Kwijtgeraakt toestel? Verwijder de passkey
op dezelfde plek. Een passkey hoort bij je domeinnaam: verandert die, dan voeg je
hem opnieuw toe.

## Excelsjabloon

Heb je nog geen eigen bestand, gebruik dan het
[lege sjabloon](static/Bananabox_sjabloon.xlsx). Voor games zijn alleen
**Platform** en **Title** verplicht, voor hardware alleen **Name**. Het tabblad
*Uitleg* beschrijft de andere kolommen. In de app staat dezelfde download onder
**☰ → Excel**.

## Excel opnieuw importeren

Je kiest eerst in welke lijst je importeert. De andere lijsten blijven zoals ze zijn.

- **Verschillen bekijken:** per regel kiezen wat je overneemt. Verwijderen staat standaard uit.
- **Overschrijven:** het bestand wint; games die er niet in staan blijven bewaard.
- **Eerst wissen:** de games en hoesfoto's in die lijst worden vervangen.

Games worden gekoppeld op platform, titel en editie. Pas je in Excel een titel of
platform aan, dan zie je dat als een nieuwe game plus een game die alleen in
Bananabox staat.

## Hardware

Op het tabblad **Hardware** houd je consoles, controllers en accessoires bij, met
kleur, aantal en status. Controllers koppel je aan een console. Foto's upload je
zelf of zoek je op Wikimedia Commons.

Onder **☰ → Excel** komt je hardware op een eigen tabblad `Hardware` in de
download. Via **Hardware importeren** lees je dat tabblad weer in: bekende
onderdelen worden bijgewerkt (foto's blijven), nieuwe toegevoegd. Alleen als je
daarvoor kiest, verdwijnt wat niet in het bestand staat. Foto's zitten niet in
Excel, wel in een databaseback-up.

## Wishlist vanuit de scanner

Scan je iets dat niet in je collectie zit, tik dan op **☆ Op wishlist**. De
streepjescode wordt onthouden: scan je hem later weer, dan zie je dat hij op je
wishlist staat.

## Offline bekijken en wijzigen

Open de app eerst even met bereik. Daarna kun je op dat toestel ook zonder
internet je collectie, hardware en wishlist bekijken en doorzoeken. Hoesfoto's zie
je alleen als je ze al eens hebt bekeken. Dit werkt alleen via https.

Zonder verbinding kun je ook nieuwe games en wensen toevoegen en van een game de
status, locatie, uitlenen, sterren en opmerking aanpassen. Die wijzigingen blijven
op het toestel staan en worden verstuurd zodra de app weer open is met verbinding.
Is dezelfde game intussen ergens anders aangepast, dan kies je welke versie blijft.
Verwijderen, importeren, foto's en hardware wijzigen kan alleen online. Bij
uitloggen worden de bewaarde gegevens gewist; wat nog niet verstuurd was blijft
staan tot je weer met hetzelfde account inlogt.

## Inloggen met Google (optioneel)

1. Ga naar https://console.cloud.google.com en maak een project.
2. Open **Google Auth Platform**, klik **Get started** en kies **External**.
3. Maak onder **Clients** een client van het type **Web application** met als
   *Authorized redirect URI* `https://JOUW-DOMEIN/auth/google/callback`.
4. Zet onder **Audience** de app op gepubliceerd, of voeg testgebruikers toe.
5. Voeg bij de container drie variabelen toe: `GOOGLE_CLIENT_ID`,
   `GOOGLE_CLIENT_SECRET` en `PUBLIC_URL` (bijv. `https://JOUW-DOMEIN`).
6. Vul in de app onder **☰ → Gebruikers** bij elke gebruiker het Google-adres in.

Standaard komen alleen adressen binnen die je daar invult.

### Zelf een account maken

Onder **☰ → Gebruikers → Zelf aanmelden** kies je of mensen met Google zelf een
account mogen maken: niet (standaard), na jouw goedkeuring, of direct. Een nieuwe
gebruiker begint met lege, eigen lijsten.

Onder **☰ → Statistieken** ziet de beheerder hoeveel gebruikers en lijsten er zijn
(alleen aantallen).

### Lijsten delen

Onder **☰ → Lijsten** deel je een lijst door de gebruikersnaam of het Google-adres
in te vullen, met **Alleen lezen** of **Lezen en bewerken**.

 Zet het client secret nooit op GitHub.

## Meerdere games tegelijk aanpassen

Tik in de collectie op **☑ Selecteren**, kies de games en tik op **Aanpassen…**.
Je kunt in één keer de locatie of status wijzigen, of ze naar een andere lijst
verplaatsen.

## Verzekeringsoverzicht

**☰ → Verzekering** toont al je games en hardware met aankoopprijs en waarde, per
platform en in totaal. Druk het af of bewaar het als PDF. De bedragen zijn de
bedragen die je zelf hebt ingevuld.

## Jaaroverzicht en wishlist

Op het **Dashboard** zie je per jaar wat je hebt toegevoegd en uitgespeeld. Op de
wishlist kun je een prioriteit en maximumprijs invullen. Van een game die nog moet
verschijnen zie je de releasedatum en hoeveel dagen het nog duurt (met IGDB, bij
precies dezelfde titel).

## Delen met een link (zonder account)

Tik op het tabblad **Lijsten** bij je wishlist of een gameslijst op **Delen** en maak een
link. Wie de link heeft kan alleen kijken. Bij een gameslijst zijn dat titel, platform en
cover; bij de wishlist ook de releasedatum. Prijzen, notities, streepjescodes, locatie en
uitleen zijn niet zichtbaar. **Link uitzetten** maakt de link meteen ongeldig.
De link werkt alleen buitenshuis als je app ook van buiten bereikbaar is.

## Scannen lukt niet?

- **Streepjescode:** houd de code binnen het kader, op zo'n 10–20 cm, en gebruik de
  zaklamp bij weinig licht. Bij glans helpt het om het doosje iets te kantelen.
- **Voorkant:** Bananabox vergelijkt de foto met je opgehaalde covers en leest de
  tekst. Haal dus eerst covers op (**☰ → Cover art**). De eerste foto na een update
  of herstart duurt langer.

## Taal (Nederlands / English)

Iedere gebruiker kiest zijn eigen taal onder **☰ → Account**. Het inlogscherm volgt
de taal van de browser. Wat je zelf invoert en informatie van andere websites
(zoals game-omschrijvingen) wordt niet vertaald.

Nieuwe tekst toevoegen: schrijf hem in het Nederlands als `_t("…")` (JavaScript),
`_("…")` (schermen) of `t("…")` (Python) en zet de vertaling in `lang/en.json`.
`tests/test_i18n.py` controleert of er niets ontbreekt.

## Toegang via https

Gebruik je een domeinnaam met https, zet dan bij de container **Alleen https**
(`COOKIE_SECURE`) op `true`. Inloggen kan daarna niet meer via het http-adres.

## Bijwerken

Staat er bij Bananabox **update ready** (of na **Check for Updates**), klik dan op
**apply update**. Games en accounts blijven bewaard. Wijzigt een update de opbouw
van de database, dan maakt de app eerst een kopie van de tabellen in de database.
Die kopie beschermt niet tegen een kapotte schijf: maak ook zelf back-ups.

Elke maandag bouwt GitHub de image opnieuw, zodat beveiligingsupdates meekomen, ook als
Bananabox zelf niet verandert. Je ziet dan **update ready**; bijwerken gaat hetzelfde.
GitHub zet zo'n weekschema uit als er 60 dagen niets aan de code verandert; zet het dan weer
aan op de pagina **Actions**.

## Back-up

**In de app** (per gebruiker): **☰ → Back-up → Download back-up** geeft één zip met je
lijsten, games, hardware, wensen en foto's. Terugzetten vervangt de lijsten met dezelfde
naam; accounts en delen zitten er niet in. Lukt het terugzetten van een groot bestand
niet via je domeinnaam, doe het dan thuis via `http://IP-VAN-JE-SERVER:8095`
(een proxy zoals Cloudflare beperkt de uploadgrootte).

**Alles tegelijk** (alle gebruikers en accounts), in de Unraid-terminal:

```bash
docker exec NAAM-VAN-JE-DATABASECONTAINER pg_dump -U bananabox bananabox > /mnt/user/appdata/bananabox-backup.sql
```

## Veiligheid

- Zet de poorten van de app en je database niet open in je router.
- Wachtwoorden staan alleen in de containerinstellingen op je eigen server,
  niet in deze repository.

## Tests

GitHub draait bij elke wijziging de servertests (`tests/test_*.py`) en de
schermtests in een echte browser (`tests/ui_test.py` en `tests/ui/`). Pas als
alles slaagt wordt de nieuwe image gepubliceerd. `tests/ui/run.py` maakt de
opgegeven database voor elke test leeg: gebruik daar nooit je eigen database voor.
