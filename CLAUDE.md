# Mój portfel: informacje dla agenta

Prywatny dashboard akcji i ETF-ów właściciela z kont XTB, uruchamiany w Dockerze. Z użytkownikiem rozmawiaj po polsku;
interfejs, nazwy w kodzie i komentarze też są po polsku. Instrukcja dla użytkownika: `CZYTAJ.md` (aktualizuj ją przy zmianach obsługi).

## Czego chce użytkownik
- Obserwować, jak wartość akcji rośnie w czasie, z przeglądaniem i filtrowaniem.
- Rozdzielać konta: zwykłe, IKE, a w przyszłości OKI.
- Porównywać wyniki z popularnymi indeksami.
- Prostej aplikacji w Dockerze, dostępnej w sieci, z katalogiem na kolejne eksporty (`raporty/`).
- Wgrywać eksport (zip) przez stronę; wgrany plik zastępuje ten z `raporty/`.
- Wygodnie korzystać z dashboardu na telefonie.
- Widzieć prognozę na kilka lat przy obecnym tempie inwestowania.
- Własnej strony logowania zamiast okienka przeglądarki.

## Pliki
- `app/dane.py`: parser xlsx, notowania, budowa danych (`buduj`) i strony (`strona`). Tylko biblioteka standardowa Pythona.
- `app/szablon.html`: cały interfejs (CSS, JS, wykresy SVG bez bibliotek). Dane wchodzą w miejsce `/*DANE*/null`.
- `app/logowanie.html`: strona logowania.
- `app/wgraj.js`: wysyłanie raportu; wstawiane do dashboardu i do strony z komunikatem (503).
- `app/serwer.py`: HTTP z logowaniem (formularz i podpisane ciasteczko na 30 dni, klucz w `/dane/klucz`), wątek pilnujący raportów (co 10 s, po wgraniu od razu) i odświeżający notowania (co `ODSWIEZANIE_GODZ`).
- `testy/przegladarka.mjs`: test interfejsu w Chrome bez okna.
- `.env`: login, hasło, port. Nie wypisuj hasła i nie wpisuj go do innych plików.

## Uruchamianie i sprawdzanie
Kod jest kopiowany do obrazu, więc po każdej zmianie w `app/` trzeba przebudować kontener:
```
docker compose up -d --build
docker compose logs portfel
```
W logach „Kontrola z XTB” wartość z dashboardu musi zgadzać się z raportem (dopuszczalne grosze). To podstawowy test poprawności.

Bez Dockera i test interfejsu (KATALOG: pusty katalog tymczasowy poza projektem, ścieżka bezwzględna z `/`):
```
python -B app/dane.py raporty KATALOG
node testy/przegladarka.mjs KATALOG KATALOG/portfel.html KATALOG/portfel.html
```
Oczekiwane: `combo []0`, `wyjatki []`, `overflow mobile 390/390`. Zrzuty ekranu `1.png`–`6.png` trafiają do KATALOGU; obejrzyj je.
Kroki `zamkniete` zgłaszają dziś `ERR`, bo zakładki „Zamknięte” nie ma w `szablon.html` (patrz „Niesprawdzone i otwarte”).
Test otwiera plik, więc nie obejmuje logowania ani wgrywania. Te sprawdzaj w osobnym kontenerze z obrazu `portfel-portfel`,
z własnym wolumenem, portem i hasłem testowym, żeby nie podmienić raportu użytkownika w wolumenie `dane`.
Skrypt zakłada Chrome w `C:/Program Files/Google/Chrome` i pozycję `LPP.PL` w portfelu.

## Format raportu XTB
- Zip zawiera osobny xlsx na konto: `PLN_<nr>_…` (zwykłe), `IKE_<nr>_…`. Konto rozpoznajemy po początku nazwy pliku (`KONTA`).
  Numer wewnątrz arkusza „Open Positions” w pliku IKE jest numerem konta zwykłego, więc się do tego nie nadaje.
- Arkusze: Closed Positions, Cash Operations, Open Positions. Daty to liczby Excela w UTC.
- W Open Positions wiersz z kategorią to suma instrumentu, a wiersze bez kategorii to pojedyncze partie.
- Każdy raport obejmuje całą historię, dlatego dla konta bierzemy tylko najnowszy, nie łączymy kilku.
- `OKI_` to założenie. Prawdziwego eksportu OKI jeszcze nie było; testowano na kopii pliku IKE ze zmienioną nazwą.

