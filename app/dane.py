"""Buduje stronę z portfelem z raportów XTB (zip/xlsx).

Użycie bez Dockera: python app/dane.py [folder_z_raportami] [folder_na_dane]
Wymaga tylko Pythona 3.9+. Do internetu wysyłane są wyłącznie symbole giełdowe
(Yahoo Finance) i kody walut (NBP) - nigdy ilości, kwoty ani numery kont.
"""
import io, json, re, sys, time, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

TU = Path(__file__).resolve().parent

# Początek nazwy pliku z XTB -> nazwa konta. Nieznany prefiks staje się nazwą konta.
KONTA = {"PLN": "Zwykłe", "IKE": "IKE", "OKI": "OKI", "IKZE": "IKZE"}
GIELDY = {"PL": ".WA", "US": "", "UK": ".L", "DE": ".DE", "NL": ".AS", "FR": ".PA",
          "ES": ".MC", "IT": ".MI", "CH": ".SW", "BE": ".BR", "PT": ".LS", "DK": ".CO",
          "SE": ".ST", "NO": ".OL", "FI": ".HE", "CZ": ".PR"}
# Symbole, które na Yahoo nazywają się inaczej niż w XTB.
ALIASY = {"PUR.PL": "MQR.WA", "TSLA.DE": "TL0.DE"}
# Indeksy do porównań: fundusze ETF reinwestujące dywidendy (wynik porównywalny z portfelem).
INDEKSY = [("WIG20", "ETFBW20TR.WA"), ("mWIG40", "ETFBM40TR.WA"), ("sWIG80", "ETFBS80TR.WA"),
           ("S&P 500", "SXR8.DE"), ("Nasdaq 100", "SXRV.DE"), ("MSCI World", "EUNL.DE")]
