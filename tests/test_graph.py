"""Testy sortowania topologicznego i warstw wykonania."""

from __future__ import annotations

import random

import pytest

from pyflow import Task, Workflow, WorkflowValidationError, execution_layers, topological_order

from conftest import WorkflowBuilder, noop

ANALYTICS = {
    "load_orders": [],
    "load_products": [],
    "clean_orders": ["load_orders"],
    "enrich": ["clean_orders", "load_products"],
    "revenue_by_category": ["enrich"],
    "top_products": ["enrich"],
    "report": ["revenue_by_category", "top_products"],
}


class TestTopologicalOrder:
    def test_empty_workflow(self):
        assert topological_order(Workflow()) == []

    def test_single_task(self, build: WorkflowBuilder):
        assert topological_order(build({"a": []})) == ["a"]

    def test_chain(self, build: WorkflowBuilder):
        # Kolejność dodawania jest odwrotna do kolejności wykonania.
        workflow = build({"c": ["b"], "b": ["a"], "a": []})

        assert topological_order(workflow) == ["a", "b", "c"]

    def test_independent_tasks_are_sorted_alphabetically(self, build: WorkflowBuilder):
        assert topological_order(build({"c": [], "a": [], "b": []})) == ["a", "b", "c"]

    def test_diamond(self, build: WorkflowBuilder):
        workflow = build({"report": ["clean_a", "clean_b"], "clean_b": ["extract"],
                          "clean_a": ["extract"], "extract": []})

        assert topological_order(workflow) == ["extract", "clean_a", "clean_b", "report"]

    def test_example_workflow(self, build: WorkflowBuilder):
        assert topological_order(build(ANALYTICS)) == [
            "load_orders", "clean_orders", "load_products", "enrich",
            "revenue_by_category", "top_products", "report",
        ]

    def test_each_name_exactly_once_after_its_dependencies(self, build: WorkflowBuilder):
        order = topological_order(build(ANALYTICS))

        assert sorted(order) == sorted(ANALYTICS)
        position = {name: index for index, name in enumerate(order)}
        for name, dependencies in ANALYTICS.items():
            assert all(position[dependency] < position[name] for dependency in dependencies)

    def test_is_deterministic_regardless_of_insertion_order(self, build: WorkflowBuilder):
        items = list(ANALYTICS.items())
        expected = topological_order(build(dict(items)))
        rng = random.Random(0)

        for _ in range(20):
            rng.shuffle(items)
            assert topological_order(build(dict(items))) == expected

    def test_repeated_calls_give_same_result(self, build: WorkflowBuilder):
        workflow = build(ANALYTICS)

        assert topological_order(workflow) == topological_order(workflow)

    def test_does_not_modify_workflow(self, build: WorkflowBuilder):
        workflow = build(ANALYTICS)
        before = dict(workflow.tasks)

        topological_order(workflow)

        assert dict(workflow.tasks) == before

    def test_long_chain(self):
        workflow = Workflow()
        names = [f"t{index:05d}" for index in range(5000)]
        for index, name in enumerate(names):
            workflow.add_task(Task(name, noop, frozenset({names[index - 1]}) if index else frozenset()))

        assert topological_order(workflow) == names


