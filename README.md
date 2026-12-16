# aicalc – kalkulator kosztów AI

Jednoplikowy kalkulator edukacyjny porównujący miesięczny koszt asystenta RAG w
czterech wariantach:

1. płatne API modelu (plus stała infrastruktura wokół API),
2. GPU w chmurze,
3. **małe wdrożenie na Dell Pro Max GB10** – pakiet wyceniony na **35 000 PLN**,
4. własny serwer (RTX PRO 6000).

Nad infrastrukturą liczona jest warstwa **oprogramowania RAG** (neutralna etykieta, edytowalne kwoty):
przy API i chmurze jako SaaS (domyślnie 5 000 PLN / mies. w obu), przy Dell
GB10 i własnym serwerze jako sprzedaż licencji (150 000 PLN jednorazowo,
amortyzowane przez 36 mies.) z rocznym kontraktem wsparcia (20 000 PLN / rok).
Każda karta pokazuje sumę oraz podział „Oprogramowanie · Infrastruktura”;
na wykresie narastającym licencja płatna jest w miesiącu 0 i nie powtarza się
przy wymianie sprzętu.

To **szacunek kosztu inferencji**, a nie oferta, wycena wdrożenia ani gwarancja
jakości lub przepustowości. Wszystkie kwoty są netto, bez VAT.

## Funkcje dodane 2026-10-21

- Przełącznik **„Uwzględnij koszt oprogramowania AI”** (`softwareOn`, domyślnie
  włączony) wyłącza warstwę oprogramowania RAG we wszystkich opcjach; wartość jest
  częścią scenariusza (autozapis w przeglądarce oraz link URL z przycisku „Kopiuj link”) i kontraktu DOM (`data-software-on`).
- **Werdykt** jednym zdaniem nad kartami (`#verdict`, `data-verdict-winner`,
  `data-verdict-recommended`, `data-verdict-savings-pct`) oraz wnioski zapisane
  jako zdania.
- Scenariusz (wartości i wczytany cennik CSV) zapisuje się automatycznie w
  `localStorage` przeglądarki i wraca po odświeżeniu; „Resetuj” (lub `Alt+R`, z potwierdzeniem przy zmienionych ustawieniach) w
  nagłówku przywraca domyślne, a „Kopiuj link” tworzy adres URL z bieżącymi parametrami.
- Pomoc pod polami, słowniczek, pasek bieżących sum przy przewijaniu, skok z
  komunikatu walidacji do pola, kolumna „Sprawdzono” ze źródłem cen w tabeli
  modeli, znaczniki przecięć kosztów na wykresie (`data-crossovers`).

## Uruchomienie

Projekt nie ma buildu ani zależności npm. Otwórz
[`/home/andrzey/git-claude/aicalc/index.html`](/home/andrzey/git-claude/aicalc/index.html) bezpośrednio w
przeglądarce (`file://`) albo uruchom opcjonalny serwer:

```bash
cd /home/andrzey/git-claude/aicalc
python3 -m http.server 8000
```

Następnie otwórz <http://127.0.0.1:8000/index.html>.

Wersja online: <https://koszty-ai.warsztaty-ai.com/> (GitHub Pages z domeną z `CNAME`).

## Kalkulatory dodatkowe

Obok kalkulatora RAG (`index.html`) są trzy strony pomocnicze. Wszystkie
działają tak samo jak główna: bez buildu, z `file://`, z przełącznikiem PL/EN (`?lang=pl|en`)
i z paskiem nawigacji w nagłówku. Wersje online:

- <https://koszty-ai.warsztaty-ai.com/seats.html>
- <https://koszty-ai.warsztaty-ai.com/agent.html>
- <https://koszty-ai.warsztaty-ai.com/jak-placimy.html>

Wspólne założenia: kwoty są szacunkami, w PLN netto (bez VAT); kurs `fx` =
4,1325 PLN/USD (wartość wbudowana: kurs średni NBP z 2026-12-11, tabela
241/A/NBP/2026; panel „Ceny modeli” pobiera aktualny kurs średni NBP), `workDays` = 250 dni w roku,
`users` = 20. Żadna strona nie wycenia czasu pracy ludzi: nie ma stawki
godzinowej ani porównania z pracą ręczną. Ceny modeli i współczynniki tokenów
pochodzą z tej samej migawki co `index.html` (pilnuje tego
`tests/sub-sync.test.cjs`).

### Subskrypcje vs API vs lokalnie

Strona `seats.html`: ile kosztuje zespół, gdy każdy ma płatne miejsce
(subskrypcję), gdy używa się API przez własny interfejs czatu albo gdy model
działa lokalnie na sprzęcie firmy.

Wzory (miesięcznie):

- subskrypcje: `users × cena_miejsca_USD × fx`,
- API: `users × (chatsPerDay × workDays / 12) × koszt_jednego_czatu + uiOps`,
  gdzie koszt czatu to `(inTok × cena_wejścia + outTok × cena_wyjścia) / 1M × fx`
  (tokeny przeliczone współczynnikiem rodziny modelu i języka dokumentów),
- lokalnie: `ceil(users / localMaxUsers) × (localCapex / localAmort +
  localPower / 1000 × 24 × 30,4 × kwh) + localOps + uiOps`,
- punkt przecięcia: liczba czatów dziennie na osobę, od której subskrypcja
  jest tańsza niż API. Ma jeden z trzech rodzajów (`data-break-even-kind`):
  `from` – subskrypcja jest tańsza od podanej liczby rozmów
  (`data-break-even-chats`), `always` – jest tańsza przy każdym użyciu (cena
  miejsca nie przekracza utrzymania czatu na osobę), `never` – nigdy nie jest
  tańsza, bo rozmowy przez API nic nie kosztują i zostaje samo `uiOps`. Gdy
  model API nie mieści rozmowy, karta i wykres słupkowy oznaczają API jako „Niedostępne”, a zdanie o progu znika z werdyktu. Powyżej 100 osób karta GB10 wyświetla ostrzeżenie o konieczności łączenia kilku stacji i odsyła do porównania z własnym serwerem lub chmurą w kalkulatorze RAG.

