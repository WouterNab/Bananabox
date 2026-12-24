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
