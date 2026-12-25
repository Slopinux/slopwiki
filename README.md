# slopwiki

Mały generator statycznej wiki z plików Markdown i odsyłaczy `[[wiki]]`.
Potrzebuje Pythona 3.10+ z biblioteką standardową. Gotową witrynę można czytać
bez serwera, internetu i JavaScriptu. Opcjonalne wyszukiwanie działa lokalnie.

Licencja: [MIT](LICENSE).

## Przykład

W katalogu `slopwiki` uruchom `make example` i otwórz `build/example/index.html`.
[Atlas nocnego nieba](example/index.md) pokazuje m.in. kategorie, przekierowanie,
[infoboks, przypis](example/ksiezyc.md) i [wspólny fragment](example/templates/obserwacje.md).
W indeksie wyszukaj `gwiazda poranna`, żeby znaleźć Wenus po aliasie.
Polecenie bez `make`: `./slopwiki.py example --search full -o build/example`.

## Uruchomienie

Zachowaj cały katalog generatora razem z modułami `wiki_*.py`, `theme/` i `search.js`.
W osobnym katalogu swojej wiki umieść `pages/index.md` z pierwszą linią `# Tytuł wiki`.
Jeżeli generator znajduje się obok katalogu wiki, uruchom:

```sh
../slopwiki/slopwiki.py
```

Otwórz `build/site/index.html` w przeglądarce. Po zmianie źródeł ponownie
uruchom generator i odśwież stronę. Możesz skopiować cały katalog `build/site/`
na inny komputer lub na serwer plików statycznych. Linki są względne.

```sh
../slopwiki/slopwiki.py --check                   # sprawdź linki bez zapisu
../slopwiki/slopwiki.py --check --report          # statystyki i osierocone strony
../slopwiki/slopwiki.py --lang en --search titles # interfejs angielski, filtr w indeksie
../slopwiki/slopwiki.py --search full --history    # pełny tekst i historia z lokalnego Git
../slopwiki/slopwiki.py pages -o build/podglad    # własny katalog wynikowy
make -C ../slopwiki check                         # testy samego generatora
```

Ścieżki są liczone względem bieżącego katalogu. Przed zapisem generator sprawdza
odsyłacze wiki, lokalne `href` i `src` w HTML oraz unikalność identyfikatorów.
Nie pobiera adresów zewnętrznych. Kontrola nie obejmuje adresów w CSS ani w skryptach.

Używaj osobnego, zaufanego katalogu wynikowego. Uruchamiaj tylko jeden zapis naraz.
Generator zapisuje tam listę swoich plików w `.slopwiki`, zastępuje je i usuwa
nieaktualne. Po przerwaniu uruchom to samo polecenie ponownie. Do tego czasu
katalog może zawierać strony z dwóch wersji. Nie edytuj plików wynikowych
ani manifestu. Przy odmowie nadpisania zachowaj obce pliki i wskaż czysty
katalog przez `-o`.

## Strony

Każdy plik `pages/*.md` w UTF-8 daje jedną stronę HTML. Plik `index.md` jest
wymagany. Nazwę zacznij małą literą `a`–`z` lub cyfrą. Dalej możesz użyć też
`-` i `_`. Nazwa `indeks` jest zarezerwowana dla automatycznego spisu stron.
Artykuły są w jednym katalogu. Przykład `pages/poradnik.md`:

````md
# Pierwsza sesja
[[Alias:Wprowadzenie]]
[[Category:Poradniki]]

Zacznij od [[index|strony głównej]].

## Polecenia

1. Otwórz terminal.[^terminal]
2. Wpisz polecenie:

```console
ls /bin | sort
```

