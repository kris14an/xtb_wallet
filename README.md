# Mój portfel

## Uruchomienie

```
docker compose up -d --build
```

Strona: `http://localhost:8080`, a z innego urządzenia w sieci `http://ADRES-IP-KOMPUTERA:8080`.
Login i hasło są w pliku `.env`. Po ich zmianie uruchom `docker compose up -d`;
wszystkie urządzenia zostaną wtedy wylogowane. Zalogowanie trwa 30 dni albo do kliknięcia „Wyloguj”.

## Po zakupie nowych akcji

1. Wyeksportuj z XTB pełny raport od początku historii konta.
2. Na stronie kliknij „Wgraj raport XTB” i wskaż plik zip. Działa też z telefonu.

Plik jest sprawdzany i zapisywany w trwałej pamięci kontenera (wolumen `dane`), więc przetrwa restart i przebudowę.
Od tej chwili **zastępuje katalog `raporty/`** w całości; następne wgranie zastępuje poprzednie. Wgrywaj więc zip
ze wszystkimi kontami. Na dole strony widać, kiedy wgrano raport. Powrót do katalogu `raporty/`:

```
docker compose exec portfel rm /dane/raporty/raport.zip
```

Dopóki nic nie wgrasz przez stronę, możesz też wrzucać pliki zip lub xlsx do katalogu `raporty/`.

Strona przebuduje się sama w ciągu około minuty. Starszych plików nie trzeba usuwać: dla każdego konta
liczy się najnowszy raport. Nie zmieniaj nazw plików xlsx, bo ich początek (`PLN_`, `IKE_`, `OKI_`)
określa konto. Jeśli XTB nazwie konto OKI inaczej, dopisz ten początek w `KONTA` w `app/dane.py`
i uruchom ponownie polecenie z góry.

Notowania odświeżają się co 3 godziny (`ODSWIEZANIE_GODZ` w `.env`).

## Prognoza

Karta „Prognoza przy obecnym tempie” liczy wartość za 3, 5 lub 10 lat. Dopłata miesięczna i zwrot roczny pochodzą
z ostatnich 12 miesięcy i uwzględniają filtry konta, rodzaju i spółek. Obie liczby możesz zmienić na stronie.
Dla porównania jest wariant ze zwrotem 7% rocznie i same dopłaty bez zysku. Bez inflacji i podatku od zysków.

## Udostępnianie

Połączenie nie jest szyfrowane. W domowej sieci to zwykle wystarcza. Nie wystawiaj portu 8080 wprost
do internetu: użyj VPN (np. Tailscale) albo serwera pośredniczącego z HTTPS (np. Caddy).

Na zewnątrz aplikacja wysyła tylko symbole giełdowe (Yahoo Finance) i kody walut (NBP).

## Problemy

`docker compose logs portfel` pokazuje między innymi porównanie wartości portfela z sumą z raportu XTB.