class TestExecutionLayers:
    def test_empty_workflow(self):
        assert execution_layers(Workflow()) == []

    def test_single_task(self, build: WorkflowBuilder):
        assert execution_layers(build({"a": []})) == [["a"]]

    def test_chain_has_one_task_per_layer(self, build: WorkflowBuilder):
        assert execution_layers(build({"c": ["b"], "b": ["a"], "a": []})) == [["a"], ["b"], ["c"]]

    def test_independent_tasks_share_one_layer(self, build: WorkflowBuilder):
        assert execution_layers(build({"c": [], "a": [], "b": []})) == [["a", "b", "c"]]

    def test_example_from_assignment(self, build: WorkflowBuilder):
        workflow = build({"extract": [], "clean_a": ["extract"], "clean_b": ["extract"],
                          "report": ["clean_a", "clean_b"]})

        assert execution_layers(workflow) == [["extract"], ["clean_a", "clean_b"], ["report"]]

    def test_example_workflow(self, build: WorkflowBuilder):
        assert execution_layers(build(ANALYTICS)) == [
            ["load_orders", "load_products"],
            ["clean_orders"],
            ["enrich"],
            ["revenue_by_category", "top_products"],
            ["report"],
        ]

    def test_task_waits_for_its_deepest_dependency(self, build: WorkflowBuilder):
        # d zależy od a (warstwa 0) i c (warstwa 2), więc musi być w warstwie 3, nie 1.
        workflow = build({"a": [], "b": ["a"], "c": ["b"], "d": ["a", "c"]})

        assert execution_layers(workflow) == [["a"], ["b"], ["c"], ["d"]]

    def test_layers_are_independent_of_insertion_order(self, build: WorkflowBuilder):
        items = list(ANALYTICS.items())
        expected = execution_layers(build(dict(items)))
        rng = random.Random(0)

        for _ in range(20):
            rng.shuffle(items)
            assert execution_layers(build(dict(items))) == expected

    @pytest.mark.parametrize("seed", range(25))
    def test_layers_group_only_independent_tasks(self, build: WorkflowBuilder, seed: int):
        spec = random_dag(random.Random(seed))
        layers = execution_layers(build(spec))

        flat = [name for layer in layers for name in layer]
        assert sorted(flat) == sorted(spec)  # każde zadanie dokładnie raz
        assert all(layers)  # brak pustych warstw

        layer_of = {name: index for index, layer in enumerate(layers) for name in layer}
        for name, dependencies in spec.items():
            # Wszystkie zależności są w warstwach wcześniejszych, więc w jednej
            # warstwie nie ma zadań zależnych od siebie.
            assert all(layer_of[dependency] < layer_of[name] for dependency in dependencies)
            # I zadanie jest tak wcześnie, jak to możliwe.
            expected = 1 + max(layer_of[dependency] for dependency in dependencies) if dependencies else 0
            assert layer_of[name] == expected

    def test_flattened_layers_form_a_valid_topological_order(self, build: WorkflowBuilder):
        layers = execution_layers(build(ANALYTICS))
        position = {name: index for index, name in enumerate(name for layer in layers for name in layer)}

        for name, dependencies in ANALYTICS.items():
            assert all(position[dependency] < position[name] for dependency in dependencies)


@pytest.mark.parametrize("function", [topological_order, execution_layers])
class TestInvalidWorkflows:
    def test_missing_dependency(self, build: WorkflowBuilder, function):
        with pytest.raises(WorkflowValidationError, match="'ghost'"):
            function(build({"a": ["ghost"]}))

    def test_cycle(self, build: WorkflowBuilder, function):
        with pytest.raises(WorkflowValidationError, match="a -> b -> a"):
            function(build({"a": ["b"], "b": ["a"]}))

    def test_cycle_among_valid_tasks(self, build: WorkflowBuilder, function):
        workflow = build({"ok": [], "a": ["b", "ok"], "b": ["c"], "c": ["a"]})

        with pytest.raises(WorkflowValidationError, match="a -> b -> c -> a"):
            function(workflow)

    def test_self_dependency_is_rejected_when_creating_task(self, function):
        with pytest.raises(WorkflowValidationError):
            Task("a", noop, frozenset({"a"}))


def random_dag(rng: random.Random) -> dict[str, list[str]]:
    """Losowy DAG: ukryty porządek gwarantuje brak cykli."""
    names = [f"t{index:02d}" for index in range(rng.randint(0, 25))]
    rng.shuffle(names)
    return {
        name: [other for other in names[:position] if rng.random() < 0.25]
        for position, name in enumerate(names)
    }
