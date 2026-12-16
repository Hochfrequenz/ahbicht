"""Tests how evaluators find their evaluation methods"""

from typing import Any
from unittest.mock import patch

from ahbicht.content_evaluation import evaluators
from ahbicht.content_evaluation.evaluators import Evaluator


class _Parent(Evaluator):
    def evaluate_1(self) -> str:
        return "parent 1"

    def evaluate_2(self) -> str:
        return "parent 2"

    def evaluate_foo(self) -> str:
        return "not an evaluation method, because foo is no condition key"


class _Child(_Parent):
    def evaluate_2(self) -> str:
        return "child 2"

    def evaluate_3(self) -> str:
        return "child 3"


class _OtherChild(_Parent):
    def evaluate_4(self) -> str:
        return "other child 4"


def _call_all(evaluator: Evaluator) -> dict[str, str]:
    """calls the evaluation methods with the keys 1 to 4, as far as they exist"""
    methods = {key: evaluator.get_evaluation_method(key) for key in ("1", "2", "3", "4", "foo")}
    return {key: method() for key, method in methods.items() if method is not None}


class TestEvaluators:
    """Tests how evaluators find their evaluation methods"""

    def test_inherited_and_overridden_methods(self) -> None:
        # The parent is created first. Its methods must not be used for the subclasses.
        assert _call_all(_Parent()) == {"1": "parent 1", "2": "parent 2"}
        assert _call_all(_Child()) == {"1": "parent 1", "2": "child 2", "3": "child 3"}
        assert _call_all(_OtherChild()) == {"1": "parent 1", "2": "parent 2", "4": "other child 4"}
        assert _call_all(_Parent()) == {"1": "parent 1", "2": "parent 2"}

    def test_methods_are_bound_to_their_own_instance(self) -> None:
        first, second = _Parent(), _Parent()
        for evaluator in (first, second):
            method = evaluator.get_evaluation_method("1")
            assert method is not None
            assert method.__self__ is evaluator  # type: ignore[attr-defined]

    def test_class_is_only_searched_once(self, mocker: Any) -> None:
        class _Local(_Parent):
            pass

        dir_spy = mocker.patch.object(evaluators, "dir", side_effect=dir, create=True)
        for _ in range(3):
            assert set(_call_all(_Local())) == {"1", "2"}
        dir_spy.assert_called_once_with(_Local)

    def test_method_is_removed_after_the_first_instance(self) -> None:
        class _Local(_Parent):
            pass

        # this is what a mock of an evaluation method does
        with patch.object(_Local, "evaluate_3", lambda self: "patched 3", create=True):
            assert _call_all(_Local()) == {"1": "parent 1", "2": "parent 2", "3": "patched 3"}
        assert _call_all(_Local()) == {"1": "parent 1", "2": "parent 2"}
