# Bananabox

Je eigen gamecollectie op je Unraid-server: zoeken op computer en telefoon,
beheren, een dashboard met grafieken en import/export met Excel.

Twee containers: **Bananabox-DB** (PostgreSQL) en **Bananabox** (de website).

## Installeren op Unraid

1. Open de Unraid-terminal (`>_` rechtsboven) en haal eenmalig de twee sjablonen op:

   ```bash
   cd /boot/config/plugins/dockerMan/templates-user
   wget -O my-Bananabox-DB.xml https://raw.githubusercontent.com/wouternab/bananabox/main/unraid/bananabox-db.xml
   wget -O my-Bananabox.xml https://raw.githubusercontent.com/wouternab/bananabox/main/unraid/bananabox.xml
   ```

2. Ga naar **Docker → Add Container**, kies bij **Template** `Bananabox-DB`,
   vul een databasewachtwoord in en klik **Apply**.
3. Klik weer **Add Container**, kies `Bananabox` en vul in:
   - **Database-adres**: het IP-adres van je server
   - **Databasewachtwoord**: hetzelfde als in stap 2
   - **Admin-naam** en **Admin-wachtwoord**: kies zelf
4. Open `http://IP-VAN-JE-SERVER:8095`, log in en importeer je Excel via **☰**.

Zet in het Docker-scherm **autostart** aan voor beide, met de database bovenaan.

## Bijwerken

Staat er bij Bananabox **update ready** (of na **Check for Updates**), klik dan op
**apply update**. Games en accounts blijven bewaard. Wijzigt een update de opbouw
van de database, dan maakt de app eerst een kopie van de tabellen in de database.
Die kopie beschermt niet tegen een kapotte schijf: maak ook zelf back-ups.

Werk **Bananabox-DB** niet handmatig bij naar een nieuwere hoofdversie van
PostgreSQL (het sjabloon gebruikt bewust versie 16).

## Back-up

```bash
docker exec Bananabox-DB pg_dump -U bananabox bananabox > /mnt/user/appdata/bananabox-backup.sql
```

## Veiligheid

- Zet de poorten van de app en de database niet open in je router.
- Wachtwoorden staan alleen in de containerinstellingen op je eigen server,
  niet in deze repository.