| Parametr | Domyślnie |
| --- | --- |
| `plan` | ChatGPT Business (lub inny plan z listy, lub własna cena `customUsd` = 30 USD) |
| `chatsPerDay` | 15 |
| `inTok` / `outTok` | 3 000 / 700 tokenów na czat |
| `model` | OpenAI GPT-6.1 Sol |
| `uiOps` | 500 PLN / mies. (interfejs czatu przy API i lokalnie) |
| `localCapex` / `localAmort` | 35 000 PLN / 36 mies. |
| `localPower` / `kwh` | 240 W / 1,00 PLN za kWh |
| `localOps` | 0 PLN / mies. |
| `localMaxUsers` | 100 użytkowników na jednostkę |

Ceny miejsc, sprawdzone **2026-11-05** (USD za miejsce za miesiąc, rozliczenie
miesięczne, bez VAT):

| Plan | Cena | Źródło |
| --- | --- | --- |
| ChatGPT Business | 25 USD | <https://help.openai.com/en/articles/8792828-chatgpt-business-overview> |
| Microsoft 365 Copilot | 25,2 USD | <https://www.microsoft.com/en-us/copilot/pricing/business> |
| Claude Team | 25 USD | <https://claude.com/pricing> |

Microsoft 365 Copilot wymaga bazowej licencji Microsoft 365, której cena nie
jest tu doliczana (strona pokazuje o tym osobną uwagę).

Zastrzeżenia: to szacunki, nie oferta; ceny listowe zmieniają się, a plany
mają limity użycia i funkcje, których kalkulator nie porównuje; kwoty netto w
PLN; przepustowość GB10 (`localMaxUsers`) nie została sprawdzona na stronie
miejsc – to założenie, które trzeba zmierzyć na własnym modelu.

### Jak płacimy za AI?

Strona `jak-placimy.html` nie liczy, tylko wyjaśnia. Schemat (na podstawie
ilustracji „Za co płacimy, korzystając z AI”) pokazuje trzy sposoby płacenia:
używanie aplikacji (abonament za osobę), korzystanie z modelu przez API (tokeny)
i własną infrastrukturę (sprzęt lub wynajem GPU, opcjonalnie licencja na model).
Każdy sposób ma kartę: za co płacisz, przykładowe ceny, kiedy koszt rośnie, o czym
łatwo zapomnieć i kiedy to dobry wybór, z linkami do kalkulatorów. Przykładowe ceny
są brane z `sub/core.js` (`SEAT_PLANS`, `MODELS`, domyślne wartości GB10), więc
zgadzają się z kalkulatorami. Pod kartami jest tabela porównawcza. Strona nie ma
panelu ustawień (`renderNav(..., { tools: false })`).

### Agent / automatyzacja

Strona `agent.html`: koszt agenta, który wykonuje zadania w kilku krokach
(wywołaniach modelu) i korzysta z narzędzi.

Wzory:

- tryb kontekstu `contextMode`: `growing` (domyślnie, „Rośnie z każdym krokiem”)
  albo `flat` („Stały”); wejście kroku k (od 1):
  `growing`: `inTok + (k − 1) × (outTok + toolOutTok)`, `flat`: `inTok`,
- każdy krok liczy się osobno funkcją `chatCost` (współczynnik tokenizera i
  języka, ceny długiego kontekstu powyżej `tierAbove` dla danego kroku);
  model jest dostępny tylko wtedy, gdy mieści się każdy krok (pierwszy
  niepasujący krok daje powód: `ctxOver` / `outputOver`),
- `inPerRun` i `outPerRun` to sumy kosztów wejścia i wyjścia po krokach,
  `retryPerRun = (inPerRun + outPerRun) × retryPct / 100`,
  `llmPerRun = (inPerRun + outPerRun) × (1 + retryPct / 100)`,
  `perRun = llmPerRun + toolPln`, miesięcznie `runs × perRun + platform`,
  rocznie `miesięcznie × 12`,
- podział miesięczny (`breakdown`): wejście `runs × inPerRun`, wyjście
  `runs × outPerRun`, ponowienia `runs × retryPerRun`, narzędzia
  `runs × toolPln`, platforma `platform`; części sumują się do kosztu
  miesięcznego,
- zakres (`agentRange`, tylko miesięcznie): niski przy
  `max(1, round(steps × 0,5))` kroków i `retryPct × 0,5`, wysoki przy
  `round(steps × 1,5)` kroków i `retryPct × 2`; reszta bez zmian,
- inne modele (`agentModelTable`): ten sam scenariusz na każdym modelu,
  dostępne od najtańszego miesięcznie, niedostępne na końcu,
- skala (`agentScale`) dla 100, 1 000, 10 000 i 100 000 uruchomień:
  `runs × perRun + platform`, koszt jednego uruchomienia z platformą
  `miesięcznie / runs`, udział platformy `platform / miesięcznie`,
- budżet (`agentBudgetRuns`): `floor((budget − platform) / perRun)`; 0, gdy
  budżet nie przekracza platformy; brak wyniku, gdy model jest niedostępny,
- domyślnie (tryb `growing`, kurs `fx` = 4,1325): wejścia kroków 4 000, 5 000, …, 9 000 tokenów,
  model GPT-6.1 Sol, 0,5137 PLN na uruchomienie, 1 327,33 PLN / mies.,
  15 928,00 PLN / rok, zakres 764,49–2 185,24 PLN / mies., budżet 1 000 PLN
  mieści 1 362 uruchomienia; w trybie `flat` 0,3773 PLN i 1 054,59 PLN / mies. Gdy wybrany jest model zawsze używający rozumowania (`GPT-6 Astra`, `Claude Fable 5.1`), pod wyborem modelu pojawia się informacja o mnożniku wyjścia `×3`,
- strona opisuje w pięciu krokach, co agent robi w jednym uruchomieniu, a
  zaraz potem tabela „Kroki jednego uruchomienia” podaje liczby (przy
  ponad 12 krokach widać kroki 1–5, „…” i ostatnie 3; suma obejmuje wszystkie).