AKCJE = {"STOCK", "ETF"}
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def arkusze(dane):
    z = zipfile.ZipFile(io.BytesIO(dane))
    teksty = []
    if "xl/sharedStrings.xml" in z.namelist():
        teksty = ["".join(t.text or "" for t in s.iter(NS + "t"))
                  for s in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    rel = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    wynik = {}
    for s in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet"):
        cel = rel[s.get(RID)].lstrip("/")
        wiersze = []
        for r in ET.fromstring(z.read(cel if cel.startswith("xl/") else "xl/" + cel)).iter(NS + "row"):
            w = {}
            for c in r.iter(NS + "c"):
                v, i = c.find(NS + "v"), c.find(NS + "is")
                x = "".join(t.text or "" for t in i.iter(NS + "t")) if i is not None else (v.text if v is not None else "")
                if c.get("t") == "s" and x:
                    x = teksty[int(x)]
                w[re.match("[A-Z]+", c.get("r"))[0]] = x or ""
            wiersze.append(w)
        wynik[s.get("name")] = wiersze
    return wynik


def tabela(wiersze, wymagana):
    """Wiersze pod nagłówkiem zawierającym kolumnę `wymagana`, jako słowniki."""
    for n, w in enumerate(wiersze):
        if wymagana in w.values():
            return [{h: r.get(k, "") for k, h in w.items()} for r in wiersze[n + 1:]]
    return []


def liczba(x):
    return float(x) if x not in ("", None) else 0.0


def dzien(x):
    return (datetime(1899, 12, 30) + timedelta(days=float(x))).strftime("%Y-%m-%d")


class BladDanych(Exception):
    """Błąd, który trzeba pokazać użytkownikowi."""


def pliki_raportow(folder):
    return sorted(p for p in Path(folder).iterdir()
                  if p.suffix.lower() in (".zip", ".xlsx") and not p.name.startswith("~$"))


def wczytaj_raporty(folder, uwagi):
    """Najnowszy raport dla każdego konta. Nieczytelne pliki trafiają do uwag."""
    pliki = []
    for p in pliki_raportow(folder):
        try:
            if p.suffix.lower() == ".zip":
                with zipfile.ZipFile(p) as z:
                    pliki += [(Path(n).name, z.read(n)) for n in z.namelist() if n.lower().endswith(".xlsx")]
            else:
                pliki.append((p.name, p.read_bytes()))
        except (zipfile.BadZipFile, OSError, RuntimeError):
            uwagi.append(f"Nie udało się odczytać pliku {p.name}. Wyeksportuj raport ponownie.")
    najnowsze = {}
    for nazwa, dane in pliki:
        m = re.match(r"([A-Za-z]+)_(\d+)_", nazwa)
        if not m:
            uwagi.append(f"Pominięto plik {nazwa}: nazwa powinna wyglądać jak w eksporcie XTB, np. IKE_12345678_….xlsx.")
            continue
        try:
            ark = arkusze(dane)
        except (zipfile.BadZipFile, KeyError, ET.ParseError):
            ark = {}
        if not {"Closed Positions", "Cash Operations", "Open Positions"} <= ark.keys():
            uwagi.append(f"Pominięto plik {nazwa}: to nie jest pełny raport XTB.")
            continue
        stan = next(float(w["B"]) for w in ark["Open Positions"] if w.get("A", "").startswith("Data as of"))
        if m[0] not in najnowsze or stan > najnowsze[m[0]][0]:
            najnowsze[m[0]] = (stan, KONTA.get(m[1].upper(), m[1].upper()), ark)
    return list(najnowsze.values())


def sprawdz(folder):
    """Czy z raportów w folderze da się zbudować dashboard. Zwraca opis kont albo zgłasza BladDanych."""
    uwagi = []
    try:
        raporty = [parsuj(*r) for r in wczytaj_raporty(folder, uwagi)]
    except Exception as e:  # plik z zewnątrz może być uszkodzony na wiele sposobów
        print("Odrzucono raport:", repr(e), flush=True)
        raise BladDanych("Nie udało się odczytać raportu. Wyeksportuj go z XTB ponownie.")
    if not raporty:
        raise BladDanych(" ".join(["To nie jest eksport z XTB.", *uwagi]))
    if not any(r["partie"] for r in raporty):
        raise BladDanych("W raporcie nie ma żadnych akcji ani ETF-ów.")
    return " ".join(["Wczytano konta: " + ", ".join(f"{r['konto']} (stan na {dzien(r['stan'])})" for r in raporty) + ".", *uwagi])


def parsuj(stan, konto, ark):
    nazwy, partie, operacje, pozaakcyjne = {}, [], [], 0.0
    for w in tabela(ark["Closed Positions"], "Close Time (UTC)"):
        if not w["Ticker"]:
            continue
        if w["Category"] not in AKCJE:
            pozaakcyjne += liczba(w["Profit/Loss"])
            continue
        nazwy[w["Ticker"]] = (w["Instrument"], w["Category"])
        partie.append(dict(t=w["Ticker"], k=konto, v=liczba(w["Volume"]), o=dzien(w["Open Time (UTC)"]),
                           c=dzien(w["Close Time (UTC)"]), po=liczba(w["Open Price"]), pc=liczba(w["Close Price"]),
                           koszt=liczba(w["Purchase Value"]), zysk=liczba(w["Profit/Loss"])))
    biezace = {}
    for w in tabela(ark["Open Positions"], "Instrument/Position"):
        t = w["Ticker"]
        if not t:
            continue
        if w["Category"]:  # wiersz podsumowania instrumentu
            nazwy[t] = (w["Instrument/Position"], w["Category"])
            if w["Category"] in AKCJE and liczba(w["Volume"]):
                biezace[t] = liczba(w["Value"]) / liczba(w["Volume"])
        elif nazwy[t][1] in AKCJE:
            partie.append(dict(t=t, k=konto, v=liczba(w["Volume"]), o=dzien(w["Open time (UTC)"]), c=None,
                               po=liczba(w["Open price"]), pc=None,
                               koszt=liczba(w["Value"]) - liczba(w["Net Profit"]), zysk=0.0))
    gotowka = wplaty = 0.0
    for w in tabela(ark["Cash Operations"], "Comment"):
        typ, kw = w["Type"], liczba(w["Amount"])
        if not w["Time"]:
            continue
        gotowka += kw
        if typ in ("Deposit", "Withdrawal", "IKE deposit") or re.search(r"transfer|deposit", typ, re.I):
            wplaty += kw
            rodzaj = "wplata"
        elif w["Category"] not in AKCJE:
            continue
        elif typ == "Stock purchase":
            rodzaj = "kupno"
        elif typ == "Stocks/ETF sale":
            rodzaj = "sprzedaz"
        elif re.search("dividend", typ, re.I) and not re.search("tax", typ, re.I):
            rodzaj = "dywidenda"
        elif re.search("tax", typ, re.I):
            rodzaj = "podatek"
        else:
            rodzaj = "inne"
        if w["Ticker"]:
            nazwy.setdefault(w["Ticker"], (w["Instrument"], w["Category"]))
        m = re.search(r"BUY (?:\S+ )?([\d.]+)(?:/[\d.]+)? @ ([\d.]+)", w["Comment"])
        operacje.append(dict(d=dzien(w["Time"]), k=konto, r=rodzaj, t=w["Ticker"] or None, kw=round(kw, 2),
                             v=float(m[1]) if m else None, p=float(m[2]) if m else None))
    wg_xtb = sum(liczba(w["Amount"]) for w in tabela(ark["Open Positions"], "Metric") if w.get("Metric") == "Open position value")
    return dict(konto=konto, stan=stan, nazwy=nazwy, partie=partie, operacje=operacje, biezace=biezace,
                gotowka=round(gotowka, 2), wplaty=round(wplaty, 2), pozaakcyjne=round(pozaakcyjne, 2), wg_xtb=wg_xtb)


def pobierz(url):
    for proba in range(3):
        try:
            r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(r, timeout=25) as o:
                return json.load(o)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            blad = e
        except Exception as e:
            blad = e
        time.sleep(1.5 * (proba + 1))
    print("   błąd sieci:", blad)
    return None


def symbol(ticker):
    rdzen, _, kraj = ticker.rpartition(".")
    if ticker in ALIASY:
        return ALIASY[ticker]
    return rdzen.replace(".", "-") + GIELDY[kraj] if kraj in GIELDY else None


def notowania(sym, od):
    if not sym:
        return None
    p1 = int(datetime.fromisoformat(od).replace(tzinfo=timezone.utc).timestamp()) - 10 * 86400
    j = pobierz(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}"
                f"?period1={p1}&period2={int(time.time()) + 86400}&interval=1d&events=split")
    try:
        r = j["chart"]["result"][0]
        przes = r["meta"]["gmtoffset"]
        ceny = {datetime.fromtimestamp(s + przes, timezone.utc).strftime("%Y-%m-%d"): c
                for s, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c}
        return dict(waluta=r["meta"]["currency"], nazwa=r["meta"].get("longName", ""), ceny=ceny,
                    splity=[s["numerator"] / s["denominator"] for s in r.get("events", {}).get("splits", {}).values()]) if ceny else None
    except (TypeError, KeyError, IndexError):
        return None


