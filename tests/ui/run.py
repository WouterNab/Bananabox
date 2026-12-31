"""Draait de schermtests in deze map, elk tegen een lege database en een verse server.

Nodig: PostgreSQL (DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME), Playwright met Chromium.
LET OP: de database wordt voor elke test leeggemaakt.
Gebruik: python tests/ui/run.py [naam van een test ...]
"""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT]

import db  # noqa: E402
import fixtures  # noqa: E402

GOOGLE = {"GOOGLE_CLIENT_ID": "a", "GOOGLE_CLIENT_SECRET": "b"}
LOCAL = dict(GOOGLE, PUBLIC_URL="http://localhost:8000")  # voor passkeys
BY_IP = dict(GOOGLE, PUBLIC_URL="http://127.0.0.1:8000")
TESTS = {
    "navigation_search_scan": {}, "play_covers_series": {}, "hardware_offline": BY_IP,
    "bulk_insurance_wishlist": BY_IP, "signup_sharing": BY_IP, "offline_queue": BY_IP,
    "narrow_screens": BY_IP, "passkeys": LOCAL, "passkey_offer": LOCAL, "barcode_on_game": LOCAL,
    "barcode_under_cover": LOCAL, "price_under_cover": LOCAL, "hardware_details": LOCAL,
    "hardware_barcode": LOCAL, "backup_release_share": BY_IP,
}


def wait_for_server(server):
    for _ in range(100):
        if server.poll() is not None:
            break
        try:
            urllib.request.urlopen("http://127.0.0.1:8000/login", timeout=2)
            return
        except OSError:
            time.sleep(0.2)
    raise SystemExit("De testserver start niet.")


def run(name, work):
    with db.connect() as con:
        con.execute("SET client_min_messages = warning")
        con.execute("DROP SCHEMA public CASCADE")
        con.execute("CREATE SCHEMA public")
    env = dict(os.environ, ADMIN_USER="tester", ADMIN_PASSWORD="testtest123",
               TEST_XLSX=os.path.join(work, "games.xlsx"), TEST_PHOTO=os.path.join(work, "cover.jpg"),
               **TESTS[name])
    with open(os.path.join(work, name + ".log"), "w") as log:
        server = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py")],
                                  env=env, cwd=work, stdout=log, stderr=log)
        try:
            wait_for_server(server)
            test = subprocess.run([sys.executable, os.path.join(HERE, name + ".py")], cwd=work,
                                  env=dict(env, SERVER_PID=str(server.pid)),
                                  capture_output=True, text=True, timeout=300)
        finally:
            server.send_signal(18)  # SIGCONT: een test kan de server hebben stilgezet
            server.kill()
            server.wait()
    ok = test.returncode == 0 and "Traceback" not in test.stderr
    print(("geslaagd  " if ok else "MISLUKT   ") + name, flush=True)
    if not ok:
        print(test.stdout[-2000:], test.stderr[-3000:], sep="\n")
    return ok


with tempfile.TemporaryDirectory() as work:
    fixtures.workbook(os.path.join(work, "games.xlsx"))
    fixtures.cover_photo(os.path.join(work, "cover.jpg"))
    failed = [name for name in (sys.argv[1:] or TESTS) if not run(name, work)]
sys.exit(f"Mislukt: {', '.join(failed)}" if failed else 0)