Gotowe scenariusze ustawiają tylko `runs` i `steps`: obsługa maili 3 000 / 4,
raport sprzedaży 20 / 12, faktury 800 / 5.

| Parametr | Domyślnie |
| --- | --- |
| `model` | OpenAI GPT-6.1 Sol |
| `runs` | 2 000 zadań / mies. |
| `steps` | 6 kroków na zadanie |
| `contextMode` | `growing` |
| `inTok` | 4 000 tokenów w 1. kroku (instrukcja i dane) |
| `outTok` | 400 tokenów na krok |
| `toolOutTok` | 600 tokenów wyniku narzędzia na krok (tylko `growing`) |
| `retryPct` | 10% (powtórzenia) |
| `toolPln` | 0,05 PLN na zadanie |
| `platform` | 300 PLN / mies. |
| `budget` | 1 000 PLN / mies. |

Kontrakt DOM (`?verify=1` sprawdza go razem z rdzeniem):

| Element | Atrybuty |
| --- | --- |
| `#agentCard` | `data-per-run`, `data-monthly`, `data-eligible`, `data-annual`, `data-low`, `data-high`, `data-high-eligible` (false, gdy górna granica nie mieści się w oknie kontekstu modelu; wtedy pod widełkami pojawia się ostrzeżenie `#rangeWarn`) |
| `#costBreakdown` | `data-input`, `data-output`, `data-retries`, `data-tools`, `data-platform` |
| `#stepTable` | `data-steps` (liczba kroków), `data-sum` (koszt LLM na uruchomienie bez ponowień, 6 miejsc) |
| `#modelTable` | `data-cheapest`, `data-current`; wiersze `data-model`, `data-eligible`, `data-monthly`, wybrany ma `aria-current="true"` |
| `#scaleTable` | `data-rows`; wiersze `data-runs`, `data-monthly`, `data-share` |
| `#budgetLine` | `data-runs` (pusty, gdy ukryty) |

Gdy model jest niedostępny, podział, tabela kroków, skala, zakres i budżet są
ukryte; tabela modeli zostaje, żeby można było wybrać działający model.

Zastrzeżenia: liczba kroków i tokenów mocno zależy od konkretnego agenta –
wartości domyślne są ilustracyjne.

### Pliki w `sub/`

| Plik | Zawartość |
| --- | --- |
| `sub/core.js` | czysty rdzeń bez DOM: ceny modeli, plany miejsc (`SEAT_PLANS`), schematy pól, `computeSeatResults`, `computeAgentResults`, `agentRange`, `agentModelTable`, `agentScale`, `agentBudgetRuns` |
| `sub/ui.js` | wspólna warstwa interfejsu: słownik PL/EN, nawigacja, panel ustawień, kontrakt DOM |
| `sub/seats.js` | logika strony `seats.html` |
| `sub/agent.js` | logika strony `agent.html` |
| `sub/pay.js` | treść i przykładowe ceny strony `jak-placimy.html` |
| `sub/sub.css` | wspólne style stron pomocniczych (tokeny w `:root`) |
| `sub/prices.js` | czysta logika aktualizacji cen z OpenRouter (`PriceSync`), używana też przez `scripts/update-prices.mjs` |
| `sub/prices-ui.js` | panel „Ceny modeli” (`PriceUI`) na wszystkich trzech stronach, także w `index.html` |
| `sub/prices.css` | style panelu, tylko tokeny z `:root` |

## Małe wdrożenie: Dell GB10

Trzecia ścieżka liczy się tym samym modelem co własny serwer (amortyzacja
zakupu + prąd + stała obsługa; na wykresie kolejny zakup co okres wymiany).
Domyślne parametry są edytowalne w panelu ustawień:

| Parametr | Domyślnie | Uwaga |
| --- | --- | --- |
| `smallCapex` | 35 000 PLN | cena pakietu Dell GB10 z konfiguracją |
| `smallAmort` / `smallReplace` | 36 mies. | amortyzacja i wymiana rozliczane osobno |
| `smallOps` | 0 PLN / mies. | utrzymanie sprzętu nie jest liczone (wsparcie jest w kontrakcie wsparcia oprogramowania) |
| `smallPower` | 240 W | pobór stacji GB10, pełna moc 24/7 jako górna granica |
| `smallPrefill` / `smallDecode` | 3 000 / 250 tok/s | ilustracyjne; pamięć ~273 GB/s ogranicza generowanie |

Parametry oprogramowania (sekcja „Oprogramowanie RAG”):
`softApi` 5 000, `softCloud` 5 000 PLN / mies., `softLicense` 150 000 PLN,
`softSupport` 20 000 PLN / rok, `softAmort` 36 mies. Przy API doliczana jest
stała infrastruktura `apiOps` (domyślnie 1 000 PLN / mies.: hosting aplikacji,
baza wektorowa, sieć); kwoty w tabeli modeli zawierają SaaS i tę
infrastrukturę. Koszty obsługi sprzętu (`cloudOps`, `ownOps`, `smallOps`) domyślnie
wynoszą 0.

Opcja jest przeznaczona dla małych wdrożeń: do **100 użytkowników** włącznie
(`smallMaxUsers` = 100) GB10 bierze udział w porównaniu; od 101 karta, pasek
w podsumowaniu i podpis pod wykresem oznaczają GB10 jako „Niedostępne” (karta
zostaje, bez kwoty, z linkiem do zmiany liczby użytkowników). Poniżej limitu, gdy szczyt przekracza zadany limit wykorzystania,
kalkulator dolicza kolejne sztuki GB10. Wartości przepustowości trzeba
zmierzyć na własnym modelu przed decyzją.

Od **50 użytkowników** (`smallRecommendFrom`, edytowalne), gdy GB10 jest
najtańszy, karta GB10 zachowuje etykietę „Najtańsze”, a kolejna najtańsza
opcja dostaje etykietę „Rekomendowane” (`data-recommended` na karcie i
`#app[data-recommended]`). Poniżej progu, albo gdy GB10 nie wygrywa,
rekomendacja nie jest pokazywana.

