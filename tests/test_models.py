"""Testy modelu: Task, Workflow i walidacji definicji."""

from __future__ import annotations

import dataclasses

import pytest

from pyflow import Task, Workflow, WorkflowValidationError

from conftest import WorkflowBuilder, noop


class TestTask:
    def test_stores_definition(self):
        task = Task("load", noop, frozenset({"a"}), {"path": "x.csv"}, "Wczytuje dane")

        assert task.name == "load"
        assert task.function is noop
        assert task.dependencies == frozenset({"a"})
        assert dict(task.params) == {"path": "x.csv"}
        assert task.description == "Wczytuje dane"

    def test_defaults_are_empty(self):
        task = Task("solo", noop)

        assert task.dependencies == frozenset()
        assert dict(task.params) == {}
        assert task.description == ""

    def test_function_receives_inputs_and_params(self):
        task = Task("sum", lambda inputs, params: sum(inputs.values()) + params["bonus"], params={"bonus": 1})

        assert task.function({"a": 2, "b": 3}, task.params) == 6

    @pytest.mark.parametrize("name", ["", "   ", "\t\n"])
    def test_rejects_empty_name(self, name):
        with pytest.raises(WorkflowValidationError, match="pusta"):
            Task(name, noop)

    def test_rejects_non_string_name(self):
        with pytest.raises(TypeError):
            Task(123, noop)  # type: ignore[arg-type]

    def test_rejects_self_dependency(self):
        with pytest.raises(WorkflowValidationError, match="'a'.*samego siebie"):
            Task("a", noop, frozenset({"a"}))

    @pytest.mark.parametrize("dependency", ["", " ", 5])
    def test_rejects_invalid_dependency_name(self, dependency):
        with pytest.raises(WorkflowValidationError):
            Task("a", noop, frozenset({dependency}))

    def test_rejects_string_as_dependencies(self):
        # frozenset("abc") rozbiłoby napis na litery - to musi być jawny błąd.
        with pytest.raises(TypeError):
            Task("a", noop, "bc")  # type: ignore[arg-type]

    def test_rejects_non_callable_function(self):
        with pytest.raises(TypeError):
            Task("a", "not callable")  # type: ignore[arg-type]

    def test_dependencies_are_copied_to_frozenset(self):
        dependencies = {"x", "y"}
        task = Task("a", noop, dependencies)  # type: ignore[arg-type]

        dependencies.add("evil")

        assert isinstance(task.dependencies, frozenset)
        assert task.dependencies == frozenset({"x", "y"})

    def test_params_are_deeply_copied(self):
        params = {"columns": ["a", "b"], "options": {"strict": True}}
        task = Task("a", noop, params=params)

        params["columns"].append("c")
        params["options"]["strict"] = False
        params["new"] = 1

        assert dict(task.params) == {"columns": ["a", "b"], "options": {"strict": True}}

    def test_params_are_read_only(self):
        task = Task("a", noop, params={"k": 1})

        with pytest.raises(TypeError):
            task.params["k"] = 2  # type: ignore[index]

    def test_task_is_immutable(self):
        task = Task("a", noop)

        with pytest.raises(dataclasses.FrozenInstanceError):
            task.name = "b"  # type: ignore[misc]

    def test_equal_definitions_are_equal_and_hashable(self):
        first = Task("a", noop, frozenset({"b"}), {"k": 1})
        second = Task("a", noop, frozenset({"b"}), {"k": 1})

        assert first == second
        assert len({first, second}) == 1


class TestWorkflowAddTask:
    def test_adds_tasks_by_name(self):
        workflow = Workflow()
        task = Task("a", noop)

        workflow.add_task(task)

        assert len(workflow) == 1
        assert workflow.tasks["a"] is task

    def test_rejects_duplicate_name(self):
        workflow = Workflow()
        workflow.add_task(Task("a", noop))

        with pytest.raises(WorkflowValidationError, match="'a'"):
            workflow.add_task(Task("a", noop, frozenset({"b"})))

        assert len(workflow) == 1  # nieudane dodanie nie zmienia workflow

    def test_tasks_view_is_read_only(self):
        workflow = Workflow()
        workflow.add_task(Task("a", noop))

        with pytest.raises(TypeError):
            workflow.tasks["b"] = Task("b", noop)  # type: ignore[index]


class TestWorkflowValidate:
    def test_empty_workflow_is_valid(self):
        Workflow().validate()

    def test_valid_workflow_passes(self, build: WorkflowBuilder):
        build({"extract": [], "clean": ["extract"], "report": ["clean", "extract"]}).validate()

    def test_missing_dependency(self, build: WorkflowBuilder):
        workflow = build({"a": ["ghost"]})

        with pytest.raises(WorkflowValidationError, match="'a' -> 'ghost'"):
            workflow.validate()

    def test_reports_all_missing_dependencies(self, build: WorkflowBuilder):
        workflow = build({"a": ["x"], "b": ["y"]})

        with pytest.raises(WorkflowValidationError) as error:
            workflow.validate()

        assert "'a' -> 'x'" in str(error.value)
        assert "'b' -> 'y'" in str(error.value)

    def test_dependency_added_later_is_resolved(self, build: WorkflowBuilder):
        # Kolejność add_task nie ma znaczenia - sprawdza dopiero validate().
        build({"b": ["a"], "a": []}).validate()

    def test_two_task_cycle(self, build: WorkflowBuilder):
        with pytest.raises(WorkflowValidationError, match="a -> b -> a"):
            build({"a": ["b"], "b": ["a"]}).validate()

    def test_longer_cycle_reports_its_path(self, build: WorkflowBuilder):
        workflow = build({"a": ["b"], "b": ["c"], "c": ["a"], "free": []})

        with pytest.raises(WorkflowValidationError, match="a -> b -> c -> a"):
            workflow.validate()

    def test_cycle_with_tail_reports_only_the_cycle(self, build: WorkflowBuilder):
        # a -> b -> c -> d -> b: do cyklu prowadzi ogon "a".
        workflow = build({"a": ["b"], "b": ["c"], "c": ["d"], "d": ["b"]})

        with pytest.raises(WorkflowValidationError) as error:
            workflow.validate()

        assert "b -> c -> d -> b" in str(error.value)

    def test_shared_dependency_is_not_a_cycle(self, build: WorkflowBuilder):
        # Diament: d zależy od b i c, które oba zależą od a.
        build({"a": [], "b": ["a"], "c": ["a"], "d": ["b", "c"]}).validate()

    def test_error_is_a_value_error(self, build: WorkflowBuilder):
        with pytest.raises(ValueError):
            build({"a": ["a2"]}).validate()

    def test_long_chain_does_not_hit_recursion_limit(self):
        workflow = Workflow()
        for index in range(5000):
            dependencies = frozenset({f"t{index - 1}"}) if index else frozenset()
            workflow.add_task(Task(f"t{index}", noop, dependencies))

        workflow.validate()