def kursy_nbp(waluta, od):
    wynik, a, dzis = {}, date.fromisoformat(od) - timedelta(days=10), date.today()
    while a <= dzis:
        b = min(a + timedelta(days=360), dzis)
        j = pobierz(f"https://api.nbp.pl/api/exchangerates/rates/a/{waluta.lower()}/{a}/{b}/?format=json")
        wynik.update({r["effectiveDate"]: r["mid"] for r in (j or {}).get("rates", [])})
        a = b + timedelta(days=1)
    return wynik


def w_pln(n, dni, cache):
    """Dzienne kursy w PLN; dni bez sesji dziedziczą ostatni kurs."""
    dz, kod = (100, "GBP") if n["waluta"] == "GBp" else (1, n["waluta"])
    fx = cache.get("FX_" + kod) if kod != "PLN" else {"": 1}
    if not fx:
        raise BladDanych(f"Brak kursu {kod} z NBP. Następna próba za kilka minut.")
    kf, kc = sorted(fx), sorted(n["ceny"])
    return [ostatnia(n["ceny"], kc, x) / dz * ostatnia(fx, kf, x) for x in dni]


def ostatnia(slownik, klucze, d):
    i = bisect_right(klucze, d) - 1
    return slownik[klucze[max(i, 0)]]