## Dobór sprzętu do liczby użytkowników

W ustawieniach zaawansowanych parametr `maxUtilization` ustala maksymalne
wykorzystanie sprzętu (1–100%, domyślnie **80%**). Domyślnie zostaje więc
co najmniej 20% rezerwy obliczeniowej przy szacowanym szczycie. Kalkulator
sumuje obciążenie wejścia i wyjścia, dzieli je przez limit wykorzystania
i zaokrągla w górę do pełnych jednostek. Przy zerowym ruchu pozostaje jedna
jednostka, z jej normalnymi kosztami.

Jednostka oznacza kompletną konfigurację: instancję GPU w chmurze, własny
serwer albo stację GB10. Cena, moc i przepustowość w ustawieniach dotyczą
jednej takiej jednostki. Kolejne jednostki zwiększają koszt najmu albo
zakupu, amortyzacji, energii i wymiany sprzętu; stałe koszty obsługi oraz
oprogramowania nie są mnożone. Zmiana samego opisu GPU nie zmienia parametrów.

Karty pokazują liczbę jednostek, wykorzystanie w szczycie, limit oraz zapas
użytkowników; szacowana liczba obsługiwanych użytkowników i zastrzeżenia są pod
przyciskiem **Szczegóły**. Pojemność dotyczy
bieżącego profilu na osobę (zapytania, kontekst, odpowiedź, język, myślenie,
godziny i szczyt), **nie liczby jednoczesnych sesji**. Przy braku obciążenia
tokenami pojemność z przepustowości nie jest wyznaczana. Limit wdrożenia GB10
pozostaje niezależny i obowiązuje także wtedy.

Przykłady przy pozostałych ustawieniach domyślnych:

| Użytkownicy | Chmura GPU | Własny serwer | GB10 |
| --- | --- | --- | --- |
| 20 | 1 instancja | 1 serwer | 1 stacja |
| 50 | 1 instancja | 1 serwer | 1 stacja |
| 100 | 1 instancja | 1 serwer | 2 stacje |
| 101 | 1 instancja | 1 serwer | niedostępne |
| 400 | 2 instancje | 2 serwery | niedostępne |

Przy 400 użytkownikach dwie instancje chmurowe obsługują szacunkowo do
740 osób, czyli zostaje miejsce na 340 dodatkowych użytkowników o tym samym
profilu. Ustawienie limitu 100% wyłącza rezerwę i przywraca wcześniejszy
model doboru liczby jednostek. To nadal szacunek: aplikacja nie weryfikuje
VRAM, dopasowania modelu do sprzętu ani opóźnień. Przed zakupem lub najmem
potrzebny jest test obciążeniowy własnej konfiguracji.

## Scenariusze i cennik

- **Autozapis w przeglądarce:** bieżący scenariusz i zaimportowany cennik CSV zapisują się automatycznie w `localStorage` przeglądarki (klucz `edulab-aicalc-scenario-v3`; strony pomocnicze używają `edulab-aicalc-seats-v1` i `edulab-aicalc-agent-v1`). Zapisany scenariusz jest odczytywany przy kolejnym starcie.
  Język PL/EN jest zapisywany niezależnie (`edulab-token-cost-lang`) i ma pierwszeństwo przed językiem zapisanym w scenariuszu, a parametr `?lang=pl` lub `?lang=en` w adresie URL ma pierwszeństwo przed zapisem lokalnym na wszystkich czterech stronach.
- **Linki do scenariusza (`Kopiuj link`):** przycisk **Kopiuj link** w nagłówku `index.html`, `seats.html` i `agent.html` zapisuje w adresie URL parametry różniące się od domyślnych (np. `?users=100&softwareOn=0`) i kopiuje gotowy link do schowka. Parametry z URL są walidowane przed zastosowaniem; błędne lub nieznane klucze są pomijane. Wartości, których nie ma w linku, są domyślne, a nie zapisane w przeglądarce odbiorcy, więc obie strony widzą te same liczby (cennik CSV i kurs domyślny nie są częścią linku). Po pierwszej zmianie ustawień parametry znikają z adresu i dalej obowiązuje autozapis.
- **Resetuj (`Alt+R`):** przywraca domyślne ustawienia kalkulatora i zapisuje reset (gdy ustawienia były zmienione, prosi o potwierdzenie). W `index.html` zaimportowany cennik CSV pozostaje zachowany.
- **Cennik wbudowany** to osobny reset CSV w `index.html`: przywraca listę modeli dostarczoną z aplikacją i od razu zapisuje zmianę w przeglądarce.

## Aktualizacja cen

Ceny pochodzą od twórcy modelu (np. DeepSeek, OpenAI, Anthropic), pobrane przez
OpenRouter. Publiczna lista modeli (`GET https://openrouter.ai/api/v1/models`,
bez klucza API) służy tylko do znalezienia modeli. Cenę, okno kontekstu i limit
odpowiedzi daje lista endpointów modelu
(`GET https://openrouter.ai/api/v1/models/{id}/endpoints`), z której brany jest
wyłącznie endpoint twórcy, czyli ten, którego `tag` jest dokładnie tagiem
twórcy (`PriceSync.CREATOR_TAG`):

| Dostawca w id | Tag twórcy |
|---|---|
| `openai/` | `openai` |
| `anthropic/` | `anthropic` |
| `deepseek/` | `deepseek` |
| `qwen/` | `alibaba` |
| `google/` | `google-ai-studio` |

Warianty tagu to inne taryfy i nie są brane pod uwagę (`openai/flex` to połowa
ceny, `openai/fast` podwójna, `google-ai-studio/flex`, `/priority`,
`google-vertex*`). Cena z listy modeli bywa ceną innego hosta: DeepSeek V4 Pro
0813 ma tam 0,1165 / 4,66 USD (host Wafer), a DeepSeek liczy 1,32 / 3,96 USD.

