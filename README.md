# PyFlow

PyFlow to biblioteka do definiowania przepływów danych (workflow) jako grafu
zadań i zależności między nimi. Ta wersja (Laboratorium 1) obejmuje **model
zadań, walidację grafu (DAG) i deterministyczny plan wykonania**. Silnik, który
faktycznie uruchamia funkcje zadań, współbieżność i CLI powstaną w kolejnych
laboratoriach na tym samym API.

## Wymagania

- Python 3.11+
- Git, pytest (instalowany jako zależność `dev`)

## Instalacja

```bash
git clone https://github.com/samezdrovie/PyFlow.git
cd PyFlow

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -e ".[dev]"            # pakiet w trybie edytowalnym + pytest
```

Środowisko `.venv/` jest w `.gitignore` i nie trafia do repozytorium.

## Testy

```bash
python -m pytest
```

Testy sprawdzają publiczne zachowanie: pusty graf, pojedynczy węzeł, łańcuch,
zadania niezależne, duplikaty, brakujące zależności, zależność od samego siebie,
cykle, deterministyczność wyniku i poprawność warstw (także na losowych DAG-ach).

## Przykład

```python
from pyflow import Task, Workflow, execution_layers, topological_order


def extract(inputs, params):
    return [1, 2, 3, 4]


def clean_a(inputs, params):
    return [x for x in inputs["extract"] if x > params["min"]]


workflow = Workflow()
workflow.add_task(Task("extract", extract))
workflow.add_task(Task("clean_a", clean_a, frozenset({"extract"}), {"min": 1}))
workflow.add_task(Task("clean_b", clean_a, frozenset({"extract"}), {"min": 2}))
workflow.add_task(Task("report", lambda inputs, params: None, frozenset({"clean_a", "clean_b"})))

workflow.validate()                 # zgłasza WorkflowValidationError przy błędzie

print(topological_order(workflow))  # ['extract', 'clean_a', 'clean_b', 'report']
print(execution_layers(workflow))   # [['extract'], ['clean_a', 'clean_b'], ['report']]
```

Zadania z jednej warstwy nie zależą od siebie, więc przyszły silnik będzie mógł
uruchamiać je równolegle. W tej wersji funkcje zadań są tylko zapisane w
modelu - nic się jeszcze nie wykonuje.

Niepoprawna definicja kończy się czytelnym wyjątkiem:

```python
workflow = Workflow()
workflow.add_task(Task("a", extract, frozenset({"b"})))
workflow.add_task(Task("b", extract, frozenset({"a"})))
workflow.validate()
# WorkflowValidationError: Wykryto cykl zależności: a -> b -> a (każde zadanie zależy od następnego).
```

## API

| Element | Opis |
|---|---|
| `Task(name, function, dependencies=frozenset(), params={}, description="")` | Niezmienne zadanie. `function(inputs, params)` dostaje `inputs` (nazwa bezpośredniej zależności → jej wynik) i `params`. |
| `Workflow.add_task(task)` | Dodaje zadanie; duplikat nazwy to błąd. |
| `Workflow.validate()` | Wykrywa zależności od niezarejestrowanych zadań i cykle. |
| `Workflow.tasks` | Widok tylko do odczytu: nazwa → zadanie. |
| `topological_order(workflow)` | Lista nazw: każda dokładnie raz, zawsze po swoich zależnościach. |
| `execution_layers(workflow)` | Lista warstw (list nazw), w których zadania mogą działać równolegle. |
| `WorkflowValidationError` | Wyjątek niepoprawnej definicji (podklasa `ValueError`). |

Walidacja dotyczy też samego `Task`: pusta nazwa i zależność od samego siebie
są błędem. `dependencies` jest zamieniane na `frozenset`, a `params` jest
głęboko kopiowane i tylko do odczytu, więc późniejsza zmiana przekazanych
kolekcji nie modyfikuje definicji zadania.

## Wybór algorytmu i złożoność

Niech *V* to liczba zadań, a *E* liczba zależności (krawędzi).

**Sortowanie topologiczne i warstwy - algorytm Kahna.** Wybrałem Kahna, a nie
DFS, bo:

- nie używa rekursji, więc długie łańcuchy zależności nie przekraczają limitu
  rekursji Pythona;
- warstwy wykonania wynikają z niego naturalnie: kolejna warstwa to zadania,
  których ostatnia zależność została właśnie spełniona;
- łatwo wymusić stabilną kolejność. W `topological_order` zadania gotowe do
  uruchomienia trzymam w kopcu (`heapq`) i zawsze biorę alfabetycznie pierwsze,
  więc wynik nie zależy od kolejności dodawania zadań. W `execution_layers`
  każdą warstwę sortuję alfabetycznie.

**Wykrywanie cyklu** w `validate()` to iteracyjny DFS po zależnościach (też bez
rekursji). Dzięki niemu komunikat błędu zawiera konkretną ścieżkę cyklu, np.
`a -> b -> c -> a`. Kolejność przeglądania jest posortowana, więc komunikaty
są deterministyczne.

| Operacja | Czas | Pamięć |
|---|---|---|
| `validate()` | O((V + E) log V) (DFS O(V + E) plus sortowanie nazw dla deterministycznego wyniku) | O(V) |
| pętla Kahna w `topological_order` | O(V log V + E) | O(V + E) |
| pętla Kahna w `execution_layers` | O(V log V + E) (sortowanie nazw w warstwach) | O(V + E) |

`topological_order` i `execution_layers` wołają najpierw `validate()`, więc
każda z nich działa łącznie w czasie O((V + E) log V) i pamięci O(V + E).
Cykl zawsze kończy się wyjątkiem, a nie nieskończoną pętlą.

## Struktura projektu

```
pyproject.toml
README.md
src/pyflow/
    __init__.py     # publiczne API
    models.py       # Task, Workflow, WorkflowValidationError
    graph.py        # topological_order, execution_layers
tests/
    conftest.py
    test_models.py
    test_graph.py
```
