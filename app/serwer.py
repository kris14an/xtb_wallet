"""Serwer portfela: pilnuje katalogu z raportami, odświeża notowania, podaje stronę po zalogowaniu."""
import gzip, hashlib, hmac, html, json, os, secrets, sys, threading, time, traceback, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import dane

RAPORTY = Path(os.environ.get("RAPORTY", "/raporty"))
DANE = Path(os.environ.get("DANE", "/dane"))
WGRANE = DANE / "raporty"  # raport wgrany przez stronę; gdy jest, zastępuje katalog RAPORTY
LIMIT = 20 * 1024 * 1024
PORT = int(os.environ.get("PORT_WEWN", "8080"))
CO_ILE = float(os.environ.get("ODSWIEZANIE_GODZ") or 3) * 3600
LOGIN = os.environ.get("PORTFEL_LOGIN", "")
HASLO = os.environ.get("PORTFEL_HASLO", "")

stan = {"html": None, "wersja": "", "blad": "Trwa pierwsze pobieranie notowań. Strona odświeży się sama."}
obudz = threading.Event()
zapis = threading.Lock()
proby = threading.Lock()
CIASTKO = "portfel_sesja"
SESJA = 30 * 86400  # tyle sekund trwa zalogowanie
klucz = b""


def wczytaj_klucz():
    """Klucz podpisu sesji. Zależy też od loginu i hasła, więc ich zmiana wylogowuje wszystkich."""
    plik = DANE / "klucz"
    if not plik.exists():
        tmp = DANE / "klucz.tmp"
        tmp.write_bytes(secrets.token_bytes(32))
        tmp.chmod(0o600)
        tmp.replace(plik)
    return hmac.digest(plik.read_bytes(), f"{LOGIN}\n{HASLO}".encode(), "sha256")


def podpis(koniec):
    return hmac.new(klucz, koniec.encode(), "sha256").hexdigest()


def nowa_sesja():
    koniec = str(int(time.time()) + SESJA)
    return f"{koniec}.{podpis(koniec)}"


def wazna_sesja(v):
    koniec, _, p = v.partition(".")
    return hmac.compare_digest(p.encode(), podpis(koniec).encode()) and int(koniec) > time.time()


def katalog():
    return WGRANE if (WGRANE / "raport.zip").exists() else RAPORTY


def odcisk():
    """Zmienia się, gdy ktoś doda, podmieni lub usunie raport."""
    k = katalog()
    opis = [str(k)] + [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in dane.pliki_raportow(k)]
    return hashlib.sha256(repr(opis).encode()).hexdigest()[:16]


def przebuduj(raport):
    """Końcówka wersji to odcisk raportu: po niej strona poznaje, że wgrany plik jest już przeliczony."""
    wersja = f"{int(time.time())}-{raport}"
    try:
        k = katalog()
        d, _ = dane.buduj(k, DANE / "ceny.json")
        d["wersja"] = wersja
        if k == WGRANE:
            d["wgrany"] = time.strftime("%Y-%m-%d %H:%M", time.localtime((k / "raport.zip").stat().st_mtime))
        stan.update(html=gzip.compress(dane.strona(d).encode()), wersja=wersja, blad=None)
        print("Strona gotowa.", flush=True)
        return True
    except dane.BladDanych as e:
        stan.update(html=None, wersja=wersja, blad=str(e))
        print(e, flush=True)
    except Exception:
        traceback.print_exc()
        if not stan["html"]:
            stan.update(wersja=wersja, blad="Nie udało się przygotować danych. Szczegóły: docker compose logs.")
    return False


def zapisz_raport(tresc):
    """Sprawdza wgrany plik i dopiero wtedy podmienia poprzedni. Zwraca opis i odcisk."""
    with zapis:
        nowy = DANE / "nowy"
        nowy.mkdir(exist_ok=True)
        plik = nowy / "raport.zip"
        try:
            plik.write_bytes(tresc)
            opis = dane.sprawdz(nowy)
            WGRANE.mkdir(exist_ok=True)
            plik.replace(WGRANE / "raport.zip")
        finally:
            plik.unlink(missing_ok=True)
        obudz.set()
        return opis, odcisk()


def pilnuj():
    widziany, nastepne = None, 0.0
    while True:
        try:
            teraz = odcisk()
            if teraz != widziany:
                time.sleep(3)  # plik może się jeszcze kopiować
                if odcisk() != teraz:
                    continue
                nastepne = 0
            if time.time() >= nastepne:
                widziany = teraz
                nastepne = time.time() + (CO_ILE if przebuduj(teraz) else 300)
        except OSError as e:
            print("Katalog z raportami niedostępny:", e, flush=True)
        obudz.wait(10)
        obudz.clear()


