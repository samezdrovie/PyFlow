"""Wspólne narzędzia testowe."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

import pytest

from pyflow import Task, Workflow


def noop(inputs: Mapping[str, Any], params: Mapping[str, Any]) -> None:
    """Funkcja zadania, która nic nie robi - testy sprawdzają strukturę grafu."""
    return None


WorkflowBuilder = Callable[[Mapping[str, Iterable[str]]], Workflow]


@pytest.fixture
def build() -> WorkflowBuilder:
    """Buduje Workflow ze słownika ``nazwa -> zależności`` (kolejność wstawiania = kolejność dodawania)."""

    def _build(spec: Mapping[str, Iterable[str]]) -> Workflow:
        workflow = Workflow()
        for name, dependencies in spec.items():
            workflow.add_task(Task(name, noop, frozenset(dependencies)))
        return workflow

    return _build