def buduj(folder, plik_cache):
    """Zwraca (dane dla strony, raporty). Wypisuje kontrolę zgodności z XTB."""
    uwagi = []
    raporty = [parsuj(*r) for r in wczytaj_raporty(folder, uwagi)]
    if not raporty:
        raise BladDanych(" ".join(["Wrzuć eksport z XTB (zip lub xlsx) do katalogu raporty.", *uwagi]))
    nazwy, partie, operacje = {}, [], []
    for r in raporty:
        nazwy.update(r["nazwy"]); partie += r["partie"]; operacje += r["operacje"]
    nazwy = {t: n for t, n in nazwy.items() if n[1] in AKCJE}
    if not partie:
        raise BladDanych("W raportach nie ma żadnych akcji ani ETF-ów.")
    od = min(p["o"] for p in partie)
    try:
        cache = json.loads(plik_cache.read_text("utf-8"))
    except (OSError, ValueError):
        cache = {}
    instr = {}

    pocz = {t: min(p["o"] for p in partie if p["t"] == t) for t in {p["t"] for p in partie}}
    print("Pobieram notowania:", len(pocz), "instrumentów i", len(INDEKSY), "indeksów")
    for t in sorted(pocz):
        n = notowania(symbol(t), od)
        if n:
            cache[t] = n
        elif t in cache:
            uwagi.append(f"{nazwy[t][0]}: nie udało się odświeżyć notowań, użyto zapisanych wcześniej.")
        instr[t] = cache.get(t)
    for nazwa, sym in INDEKSY:
        n = notowania(sym, od)
        if n:
            cache["IDX_" + nazwa] = n
        elif "IDX_" + nazwa in cache:
            uwagi.append(f"Indeks {nazwa}: nie udało się odświeżyć notowań, użyto zapisanych wcześniej.")
        else:
            uwagi.append(f"Indeks {nazwa}: brak notowań.")
    indeksy = {nazwa: cache["IDX_" + nazwa] for nazwa, _ in INDEKSY if "IDX_" + nazwa in cache}
    for w in {n["waluta"] for n in [*instr.values(), *indeksy.values()] if n} - {"PLN"}:
        kod = "GBP" if w == "GBp" else w
        k = kursy_nbp(kod, od)
        if k:
            cache["FX_" + kod] = {**cache.get("FX_" + kod, {}), **k}
    tmp = plik_cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache), "utf-8")
    tmp.replace(plik_cache)

    stan = max(r["stan"] for r in raporty)
    koniec = max([dzien(stan)] + [max(n["ceny"]) for n in instr.values() if n])
    dni, d = [], date.fromisoformat(od)
    while d.isoformat() <= koniec:
        if d.weekday() < 5:
            dni.append(d.isoformat())
        d += timedelta(days=1)

    instrumenty = {}
    for t, n in instr.items():
        moje = [p for p in partie if p["t"] == t]
        # znane ceny w PLN za sztukę z samych transakcji
        punkty = {}
        for p in moje:
            punkty[p["o"]] = p["koszt"] / p["v"]
            if p["c"]:
                punkty[p["c"]] = (p["koszt"] + p["zysk"]) / p["v"]
        for r in raporty:
            if t in r["biezace"]:
                punkty[dzien(r["stan"])] = r["biezace"][t]
        if n:
            pln = w_pln(n, dni, cache)
            # Yahoo podaje ceny skorygowane o splity; raport może mieć wolumen sprzed splitu
            krotnosci = {1.0}
            for s in n["splity"]:
                krotnosci |= {k * s for k in krotnosci}
            for p in moje:
                p["m"] = 1.0
                if p["koszt"] < 1:  # akcje przyznane za darmo - brak ceny do porównania
                    continue
                ref = pln[max(bisect_right(dni, p["o"]) - 1, 0)]
                q = p["koszt"] / p["v"] / ref
                p["m"] = min(krotnosci, key=lambda k: abs(q / k - 1))
                if abs(q / p["m"] - 1) > 0.25:
                    uwagi.append(f"{nazwy[t][0]} ({p['o']}): cena zakupu odbiega od notowań o {abs(q / p['m'] - 1):.0%}.")
            # w dniu raportu wygrywa wycena XTB
            for r in raporty:
                if t in r["biezace"] and dzien(r["stan"]) == dni[-1]:
                    pln[-1] = r["biezace"][t]
            start = min(min(n["ceny"]), pocz[t])
        else:
            uwagi.append(f"{nazwy[t][0]} ({t}): brak notowań, wycena według cen z transakcji i raportu XTB.")
            kp = sorted(punkty)
            pln = [ostatnia(punkty, kp, x) for x in dni]
            start = pocz[t]
            for p in moje:
                p["m"] = 1.0
        instrumenty[t] = dict(n=nazwy[t][0], kat=nazwy[t][1], wal=n["waluta"] if n else "PLN",
                              szac=not n, p=[float(f"{x:.6g}") if d >= start else None for d, x in zip(dni, pln)])

    print("Kontrola z XTB (wartość otwartych pozycji):")
    for r in raporty:
        mam = sum(p["v"] * p["m"] * instrumenty[p["t"]]["p"][-1] for p in partie if p["k"] == r["konto"] and not p["c"])
        print(f"  {r['konto']}: dashboard {mam:,.2f} / raport {r['wg_xtb']:,.2f}")
    for u in dict.fromkeys(uwagi):
        print("  !", u)

    dane = dict(dni=dni, instr=instrumenty,
                indeksy=[dict(n=k, p=[float(f"{x:.6g}") for x in w_pln(n, dni, cache)]) for k, n in indeksy.items()], uwagi=list(dict.fromkeys(uwagi)),
                wygenerowano=datetime.now().strftime("%Y-%m-%d %H:%M"),
                konta=[dict(n=r["konto"], gotowka=r["gotowka"], wplaty=r["wplaty"], cfd=r["pozaakcyjne"], stan=dzien(r["stan"]))
                       for r in sorted(raporty, key=lambda r: (list(KONTA.values()) + [r["konto"]]).index(r["konto"]))],
                partie=[dict(t=p["t"], k=p["k"], v=round(p["v"] * p["m"], 6), o=p["o"], c=p["c"],
                             koszt=round(p["koszt"], 2), zysk=round(p["zysk"], 2)) for p in partie],
                oper=sorted(operacje, key=lambda o: o["d"], reverse=True))
    return dane, raporty


WGRYWANIE = ('<button id="wgraj" type="button" hidden>Wgraj raport XTB</button>'
             '<input type="file" id="plik" accept=".zip,application/zip,application/x-zip-compressed" aria-label="Raport XTB (zip)" hidden>')


def skrypt_wgrywania():
    return (TU / "wgraj.js").read_text("utf-8")


def strona(dane):
    js = json.dumps(dane, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (TU / "szablon.html").read_text("utf-8").replace("<!--WGRYWANIE-->", WGRYWANIE).replace(
        "/*WGRAJ*/", skrypt_wgrywania()).replace("/*DANE*/null", js)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else TU.parent / "raporty")
    wyjscie = Path(sys.argv[2] if len(sys.argv) > 2 else TU.parent)
    try:
        html = strona(buduj(folder, wyjscie / "ceny.json")[0])
    except BladDanych as e:
        sys.exit(str(e))
    (wyjscie / "portfel.html").write_text(html, "utf-8")
    print("Gotowe:", wyjscie / "portfel.html")