## Logowanie
- `POST /logowanie` ustawia ciasteczko `portfel_sesja` (`koniec.podpis`, HttpOnly, SameSite=Lax), `POST /wyloguj` je kasuje.
- Serwer nie trzyma listy sesji. Klucz podpisu zależy od `/dane/klucz`, loginu i hasła: restart nie wylogowuje, zmiana hasła wylogowuje wszystkich.
- Wylogowanie działa tylko na danym urządzeniu. Aby unieważnić wszystkie sesje, zmień hasło albo usuń `/dane/klucz` i zrestartuj kontener.
- Błędna próba trwa 1,5 s, a próby idą pojedynczo (`proby`). Hasło krótsze niż 10 znaków: serwer nie startuje i kontener się zapętla.

## Wgrywanie przez stronę
- `POST /raport` (treść to zip, nagłówek `X-Portfel: 1` chroni przed CSRF) → `dane.sprawdz` → `/dane/raporty/raport.zip`.
- Gdy ten plik istnieje, `raporty/` jest pomijane w całości (`katalog()`); kont z obu źródeł nie łączymy.
- Wersja strony kończy się odciskiem raportu. Po nim przeglądarka poznaje, że nowy plik jest już przeliczony.

## Jak liczone są dane
- Prognoza (`prognoza()`): tempo z ostatnich 12 miesięcy niezależnie od okresu, dopłata = zakupy − sprzedaże − dywidendy, kapitalizacja miesięczna.
  Wariant 7% rocznie to umowne założenie. Jednorazowe duże zakupy (np. czerwiec 2026 na IKE) podnoszą średnią dopłatę.
- Wartość dzienna = partie (data otwarcia i zamknięcia) × dzienny kurs w PLN. Raport nie zawiera historii wartości.
- Kursy: Yahoo Finance (nieoficjalne API), waluty: NBP. W dniu raportu wygrywa wycena XTB.
- Yahoo koryguje kursy o splity; mnożnik `m` partii wyrównuje wolumen sprzed splitu. Dotąd żaden split nie wystąpił, więc ta ścieżka nie była sprawdzona na prawdziwych danych.
- `ALIASY`: spółki o innym symbolu na Yahoo. Rafako i Saule Tech nie mają notowań, używamy cen z transakcji i raportu.
- `INDEKSY` to ETF-y reinwestujące dywidendy, bo Yahoo nie ma historii samych indeksów GPW. Stooq wymaga weryfikacji przeglądarki, nie omijaj jej.
- Stopa zwrotu (`G` w `seria()`) jest ważona czasem. „Ty − indeks” to wynik tych samych przepływów zainwestowanych w indeks.
- Do początku 2025 portfel był bardzo mały, a przez część 2022 i 2023 pusty. Dlatego domyślny okres to 1 rok.
- CFD są celowo pominięte w wykresach i zyskach; ich wynik jest tylko w zakładce Konta.
- Zakładka „Zamknięte” (opis zamierzonego działania, obecnie brak w kodzie) łączy partie sprzedane tego samego dnia; jej suma musi równać się „sprzedaże” w kafelku „Zrealizowane w okresie”.
- Kontrola: zysk z akcji od początku + wynik CFD + odsetki po podatku = „Wynik całego konta” razem.

## Zasady
- Do 600 px szerokości tabele w `#tab` są kartami (CSS i `data-l`). Pozycje używają numerów kolumn (`nth-child`), więc po zmianie kolumn popraw też CSS.
- To prywatne finanse. Nie publikuj strony ani danych (także jako artefaktu) bez wyraźnej prośby. Na zewnątrz wolno wysyłać tylko symbole i kody walut.
- Nie usuwaj logowania. Port 8080 nie ma szyfrowania, więc nie wystawiaj go wprost do internetu.
- Kolory są przypisane na stałe do kont, spółek i indeksów; filtr nie może ich zmieniać. Jasny i ciemny motyw mają osobne zestawy.
- Teksty z raportów wstawiaj do HTML przez `esc()`.

## Niesprawdzone i otwarte
- Zakładki „Zamknięte” nie ma w kodzie, choć opisuje ją ten plik i test. Użytkownik wie; nie zdecydował, czy ją dorobić.
- Prawdziwy telefon: układ sprawdzano tylko w Chrome z emulacją (320–390 px).
- Wejście z innego urządzenia w sieci (zapora Windows).
- Prawdziwy eksport konta OKI.
