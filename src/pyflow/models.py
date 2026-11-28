"""Modele PyFlow: zadanie (`Task`) i definicja przepływu (`Workflow`)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

TaskFunction = Callable[[Mapping[str, Any], Mapping[str, Any]], Any]
"""Funkcja zadania: ``function(inputs, params) -> wynik``.
``inputs`` mapuje nazwę bezpośredniej zależności na jej wynik, ``params``
zawiera parametry skonfigurowane dla zadania.
"""


class WorkflowValidationError(ValueError):
    """Niepoprawna definicja zadania lub przepływu."""


@dataclass(frozen=True)
class Task:
    """Niezmienne zadanie przepływu.

    Przy tworzeniu ``dependencies`` jest zamieniane na ``frozenset``, a
    ``params`` jest głęboko kopiowane i udostępniane tylko do odczytu, więc
    późniejsza zmiana przekazanych kolekcji nie modyfikuje definicji zadania.
    """

    name: str
    function: TaskFunction
    dependencies: frozenset[str] = frozenset()
    params: Mapping[str, Any] = field(default_factory=dict, hash=False)
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str):
            raise TypeError(
                f"Nazwa zadania musi być napisem, otrzymano {type(self.name).__name__}."
            )
        if not self.name.strip():
            raise WorkflowValidationError("Nazwa zadania nie może być pusta.")
        if not callable(self.function):
            raise TypeError(f"Funkcja zadania '{self.name}' musi być wywoływalna.")

        dependencies = self._normalize_dependencies(self.dependencies)
        if self.name in dependencies:
            raise WorkflowValidationError(
                f"Zadanie '{self.name}' nie może zależeć od samego siebie."
            )

        # Klasa jest zamrożona, więc znormalizowane kopie ustawiamy przez object.
        object.__setattr__(self, "dependencies", dependencies)
        object.__setattr__(self, "params", MappingProxyType(deepcopy(dict(self.params))))

    @staticmethod
    def _normalize_dependencies(dependencies: Iterable[str]) -> frozenset[str]:
        if isinstance(dependencies, str):
            # frozenset("abc") rozbiłoby napis na litery - to prawie na pewno błąd.
            raise TypeError(
                "Zależności muszą być kolekcją nazw (np. frozenset({'a'})), "
                "a nie pojedynczym napisem."
            )
        normalized = frozenset(dependencies)
        for dependency in normalized:
            if not isinstance(dependency, str) or not dependency.strip():
                raise WorkflowValidationError(
                    f"Nazwa zależności musi być niepustym napisem, otrzymano {dependency!r}."
                )
        return normalized


class Workflow:
    """Zbiór zadań adresowanych unikalną nazwą."""

    def __init__(self) -> None:
        self._tasks: dict[str, Task] = {}

    @property
    def tasks(self) -> Mapping[str, Task]:
        """Widok tylko do odczytu: nazwa zadania -> zadanie."""
        return MappingProxyType(self._tasks)

    def __len__(self) -> int:
        return len(self._tasks)

    def add_task(self, task: Task) -> None:
        """Dodaje zadanie; odrzuca duplikat nazwy."""
        if task.name in self._tasks:
            raise WorkflowValidationError(
                f"Zadanie o nazwie '{task.name}' jest już zarejestrowane."
            )
        self._tasks[task.name] = task

    def validate(self) -> None:
        """Sprawdza całą definicję, brakujące zależności i cykle.
        Zgłasza `WorkflowValidationError` z opisem problemu.
        """
        self._check_missing_dependencies()
        cycle = self._find_cycle()
        if cycle is not None:
            raise WorkflowValidationError(
                "Wykryto cykl zależności: "
                + " -> ".join(cycle)
                + " (każde zadanie zależy od następnego)."
            )

    def _check_missing_dependencies(self) -> None:
        problems = [
            f"'{name}' -> '{dependency}'"
            for name in sorted(self._tasks)
            for dependency in sorted(self._tasks[name].dependencies)
            if dependency not in self._tasks
        ]
        if problems:
            raise WorkflowValidationError(
                "Zależności wskazują niezarejestrowane zadania: " + ", ".join(problems) + "."
            )

    def _find_cycle(self) -> list[str] | None:
        """Zwraca ścieżkę cyklu (z powtórzonym pierwszym elementem) albo None.
        Iteracyjny DFS po zależnościach - długie łańcuchy nie
        przekraczają limitu rekursji, kolejność deterministyczna.
        """
        finished: set[str] = set()
        for root in sorted(self._tasks):
            if root in finished:
                continue
            path = [root]
            position = {root: 0}  # indeks węzła na bieżącej ścieżce
            stack = [iter(sorted(self._tasks[root].dependencies))]
            while stack:
                for dependency in stack[-1]:
                    if dependency in position:
                        return path[position[dependency] :] + [dependency]
                    if dependency not in finished:
                        position[dependency] = len(path)
                        path.append(dependency)
                        stack.append(iter(sorted(self._tasks[dependency].dependencies)))
                        break
                else:  # wyczerpano zależności bieżącego węzła
                    stack.pop()
                    node = path.pop()
                    del position[node]
                    finished.add(node)
        return None
