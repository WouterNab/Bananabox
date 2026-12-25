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

## Excel opnieuw importeren

- **Verschillen bekijken:** per regel kiezen wat je overneemt. Verwijderen staat standaard uit.
- **Overschrijven:** het bestand wint; games die er niet in staan blijven bewaard.
- **Eerst wissen:** de collectie en hoesfoto's worden vervangen.

Games worden gekoppeld op platform, titel en editie. Pas je in Excel een titel of
platform aan, dan zie je dat als een nieuwe game plus een game die alleen in
Bananabox staat.

## Hardware

Op het tabblad **Hardware** houd je consoles, controllers en accessoires bij, met
kleur, aantal en status. Controllers koppel je aan een console. Foto's upload je
zelf of zoek je op Wikimedia Commons. Hardware zit niet in de Excel-import of
-export, maar wel in een databaseback-up.

## Toegang via https

Gebruik je een domeinnaam met https, zet dan bij de container **Alleen https**
(`COOKIE_SECURE`) op `true`. Inloggen kan daarna niet meer via het http-adres.

## Wishlist en eigen lijsten

Iedere gebruiker heeft een **wishlist** (games en hardware die je nog niet hebt;
met **Gekocht** verhuizen ze naar je collectie) en kan eigen lijsten maken. Deel
een lijst via **Instellingen → Lijsten** met andere gebruikers, alleen lezen of
lezen en bewerken. Anderen zien van gekoppelde games alleen titel, platform,
editie, status en hoes, niet de locatie of opmerkingen. Bewerken gaat over de
lijst zelf; niemand anders kan jouw collectie wijzigen.

## Bijwerken

Staat er bij Bananabox **update ready** (of na **Check for Updates**), klik dan op
**apply update**. Games en accounts blijven bewaard. Wijzigt een update de opbouw
van de database, dan maakt de app eerst een kopie van de tabellen in de database.
Die kopie beschermt niet tegen een kapotte schijf: maak ook zelf back-ups.

## Back-up

```bash
docker exec NAAM-VAN-JE-DATABASECONTAINER pg_dump -U bananabox bananabox > /mnt/user/appdata/bananabox-backup.sql
```

## Veiligheid

- Zet de poorten van de app en je database niet open in je router.
- Wachtwoorden staan alleen in de containerinstellingen op je eigen server,
  niet in deze repository.
