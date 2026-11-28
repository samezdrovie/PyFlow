"""Algorytmy na grafie zadań: kolejność topologiczna i warstwy wykonania."""

from __future__ import annotations

import heapq

from pyflow.models import Workflow


def topological_order(workflow: Workflow) -> list[str]:
    """Zwraca nazwy zadań tak, że każde występuje po wszystkich swoich zależnościach.
    Algorytm Kahna z kolejką priorytetową: sposród zadań gotowych do
    uruchomienia zadanie wybierane alfabetycznie.
    więc wynik jest deterministyczny i niezależny od kolejności dodawania zadań.
    Raises:
        WorkflowValidationError: gdy definicja jest niepoprawna (brakująca
            zależność lub cykl) - nigdy nie zapętla się.
    """
    workflow.validate()
    unmet, dependents = _dependency_index(workflow)

    ready =[name for name, count in unmet.items() if count == 0]
    heapq.heapify(ready)

    order: list[str] = []
    while ready:
        name = heapq.heappop(ready)
        order.append(name)
        for dependent in dependents[name]:
            unmet[dependent] -= 1
            if unmet[dependent] == 0:
                heapq.heappush(ready, dependent)
    return order


def execution_layers(workflow: Workflow) -> list[list[str]]:
    """Grupuje zadania w warstwy, które można uruchamiać równolegle.

    Zadanie trafia do pierwszej warstwy, w której wszystkie jego zależności
    są już spełnione, czyli do warstwy o numerze równym długości najdłuższego
    łańcucha zależności prowadzącego do niego. Dzięki temu zadania w jednej
    warstwie nie zależą od siebie nawzajem, a wszystkie ich zależności leżą
    w warstwach wcześniejszych. Nazwy w warstwie są posortowane alfabetycznie,
    więc wynik jest deterministyczny.

    Dla grafu ``extract -> clean_a, clean_b -> report`` wynik to
    ``[["extract"], ["clean_a", "clean_b"], ["report"]]``.

    Złożoność: O(V + E + V log V) czasu i O(V + E) pamięci.

    Raises:
        WorkflowValidationError: gdy definicja jest niepoprawna (brakująca
            zależność lub cykl).
    """
    workflow.validate()
    unmet, dependents = _dependency_index(workflow)

    layer = sorted(name for name, count in unmet.items() if count == 0)
    layers: list[list[str]] = []
    while layer:
        layers.append(layer)
        next_layer: list[str] = []
        for name in layer:
            for dependent in dependents[name]:
                unmet[dependent] -= 1
                if unmet[dependent] == 0:
                    next_layer.append(dependent)
        layer = sorted(next_layer)
    return layers


def _dependency_index(workflow: Workflow) -> tuple[dict[str, int], dict[str, list[str]]]:
    """Zwraca (liczba niespełnionych zależności, zadania zależne) dla każdej nazwy."""
    tasks = workflow.tasks
    unmet = {name: len(task.dependencies) for name, task in tasks.items()}
    dependents: dict[str, list[str]] = {name: [] for name in tasks}
    for name, task in tasks.items():
        for dependency in task.dependencies:
            dependents[dependency].append(name)
    return unmet, dependents