Wróć do sekcji [[#polecenia]] lub przejdź do [[indeks|spisu stron]].

[^terminal]: Przyda się też karta ze [[index|stroną główną]].
````

Jest to mały podzbiór składni Markdown z odsyłaczami wiki:

- `# Tytuł` w pierwszym wierszu, `## Sekcja` i `### Podsekcja`. Nagłówki
  zawierają zwykły tekst. Kliknięcie nagłówka pokazuje jego adres. Od trzech
  nagłówków sekcji automatycznie powstaje zwijany spis treści. Osobny wiersz
  `__TOC__` włącza go także dla krótszego tekstu, a `__NOTOC__` wyłącza.
- `[[strona]]` używa tytułu strony, `[[strona#sekcja]]` tytułu sekcji,
  `[[#sekcja]]` wskazuje bieżącą stronę, `[[strona|opis]]` zmienia etykietę.
  Kotwice zachowują polskie litery, zamieniają odstępy na `-` i używają
  małych liter. Powtórzenia dostają `-2`, `-3` itd. Odsyłacze zwrotne
  pochodzą z treści artykułów. Możesz podać też tytuł, np. `[[Pierwsza sesja#Polecenia]]`.
- Pusta linia oddziela akapity. Obsługiwane są `**pogrubienie**`, `*kursywa*`,
  kod w pojedynczych grawisach, `[opis](https://example.org/wiki/Nazwa_(typ))`,
  cytaty `> ` i tabele `| kolumna | kolumna |` z nagłówkiem w pierwszym wierszu.
  Formatowanie wewnątrz wiersza jest jednopoziomowe. HTML jest wyświetlany jako tekst.
- Listy `- ` i `1. ` można mieszać. Każdy poziom zagnieżdżenia wymaga dwóch
  spacji wcięcia, maksymalnie 16 poziomów poniżej głównej listy.
- Trzy grawisy na początku wiersza otwierają i zamykają blok kodu.
  Dopisek `console` dodaje wizualny znak zachęty. W kodzie można pokazać
  składnię linków bez tworzenia odsyłaczy.
- `[^nazwa]` odsyła do jednoliniowego przypisu `[^nazwa]: Tekst`. Numeracja
  odpowiada kolejności użycia. Jeden przypis można cytować wiele razy.
  Brakujące, powtórzone, zagnieżdżone i nieużywane definicje są błędem.

## Aliasy, przekierowania i kategorie

Najpierw sprawdzana jest dokładna nazwa pliku bez `.md`, potem tytuły i aliasy
bez rozróżniania wielkości liter. Gdy pasuje kilka stron, użyj nazwy pliku.
`[[Alias:Wprowadzenie]]` w osobnym wierszu pozwala pisać `[[Wprowadzenie]]`.
Alias nie tworzy osobnego adresu.

Aby zachować stary adres, pozostaw pod poprzednią nazwą plik z jednym wierszem:

```md
#REDIRECT [[poradnik#polecenia]]
```

Wewnętrzne odsyłacze prowadzą od razu do celu. Stary adres HTML przekierowuje
czytelnika i wyświetla zwykły link. Generator odrzuca cykle, brakujące cele
i przekierowanie strony głównej.

Wpisz `[[Category:Poradniki]]` w osobnym wierszu, aby dodać stronę do kategorii.
Można dodać kilka takich wierszy. Użyj `[[:Category:Poradniki]]` do wskazania
samej kategorii albo `[[categories]]` do spisu kategorii. Strony `categories`
i `category-…` powstają tylko w razie potrzeby. Konflikt z nazwą artykułu
zatrzymuje generowanie. Pełny indeks artykułów jest zawsze dostępny jako `[[indeks]]`.

## Ilustracje, szablony i infoboksy

`![Opis ilustracji](images/diagram.png)` wstawia plik `pages/images/diagram.png`.
Można używać PNG, JPEG (`.jpg` i `.jpeg`) oraz WebP. Obowiązują zasady nazewnictwa
jak dla stron. Dla dekoracji można świadomie zostawić pusty opis `![](...)`.
Generator sprawdza ścieżkę i nagłówek formatu, kopiuje użyte pliki do katalogu
wynikowego bez zmiany rozmiaru. Nie dekoduje ani nie naprawia obrazów.

Wiersz `{{uwaga}}` wstawia fragment Markdown z `pages/templates/uwaga.md`.
Fragment nie wymaga tytułu. Szablony nie przyjmują parametrów, nie wykonują
kodu i nie mogą zagnieżdżać innych szablonów. Odsyłacze są rozwiązywane
w kontekście strony wstawiającej fragment.

Infoboks to nazwana tabela z dwiema kolumnami:

```md
:::infobox Podręcznik
| Poziom | Początkujący |
| Wstęp | [[poradnik]] |
:::
```

## Wyszukiwanie i redakcja

- `--search titles` dodaje w `indeks.html` filtr tytułów, nazw plików, aliasów
  i kategorii. `--search full` dołącza również tekst artykułów, co zwiększa
  rozmiar indeksu. Wszystkie słowa zapytania muszą wystąpić w danym wpisie.
  Filtr używa niewielkiego skryptu wpisanego w HTML, działa z `file://`.
  Po wyłączeniu JavaScriptu nadal widać pełną listę. Bez `--search` skrypt
  nie trafia do wyniku.
- `--report` wypisuje statystyki, strony osierocone (poza stroną główną)
  i strony bez odsyłaczy wychodzących. Liczy unikalne pary stron połączone
  jawnym odsyłaczem wiki w treści. Pomija odsyłacze do siebie i automatyczne menu.
  Połącz z `--check`, aby sam raport nie zapisywał witryny.
- `--history` wymaga lokalnego Git i zaufanego repozytorium z historią.
  Umieszcza pod artykułem daty, skrócone identyfikatory i **tematy commitów**
  z maksymalnie 10 ostatnich zmian pod bieżącą nazwą pliku. Przed udostępnieniem
  strony sprawdź, czy tematy można ujawnić. Domyślnie Git nie jest uruchamiany.

## Menu i wygląd

Opcjonalny `pages/menu.txt` zawiera grupy `# Nazwa grupy` i identyfikatory
stron po jednym w wierszu. Po spacji możesz dodać krótszą etykietę.
Do 30 artykułów pozostałe strony są dopisywane automatycznie. Powyżej 30
zostają wybrane wpisy, a przy braku wpisów — strona główna i indeks. Pierwszy
wiersz `@only` wymusza krótkie menu, `@all` pełne. Duże menu powtarza się na
każdej stronie. Przykład:

```text
@only
# Na początek
index Start
poradnik
indeks Wszystkie strony
```

`--lang pl` (domyślnie) i `--lang en` ustawiają język HTML i etykiety strony.
Inne kody, np. `de`, korzystają z angielskich etykiet jako podstawy. Własne
tłumaczenia wpisuj do `pages/labels.txt`, po jednym `klucz=Tekst` w wierszu,
np. `backlinks=Odsyłają tutaj`. Dostępne klucze: `pages`, `rest`, `all`,
`backlinks`, `skip`, `top`, `contents`, `categories`, `search`, `fulltext`,
`references`, `history`. Komunikaty narzędzia pozostają po polsku.

Generator wybiera katalog `theme/` w bieżącym katalogu, a gdy go brakuje,
korzysta z własnego prostego motywu. Możesz wskazać inny przez `--theme KATALOG`.
Używaj zaufanych motywów. Motyw zawiera:

- `page.html` — szablon z polami `$site` (tytuł strony głównej), `$title`,
  `$nav`, `$body`, `$related`, `$kind` (`home` lub `article`), `$lang` i polami
  etykiet, np. `$all`. Umieść `$body` w treści dokumentu. Zapis `$$` daje znak `$`.
- `style.css` — arkusz stylów.
- Opcjonalny `icons.txt` — w każdym wierszu identyfikator strony i ścieżka SVG
  oddzielone spacją. `default` ustawia ikonę dla pozostałych stron.
- Opcjonalne pliki `*.svg`, kopiowane do katalogu wynikowego.