- **Co się aktualizuje:** cena wejścia i wyjścia za 1 mln tokenów, okno
  kontekstu i limit odpowiedzi. **Co się nie aktualizuje:** ceny dla długiego
  kontekstu (`tier_*`) i ceny poza szczytem (`offpeak_*`). Jeśli zmienia się
  cena modelu z progiem długiego kontekstu, zmiana dostaje uwagę „ceny dla
  długiego kontekstu nie są aktualizowane”.
- **Zatwierdzanie:** nic nie zmienia się samo, każda zmiana jest pokazana jako
  „było → jest”. Zmiana o więcej niż 30% (ceny, okna kontekstu albo limitu
  wyjścia) jest oznaczona „duża zmiana, sprawdź u dostawcy”; gdy dotyczy ceny,
  oznaczone są wszystkie zmiany tego modelu. Przy cenach twórcy to zabezpieczenie
  powinno działać rzadko. Oznaczone zmiany są domyślnie odznaczone, a skrypt
  z `--write` ich nie zapisuje (chyba że z `--include-big`).
- **Mapowanie** modeli jest jawne: kolumna `openrouter_id` w CSV i pole
  `openrouter` w `SubCore.MODELS`. Model bez mapowania nie jest porównywany.
  Model, którego nie ma już na liście, trafia do „Brak w OpenRouter”. Model,
  który jest na liście, ale nie ma endpointu twórcy (albo jego zapytanie się nie
  udało), trafia do „Brak ceny twórcy w OpenRouter” i zachowuje dotychczasowe
  wartości; nie ma zastępowania ceną z listy ani ceną innego hosta.
- **Nowe modele** są pokazane od najnowszego, najwyżej 15, i domyślnie nie są
  zaznaczone. Kandydaci: OpenAI tylko z poziomami `luna`, `terra`, `sol`;
  Anthropic; DeepSeek bez wersji eksperymentalnych (`-exp`, `vision`,
  `experimental`) i bez bliźniaków modelu z listy (id zmapowanego modelu bez
  końcowego `-<cyfry>`); Google tylko `google/gemini-<wersja>-flash`. Qwen nie
  ma kandydatów. Wszędzie pomijane są `:batch`, aliasy `~`, `-pro`, `-image`,
  `-vl-`, `guard`, `preview`. Z każdej linii modelu (np. OpenAI Sol, Claude Opus,
  Gemini Flash) zostaje tylko najnowsza wersja, a wersja starsza od modelu z tej
  linii, który już jest na liście, nie jest kandydatem. Claude przed 4.7 dostaje
  rodzinę `claude`, od 4.7 `claudeNew`. Kandydat bez endpointu twórcy jest pomijany; jego
  ceny pochodzą z endpointu twórcy, a źródło to
  `https://openrouter.ai/<id>/providers`. Dodany model ma klasę `standard`, zachowuje `alwaysThinks: true` dla linii zawsze używających rozumowania (`Fable`, `Astra`, `Reasoner`), nie
  ma progów ani cen poza szczytem, a w uwadze: „Cena twórcy modelu
  (z OpenRouter).” (ta sama uwaga trafia do zaktualizowanych modeli).
- **Gemini:** Gemini 3.8 Flash jest modelem wbudowanym (0,75 / 3,75 USD, cena
  promocyjna Google AI Studio do 31.12.2026, od 1.01.2027 1,50 / 7,50 USD). Współczynnik tokenizera `gemini` zmierzono 2026-11-06:
  `countTokens` Gemini 3.8 Flash i `o200k` OpenAI na tych samych tekstach PL/EN z
  interfejsu (977 / 1159 słów), przeskalowane do współczynników OpenAI: 2,24
  (PL) i 1,46 (EN). Kandydat z rodziny bez współczynnika tokenizera jest
  pokazany z uwagą „Brak współczynnika tokenizera tej rodziny – dodanie po
  pomiarze” i nie da się go dodać.

### W przeglądarce

Przycisk **Ceny modeli** pod wyborem modelu w `index.html`, `seats.html` i `agent.html`
(a w `index.html` także **Aktualizuj z OpenRouter** w sekcji „Cennik modeli”)
otwiera panel. „Pobierz aktualne ceny i kurs” pobiera listę, a potem endpointy zmapowanych
modeli i kandydatów (najwyżej 4 zapytania naraz, każde z limitem 10 s, całość
z limitem 15 s; status pokazuje licznik „Pobieranie cen twórców: 7/25”),
a równolegle kurs USD/PLN z NBP (niżej). Panel pokazuje zmiany
z polami wyboru (duże zmiany i nowe modele są odznaczone), a „Zastosuj
zaznaczone” przelicza stronę. Zatwierdzone zmiany są zapisane tylko w tej
przeglądarce (`localStorage`, klucz `edulab-aicalc-prices-v1`) i działają na
wszystkich trzech stronach, także na zaimportowanym cenniku CSV i w zapisanym
scenariuszu. **Przywróć ceny wbudowane** usuwa ten zapis; w `index.html` wczytuje
też cennik wbudowany. Uszkodzony lub starszy zapis jest pomijany i usuwany.
Pobieranie wymaga sieci; bez niej panel pokazuje „Nie udało się pobrać cen
z OpenRouter ani kursu z NBP. Spróbuj później.” i niczego nie zmienia.

**Kurs USD/PLN.** To samo kliknięcie pobiera kurs średni dolara z NBP (tabela A,
`https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json`, bez klucza;
NBP publikuje tabelę w dni robocze, więc w weekend kurs jest piątkowy). Sekcja
„Kurs USD/PLN” pokazuje „było → jest”, datę i numer tabeli; kurs jest zaznaczony,
chyba że różni się o ponad 30%. „Zastosuj zaznaczone” wpisuje go w pole kursu
tej strony razem z cenami. Zatwierdzony kurs trafia też na pozostałe strony:
`index.html`, `seats.html` i `agent.html` przejmują go raz, przy najbliższym
otwarciu (klucz `edulab-aicalc-fx-seen-<strona>`), a „Jak płacimy” używa go
zawsze. Pole kursu zostaje edytowalne: wartość wpisana ręcznie po zastosowaniu
nie jest nadpisywana, a przycisk przywracania („Przywróć ceny i kurs wbudowane”)
cofa kurs do wbudowanego tylko wtedy, gdy pole wciąż zawiera kurs z NBP.
Oba źródła są niezależne: gdy nie odpowie OpenRouter, można zastosować sam kurs;
gdy nie odpowie NBP, panel aktualizuje ceny i pisze „Nie udało się pobrać kursu
z NBP. Kurs zostaje bez zmian”. Kurs ma do czterech miejsc po przecinku, tak jak
w tabeli NBP.

