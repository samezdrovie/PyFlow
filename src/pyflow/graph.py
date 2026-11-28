"""Algorytmy na grafie zadań: kolejność topologiczna."""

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
    tasks = workflow.tasks

    unmet = {name: len(task.dependencies) for name, task in tasks.items()}
    dependents: dict[str, list[str]] = {name: [] for name in tasks}
    for name, task in tasks.items():
        for dependency in task.dependencies:
            dependents[dependency].append(name)

    ready = [name for name, count in unmet.items() if count == 0]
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
