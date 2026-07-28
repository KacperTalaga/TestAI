#!/usr/bin/env python3
"""
Test Drafter — generuje szkice testów jednostkowych (pytest) do zmienionego
kodu w PR i publikuje je jako komentarz.

Filozofia:
  - Dotyka TYLKO nowego/zmienionego kodu (diff), nie całego legacy.
  - Wynik to SZKIC do review, nie gotowiec. Nic nie commituje, nie blokuje merge'a.
  - Endpoint modelu jest jedną zmienną (MODEL_ENDPOINT) — w firmie podmieniasz
    na wewnętrznego agenta bez zmiany reszty logiki.

Zależności: tylko biblioteka standardowa (urllib) — nic nie instalujemy.
"""
import json
import os
import sys
import urllib.request
import urllib.error

DIFF_PATH = "pr.diff"
MAX_DIFF_CHARS = 30000  # ochrona przed gigantycznym diffem / kosztami tokenów

SYSTEM_PROMPT = (
    "Jesteś asystentem, który pisze SZKICE testów jednostkowych w pytest "
    "dla kodu Django (kod domenowy po polsku, konwencja snake_case). "
    "Dostajesz diff pull requesta. Twoje zadanie: dla NOWEJ lub ZMIENIONEJ "
    "logiki zaproponuj testy pokrywające happy path, przypadki brzegowe oraz "
    "ścieżki wyjątków (pytest.raises). Kieruj się INTENCJĄ metody (nazwa, "
    "sygnatura, reguły domenowe), a nie tylko tym, co robi aktualny kod — "
    "jeśli widzisz, że kod może być błędny, napisz test sprawdzający poprawne "
    "zachowanie i zaznacz to komentarzem # UWAGA. "
    "Testy bazy danych oznaczaj @pytest.mark.django_db. Porównania Decimal rób "
    "precyzyjnie. Zwróć TYLKO blok kodu Pythona ze szkicem testów plus krótkie "
    "komentarze — bez zbędnego wstępu."
)


def wczytaj_diff() -> str:
    if not os.path.exists(DIFF_PATH):
        return ""
    with open(DIFF_PATH, encoding="utf-8") as f:
        diff = f.read().strip()
    return diff[:MAX_DIFF_CHARS]


def zawolaj_model(diff: str) -> str:
    endpoint = os.environ["MODEL_ENDPOINT"]
    model = os.environ.get("MODEL_NAME", "openai/gpt-4o-mini")
    token = os.environ["GITHUB_TOKEN"]

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Diff pull requesta:\n\n```diff\n{diff}\n```"},
        ],
        "temperature": 0.2,
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def wrzuc_komentarz(tresc: str) -> None:
    repo = os.environ["REPO"]
    pr = os.environ["PR_NUMBER"]
    token = os.environ["GITHUB_TOKEN"]
    url = f"https://api.github.com/repos/{repo}/issues/{pr}/comments"

    req = urllib.request.Request(
        url,
        data=json.dumps({"body": tresc}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status not in (200, 201):
            print(f"Nie udało się wrzucić komentarza: HTTP {resp.status}", file=sys.stderr)


def main() -> int:
    diff = wczytaj_diff()
    if not diff:
        print("Brak zmian w kodzie produkcyjnym — nie draftuję testów.")
        return 0

    try:
        szkic = zawolaj_model(diff)
    except urllib.error.HTTPError as e:
        print(f"Błąd modelu: HTTP {e.code} — {e.read().decode('utf-8')[:500]}", file=sys.stderr)
        return 0  # celowo nie wywalamy CI — to ma nie blokować
    except Exception as e:  # noqa: BLE001
        print(f"Błąd modelu: {e}", file=sys.stderr)
        return 0

    komentarz = (
        "## 🧪 Szkic testów (Test Drafter)\n\n"
        "Automatyczna **propozycja** testów do zmienionego kodu w tym PR. "
        "To szkic do przejrzenia — nic nie jest commitowane ani wymagane. "
        "Skopiuj to, co uznasz za sensowne, i zweryfikuj, czy test sprawdza "
        "*właściwe* zachowanie.\n\n"
        f"{szkic}\n\n"
        "---\n"
        "<sub>Wygenerowano automatycznie. Model może się mylić — traktuj jako punkt wyjścia.</sub>"
    )
    try:
        wrzuc_komentarz(komentarz)
    except urllib.error.HTTPError as e:
        print(
            f"Nie udało się wrzucić komentarza: HTTP {e.code} — "
            f"{e.read().decode('utf-8')[:500]}",
            file=sys.stderr,
        )
        print("--- Szkic (nieopublikowany) ---\n" + szkic)
        return 0  # celowo nie wywalamy CI — to ma nie blokować
    except Exception as e:  # noqa: BLE001
        print(f"Nie udało się wrzucić komentarza: {e}", file=sys.stderr)
        print("--- Szkic (nieopublikowany) ---\n" + szkic)
        return 0

    print("Szkic testów wrzucony jako komentarz w PR.")
    return 0


if __name__ == "__main__":
    sys.exit(main())