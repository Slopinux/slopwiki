# slopwiki

Mały generator statycznej wiki z plików tekstowych.
Potrzebuje Pythona 3.10+ z biblioteką standardową. Działa na komputerze,
na którym tworzysz dokumentację. Gotowa strona to HTML, CSS i opcjonalne pliki SVG.

## Uruchomienie

W katalogu swojej wiki umieść `pages/index.md` z pierwszą linią `# Tytuł wiki`.
Jeżeli generator znajduje się obok katalogu wiki, uruchom:

```sh
../slopwiki/slopwiki.py
```

Otwórz `build/site/index.html` w przeglądarce. Po zmianie źródeł ponownie
uruchom generator i odśwież stronę. Możesz skopiować cały katalog `build/site/`
na inny komputer lub na serwer plików statycznych. Linki są względne.

```sh
../slopwiki/slopwiki.py --check                   # sprawdź linki bez zapisu
../slopwiki/slopwiki.py pages -o build/podglad    # własny katalog wynikowy
make -C ../slopwiki check                         # testy samego generatora
```

Ścieżki są liczone względem bieżącego katalogu. Użyj osobnego katalogu wynikowego.
Generator zapisuje tam listę swoich plików w `.slopwiki`. Przy ponownym
uruchomieniu zastępuje wymienione pliki i usuwa nieaktualne strony.
Nie edytuj wygenerowanych plików. Błędy składni i odsyłaczy są zgłaszane
przed zapisem, z nazwą pliku i numerem wiersza.

## Strony

Każdy plik `pages/*.md` w UTF-8 daje jedną stronę HTML. Plik `index.md` jest
wymagany. Nazwę zacznij małą literą `a`–`z` lub cyfrą. Dalej możesz użyć też
`-` i `_`. Nazwa `indeks` jest zarezerwowana dla automatycznego spisu stron.
Nie ma podkatalogów. Przykład `pages/poradnik.md`:

````md
# Pierwsza sesja

Zacznij od [[index|strony głównej]].

## Polecenia

1. Otwórz terminal.
2. Wpisz polecenie:

```console
ls /bin | sort
```

Wróć do sekcji [[#polecenia]].
````

Jest to mały podzbiór składni Markdown z odsyłaczami wiki:

- `# Tytuł` w pierwszym wierszu, `## Sekcja` i `### Podsekcja`. Nagłówki
  zawierają zwykły tekst. Kliknięcie nagłówka pokazuje jego adres.
- `[[strona]]` używa tytułu strony, `[[strona#sekcja]]` tytułu sekcji,
  `[[#sekcja]]` wskazuje bieżącą stronę, `[[strona|opis]]` zmienia etykietę.
  Kotwice zachowują polskie litery, zamieniają odstępy na `-` i używają
  małych liter. Powtórzenia dostają `-2`, `-3` itd. Odsyłacze zwrotne
  pochodzą z treści artykułów.
- Pusta linia oddziela akapity. Obsługiwane są `**pogrubienie**`, kod
  w pojedynczych grawisach, `[opis](https://example.org)`, listy `- ` i `1. `,
  cytaty `> ` i tabele `| kolumna | kolumna |` z nagłówkiem w pierwszym wierszu.
  Formatowanie wewnątrz wiersza jest jednopoziomowe. HTML jest wyświetlany jako tekst.
- Trzy grawisy na początku wiersza otwierają i zamykają blok kodu.
  Dopisek `console` dodaje wizualny znak zachęty. W kodzie można pokazać
  składnię linków bez tworzenia odsyłaczy.

## Menu i wygląd

Opcjonalny `pages/menu.txt` zawiera grupy `# Nazwa grupy` i identyfikatory
stron po jednym w wierszu. Po spacji możesz dodać krótszą etykietę.
Pozostałe strony są dopisywane automatycznie. Pełny indeks jest w `indeks.html`.

Generator wybiera katalog `theme/` w bieżącym katalogu, a gdy go brakuje,
korzysta z własnego prostego motywu. Możesz wskazać inny przez `--theme KATALOG`.
Używaj zaufanych motywów. Motyw zawiera:

- `page.html` — szablon z polami `$site` (tytuł strony głównej), `$title`,
  `$nav`, `$body`, `$related` i `$kind` (`home` lub `article`).
- `style.css` — arkusz stylów.
- `icons.txt` — w każdym wierszu identyfikator strony i ścieżka SVG
  oddzielone spacją. Wymagany jest wpis `default`.
- Opcjonalne pliki `*.svg`, kopiowane do katalogu wynikowego.