class Obsluga(BaseHTTPRequestHandler):
    server_version, sys_version = "portfel", ""
    timeout = 30

    def odpowiedz(self, kod, tresc, typ="text/html; charset=utf-8", **nag):
        self.send_response(kod)
        naglowki = {"Content-Type": typ, "Content-Length": str(len(tresc)), "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                               "img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}
        for k, v in {**naglowki, **{k.replace("_", "-"): v for k, v in nag.items()}}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(tresc)

    def zalogowany(self):
        for c in self.headers.get("Cookie", "").split(";"):
            nazwa, _, v = c.strip().partition("=")
            if nazwa == CIASTKO and wazna_sesja(v):
                return True
        return False

    def tekst(self, kod, t, **nag):
        self.odpowiedz(kod, t.encode(), "text/plain; charset=utf-8", **nag)

    def wpuszczony(self):
        if self.zalogowany():
            return True
        self.tekst(401, "Sesja wygasła. Odśwież stronę i zaloguj się ponownie.")
        return False

    def strona_logowania(self, kod=200, blad="", login=""):
        s = (Path(__file__).parent / "logowanie.html").read_text("utf-8")
        s = s.replace("<!--BLAD-->", f'<p class="blad" role="alert">{html.escape(blad)}</p>' if blad else "")
        self.odpowiedz(kod, s.replace("<!--LOGIN-->", html.escape(login)).encode())

    def na_glowna(self, sesja, waznosc):
        https = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        self.odpowiedz(303, b"", Location="/",
                       Set_Cookie=f"{CIASTKO}={sesja}; Path=/; Max-Age={waznosc}; HttpOnly; SameSite=Lax{https}")

    def zaloguj(self):
        try:
            ile = int(self.headers.get("Content-Length", ""))
        except ValueError:
            ile = 0
        if not 0 < ile <= 4096:
            return self.strona_logowania(400, "Nieprawidłowe dane logowania.")
        pola = urllib.parse.parse_qs(self.rfile.read(ile).decode("utf-8", "replace"))
        login, haslo = pola.get("login", [""])[0], pola.get("haslo", [""])[0]
        with proby:  # jedna próba naraz, a błędna trwa 1,5 s: spowalnia zgadywanie hasła
            dobre = hmac.compare_digest(f"{login}\n{haslo}".encode(), f"{LOGIN}\n{HASLO}".encode())
            if not dobre:
                time.sleep(1.5)
        if not dobre:
            return self.strona_logowania(401, "Nieprawidłowy login lub hasło.", login)
        self.na_glowna(nowa_sesja(), SESJA)

    def do_POST(self):
        if self.path == "/logowanie":
            return self.zaloguj()
        if self.path == "/wyloguj":
            return self.na_glowna("", 0)
        if not self.wpuszczony():
            return
        if self.path != "/raport":
            return self.tekst(404, "Nie ma takiej strony.")
        # Własnego nagłówka obca strona nie wyśle, więc nie podmieni raportu w imieniu zalogowanego.
        if self.headers.get("X-Portfel") != "1":
            return self.tekst(403, "Niedozwolone żądanie.")
        try:
            ile = int(self.headers.get("Content-Length", ""))
        except ValueError:
            ile = 0
        if not 0 < ile <= LIMIT:
            return self.tekst(413 if ile > LIMIT else 400, "Plik jest pusty albo za duży (limit 20 MB).")
        tresc = self.rfile.read(ile)
        if len(tresc) != ile:
            return self.tekst(400, "Plik nie dotarł w całości. Spróbuj ponownie.")
        try:
            opis, raport = zapisz_raport(tresc)
        except dane.BladDanych as e:
            return self.tekst(400, str(e))
        except OSError:
            traceback.print_exc()
            return self.tekst(500, "Nie udało się zapisać pliku. Szczegóły: docker compose logs.")
        print("Wgrano raport przez stronę.", flush=True)
        self.odpowiedz(200, json.dumps({"tekst": opis, "raport": raport}).encode(), "application/json")

    def do_GET(self):
        if self.path == "/zdrowie":
            return self.odpowiedz(200, b"ok", "text/plain")
        if self.path.split("?")[0] == "/" and not self.zalogowany():
            return self.strona_logowania()
        if self.path == "/logowanie":  # np. odświeżenie po błędnym haśle
            return self.odpowiedz(303, b"", Location="/")
        if not self.wpuszczony():
            return
        if self.path == "/wersja":
            return self.odpowiedz(200, stan["wersja"].encode(), "text/plain")
        if self.path.split("?")[0] != "/":
            return self.tekst(404, "Nie ma takiej strony.")
        if stan["html"]:
            return self.odpowiedz(200, stan["html"], Content_Encoding="gzip")
        self.odpowiedz(503, ('<!DOCTYPE html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                             '<title>Mój portfel</title><body style="font:16px system-ui;max-width:36em;margin:15vh auto;padding:0 20px">'
                             f"<h1>Mój portfel</h1><p>{html.escape(stan['blad'])}</p>"
                             f'{dane.WGRYWANIE}<p id="wgrajInfo" role="status" hidden></p><script>{dane.skrypt_wgrywania()}'
                             f"setInterval(async()=>{{try{{const r=await fetch('/wersja');if(r.ok&&await r.text()!=={json.dumps(stan['wersja'])})location.reload()}}catch{{}}}},5000)"
                             "</script>").encode())

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    if not LOGIN or len(HASLO) < 10:
        sys.exit("Ustaw w pliku .env PORTFEL_LOGIN i PORTFEL_HASLO (co najmniej 10 znaków).")
    klucz = wczytaj_klucz()
    threading.Thread(target=pilnuj, daemon=True).start()
    print(f"Serwer działa na porcie {PORT}.", flush=True)
    ThreadingHTTPServer(("", PORT), Obsluga).serve_forever()