Gdy nie uda się pobrać samej listy, panel pokazuje ten sam komunikat; nieudane
zapytanie o endpointy jednego modelu przenosi tylko ten model do „Brak ceny
twórcy w OpenRouter”.

Kontrakt DOM: `#pricePanel[data-state="idle|loading|ready|error|applied"]`
z `data-changes`, `data-new`, `data-missing`, `data-no-creator`,
`data-progress` („gotowe/wszystkie”), `data-fx="changed|same|failed"`
(kurs po pobraniu), `data-prices-failed="true|false"`, wiersze kandydatów
z `data-can-add`, wiersz kursu `#priceFx tr[data-fx-row]`
oraz `body[data-prices="builtin|openrouter"]`. Testy podają własną listę
parametrem `?pricesUrl=` (tylko względna ścieżka z tego samego źródła);
endpointy są wtedy czytane z `<katalog listy>/endpoints/<id z / jako __>.json`,
a kurs z `<katalog listy>/nbp-usd.json`.

Skrypt i cotygodniowy PR (niżej) aktualizują tylko ceny modeli; wbudowany kurs
(4,1325) zmienia się ręcznie w `DEFAULTS` w `index.html` i w `SHARED_FIELDS`
w `sub/core.js`, bo zależą od niego oczekiwane wartości w testach.

### Skrypt i cotygodniowy PR

```bash
node scripts/update-prices.mjs                        # podgląd: tabela zmian, brakujące i nowe modele
node scripts/update-prices.mjs --write                # zapis wszystkich zmian poza „dużymi”
node scripts/update-prices.mjs --write --include-big  # także duże zmiany
node scripts/update-prices.mjs --only deepseek-flash,claude-opus-5-5
node scripts/update-prices.mjs --fixture tests/fixtures/openrouter-models.json \
  --endpoints-dir tests/fixtures/endpoints              # dane z plików (testy)
```

Bez `--endpoints-dir` przy `--fixture` endpointy są czytane z katalogu
`endpoints/` obok pliku listy. Raport ma sekcje „Zmiany cen”, „Brak
w OpenRouter”, „Brak ceny twórcy w OpenRouter” i „Nowe modele (do decyzji)”.

`--write` zmienia te same wartości w `#csvData` w `index.html` i w `MODELS`
w `sub/core.js`, zachowując format i kolejność kolumn, ustawia `checked_at` na
dzisiejszą datę i sprawdza zgodność obu plików przed zapisem. Nowych modeli
nie dodaje, tylko je wypisuje. Po zapisie uruchom testy z sekcji „Weryfikacja”.

Workflow `.github/workflows/update-prices.yml` uruchamia skrypt w poniedziałki
o 06:00 UTC (i ręcznie), uruchamia testy i jeśli coś się zmieniło, otwiera PR
z gałęzi `bot/price-update-<data>`; opis PR to raport skryptu z pozycjami „do
decyzji”. Gdy w danym tygodniu są wyłącznie pozycje „do decyzji” (zmiany `>30%`, brakujące modele albo kandydaci nowych modeli, bez automatycznego zapisu w plikach), workflow otwiera lub aktualizuje zgłoszenie (Issue) „Ceny modeli z OpenRouter – zmiany do decyzji”. Nic nie trafia bezpośrednio do gałęzi głównej. Wymaga włączenia
w ustawieniach repozytorium: *Settings → Actions → General → Allow GitHub
Actions to create and approve pull requests*.

## Układ interfejsu

Na dużym ekranie ustawienia są zebrane w niezależnie przewijanym panelu po
lewej stronie. Panel obejmuje obciążenie (widoczne są trzy scenariusze,
szczegóły zwinięte), oprogramowanie RAG, model API, chmurę GPU,
Dell GB10, własny serwer,
ustawienia zaawansowane oraz operacje scenariusza. Po prawej stronie pozostają
wyniki, wykresy i porównanie modeli, więc zmiana parametrów nie wypycha
wyników poza ekran.

Wyniki zaczynają się od werdyktu i czterech kart z kwotami miesięcznymi; przy
1366×768 wszystkie cztery ceny widać bez przewijania (od 1280 px karty stoją w
jednym rzędzie). Przycisk **Szczegóły** rozwija rozbicie kosztów i pozostałe dane
o pojemności. Pod kartami są tokeny na zapytanie, liczba zapytań, przycisk
**Założenia i źródła** i słowniczek.

Wykres „Koszt narastająco w czasie” zaczyna się od zdania, która opcja kosztuje
łącznie najmniej na koniec horyzontu (jej linia jest grubsza). Linie są podpisane
na końcach, a kropki oznaczają miesiąc, od którego jedna opcja zaczyna wychodzić
taniej niż druga; pełna lista jest pod wykresem, liczby pod **Pokaż dane**.

Tytuł kalkulatora stoi w nagłówku obok logo (poniżej 1341 px w `index.html` i
1301 px na stronach pomocniczych stronę nazywa zaznaczona pozycja nawigacji, a
tytuł zostaje dla czytników ekranu). W nagłówku są tylko działania dotyczące całej
strony: nawigacja, Resetuj, Kopiuj link i język. W `seats.html` długość rozmowy i
parametry serwera GB10 są zwinięte, a podpis pokazuje ich wartości; sekcja z
błędnym polem nie daje się zwinąć. Żaden tekst nie jest mniejszy niż 14 px.

Skróty klawiszowe: `L` język, `Alt+R` reset, a w `index.html` także `1`–`3`
scenariusze, `A` założenia i `↑`/`↓` na liście modeli.

Na ekranach o szerokości do 768 px panel staje się wysuwanym panelem ustawień.
Otwiera go przycisk **Ustawienia**; można go zamknąć przyciskiem w nagłówku,
kliknięciem tła albo klawiszem `Escape`. Stan panelu nie zmienia obliczeń i nie
jest zapisywany w scenariuszu.

Import cennika zastępuje całą listę modeli. Plik może mieć najwyżej **100
modeli** i **1 MiB**. Nie zapisujemy kluczy API ani danych poza przeglądarką.

### Schemat CSV modeli

Wzór dostępny w aplikacji przyciskiem „Pobierz wzór CSV” używa kodowania UTF-8,
przecinka jako separatora oraz standardowego cudzysłowu CSV (`"`); przecinki i
nowe linie w polu należy ująć w cudzysłowy. Nagłówek ma następujące kolumny:

```text
nazwa,cena_wejscie_per_1M_USD,cena_wyjscie_per_1M_USD,okno_kontekstu,klasa,uwaga,id,family,max_output,always_thinks,tier_above,tier_input,tier_output,offpeak_input,offpeak_output,checked_at,source,openrouter_id
```

| Kolumna | Znaczenie |
| --- | --- |
| `nazwa` | nazwa wyświetlana modelu |
| `cena_wejscie_per_1M_USD` | cena w USD za 1 mln tokenów wejściowych |
| `cena_wyjscie_per_1M_USD` | cena w USD za 1 mln tokenów wyjściowych |
| `okno_kontekstu` | maksymalne okno kontekstu w tokenach |
| `klasa` | umowna klasa porównania, np. `mini`, `standard`, `frontier` |
| `uwaga` | notatka, założenia i źródła dla człowieka |
| `id` | stabilny, unikalny identyfikator modelu |
| `family` | rodzina współczynnika tokenów, np. `openai`, `claude`, `claudeNew`, `deepseek`, `qwen`, `gemini` |
| `max_output` | limit tokenów wyjściowych modelu |
| `always_thinks` | czy model zawsze używa rozumowania (`true`/`false`) |
| `tier_above` | próg długiego kontekstu w tokenach; puste, jeśli nie dotyczy |
| `tier_input` | cena wejścia powyżej progu; puste, jeśli nie dotyczy |
| `tier_output` | cena wyjścia powyżej progu; puste, jeśli nie dotyczy |
| `offpeak_input` | cena wejścia poza szczytem; puste, jeśli nie dotyczy |
| `offpeak_output` | cena wyjścia poza szczytem; puste, jeśli nie dotyczy |
| `checked_at` | data sprawdzenia ceny, `YYYY-MM-DD` |
| `source` | URL źródła ceny lub dokumentacji |
| `openrouter_id` | opcjonalna: id modelu w OpenRouter do aktualizacji cen; CSV bez tej kolumny też się wczytuje |

Pierwszy wiersz musi być nagłówkiem. Wartości cen, limitów i progów muszą być
liczbami nieujemnymi, nie większymi niż 1 miliard; limity i progi muszą być
dodatnimi liczbami całkowitymi. `id`, `family` i `always_thinks` opisują metadane używane
przez kalkulator; nie należy zastępować ich nazwą wyświetlaną. Puste pola
opcjonalnych stawek oznaczają brak danej taryfy.

## Założenia, które trzeba sprawdzić przed decyzją

- Ceny modeli były sprawdzone **2026-12-12** w endpointach twórców w OpenRouter
  (OpenAI, Anthropic, Google) i w cenniku DeepSeek (w weekend OpenRouter podaje
  jego stawkę poza szczytem, czyli połowę ceny standardowej). Lista wbudowana
  ma 11 modeli: OpenAI GPT-6 Luna, GPT-6.1 Terra, GPT-6.1 Sol, GPT-6 Astra;
  Anthropic Claude Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.1; DeepSeek V4.1
  Flash, V4 Pro 0813; Google Gemini 3.8 Flash. Próg długiego kontekstu ma tylko
  Claude Haiku 5.5 (powyżej 100 000 tokenów promptu 0,50 / 2,50 USD). Ceny są
  migawką, więc przed decyzją zakupową trzeba sprawdzić aktualne cenniki
  dostawców.
- Zapisany scenariusz na cenniku wbudowanym otwiera się na dzisiejszym cenniku
  wbudowanym; model, którego już nie ma na liście, zastępuje model domyślny (tak
  samo na `seats.html` i `agent.html`). Zaimportowany cennik zostaje taki, jak
  był zapisany.
- Współczynniki tokenów są **ilustracyjne**. Przeliczają przykładowe obciążenie
  między rodzinami modeli i nie są wywołaniem ani obietnicą zgodności z
  rzeczywistym tokenizerem.
- Przepustowość GPU to wartości wejściowe do modelu obliczeniowego. Wydajność
  sprzętu nie została tu zweryfikowana jako pojemność produkcyjna; nie jest to
  test obciążeniowy, SLA ani gwarancja liczby jednoczesnych użytkowników.
- Domyślne `cloudPrice = 10 000 PLN/mies.` oznacza **sam GPU w chmurze**.
  `cloudOps = 0 PLN/mies.` jest osobnym placeholderem na stałą obsługę chmury,
  a nie potwierdzoną ceną operatora.
- `kwh = 1 PLN/kWh` to przyjęte założenie ceny energii **netto**.
- `ownReplace = 36 miesięcy` (wymiana sprzętu) jest niezależne od
  `ownAmort = 36 miesięcy` (amortyzacja zakupu). Obie wartości można zmienić
  osobno; to samo dotyczy `smallReplace` i `smallAmort` dla Dell GB10.
- `ownOps`, `smallOps` i `cloudOps` domyślnie wynoszą 0: utrzymanie sprzętu nie
  jest liczone, dopóki nie wpiszesz własnej kwoty.
- Odpowiedź o zwrocie zakupu podaje **pierwsze** przecięcie kosztów gotówkowych. Pierwszy próg
  przewagi nie jest stałym ani wiecznym progiem opłacalności: po zmianie
  obciążenia, taryfy lub liczby GPU porównanie może się odwrócić ponownie.

## Weryfikacja

Regresja obliczeń, scenariuszy i stron pomocniczych nie wymaga zależności
(te same polecenia uruchamia CI):

```bash
node tests/core.test.cjs
node tests/scenario.test.cjs
node tests/layout.test.cjs
python3 tests/browser-smoke.py
node tests/sub-core.test.cjs
node tests/sub-sync.test.cjs
node tests/prices.test.cjs
node tests/update-prices.test.cjs
python3 tests/sub-smoke.py
```

Co sprawdzają:

- `core.test.cjs` – obliczenia, CSV i regresje kosztów,
- `scenario.test.cjs` – zapis i odczyt scenariusza oraz odrzucanie błędnych
  danych,
- `layout.test.cjs` – układ panelu ustawień, nagłówka (w tym nawigacji do
  stron pomocniczych),
- `browser-smoke.py` – lokalny serwer na losowym porcie i świeży profil
  Google Chrome/Chromium; tryb `?verify=1` przez `http://` i `file://`
  (kontrakt DOM w każdym przebiegu, w tym testy pojemności
  i dane czterech kart: `data-small-monthly`, `data-small-units`,
  `data-small-eligible`, `data-break-even-small-users`,
  `data-payback-small-vs-cloud`, `data-api-software`, `data-own-software`;
  każda karta publikuje `data-software` i `data-infra`) oraz nagłówek przy 360 i 320 px (nic nie jest ucięte, nagłówek
  nie zachodzi na wyniki, strona nie przewija się w bok),
- `sub-core.test.cjs` – rdzeń stron pomocniczych: walidacja pól, wzory
  subskrypcji, API i agenta,
- `sub-sync.test.cjs` – zgodność cen modeli i współczynników tokenów z
  `index.html`,
- `prices.test.cjs` – logika aktualizacji cen na przyciętej, prawdziwej liście
  OpenRouter (`tests/fixtures/openrouter-models.json`): zaokrąglenia, pomijanie
  `:batch` i `~`, mapowanie, flagi, nowe modele, zapis w przeglądarce,
- `update-prices.test.cjs` – `scripts/update-prices.mjs --write` na tymczasowej
  kopii plików: zgodność CSV i `core.js`, pomijanie dużych zmian, drugi przebieg
  bez zmian,
- `sub-smoke.py` – przeglądarkowy test `seats.html`, `agent.html` i `jak-placimy.html` przez `http://` (desktop i mobile) oraz `file://`: kontrakt DOM,
  przepływy użytkownika i stan po zmianie ustawień; na stronie agenta także
  przycisk „Wybierz”, przełącznik kontekstu i brak przewijania w bok przy
  szerokości 360 i 320 px; panel „Ceny modeli” (stany, zastosowanie,
  przywrócenie, zapis po przeładowaniu, błąd pobierania). `browser-smoke.py`
  sprawdza ten sam panel w `index.html`.

Jeśli przeglądarka nie jest zainstalowana, testy przeglądarkowe kończą się
czytelnym komunikatem z instrukcją instalacji. Skrypty niczego nie instalują.

## English quick note

`aicalc` is a dependency-free, single-file educational estimator for RAG
inference costs across model API (plus PLN 1,000 per month of fixed
infrastructure), cloud GPU, a small Dell Pro Max GB10 deployment priced at
PLN 35,000 (available up to 100 users, sized with an 80% utilization ceiling), and own-server options, plus a
RAG software layer (SaaS 5,000 PLN per month with API/cloud;
a 150,000 PLN licence with a 20,000 PLN yearly support contract on hardware).
It is an estimate, not a quote or a capacity guarantee. Open `index.html` directly or
serve the directory with Python. Prices were checked on 12 Dec 2026 at the model
creators' own endpoints and pricing pages (default models: GPT-6.1 Terra for RAG,
GPT-6.1 Sol for seats and the agent); token
factors are illustrative and hardware throughput is not production-verified.
On desktop, editable inputs live in a left settings sidebar; on small screens,
use the Settings button and close it with the close control, backdrop, or
`Escape`.

Two companion pages share the same header navigation, PL/EN toggle and
no-build setup: `seats.html` (seat subscriptions vs API vs local hardware;
seat prices verified 2026-11-05: ChatGPT Business 25 USD, Microsoft 365 Copilot
25.2 USD, Claude Team 25 USD per seat per month), and `agent.html` (agent cost per
run, per month and per year, with a typical range, a monthly split into input,
output, retries, tools and platform, a per-step table, the same agent on every
model, cost at 100 to 100 000 runs and how many runs fit a monthly budget; by
default the context grows with every step because the agent rereads the
history and tool results, and a "flat" mode keeps every step's input fixed). On the seats page the break-even against the API
is one of three kinds: `from` a number of chats, `always` or `never`. All figures are estimates in net
PLN; no page prices people's working time and none calculates a return on
investment; GB10 throughput is not checked on the seats
page. Model prices can be refreshed from the public OpenRouter model list
(no API key): in the browser through the "Ceny modeli" / "Aktualizuj z
OpenRouter" panel, where every change is shown old → new and must be approved
(stored per browser under `edulab-aicalc-prices-v1`, removable with "Przywróć
ceny wbudowane"; the same fetch reads the USD/PLN average rate from the NBP
API, table A, and applying it sets the rate field on every page), or in the repo with `node scripts/update-prices.mjs [--write]`
and a weekly workflow that opens a PR (enable "Allow GitHub Actions to create
and approve pull requests"). OpenRouter may list a third-party host's price,
so changes above 30% (price, context or max output) are flagged and not applied by default, and a big price change flags every change of that model (when only flagged/new/missing items appear, the weekly workflow opens or updates a review issue); long-context and
off-peak prices are never updated. Live at <https://koszty-ai.warsztaty-ai.com/> (`seats.html`, `agent.html`, `jak-placimy.html`). Run all nine checks listed under
"Weryfikacja"; CI runs the same commands.
