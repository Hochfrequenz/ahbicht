"""Tests for Class Condition Node Builder"""

from pathlib import Path
from typing import Any

import pytest

from ahbicht.condition_node_builder import ConditionNodeBuilder
from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.content_evaluation.evaluationdatatypes import EvaluationContext
from ahbicht.content_evaluation.rc_evaluators import DictBasedRcEvaluator, MissingConditionKeyError, RcEvaluator
from ahbicht.expressions.hints_provider import DictBasedHintsProvider, HintsProvider, JsonFileHintsProvider
from ahbicht.models.condition_nodes import (
    ConditionFulfilledValue,
    Hint,
    RequirementConstraint,
    UnevaluatedFormatConstraint,
)
from unittests.defaults import (
    default_test_format,
    default_test_version,
    empty_default_fc_evaluator,
    empty_default_package_resolver,
    empty_default_test_data,
)


class DummyRcEvaluator(RcEvaluator):
    """
    a dummy requirement constraint evaluator to be used in the test
    """

    def _get_default_context(self) -> EvaluationContext:
        return None  # type: ignore[return-value]

    edifact_format = default_test_format
    edifact_format_version = default_test_version


class TestConditionNodeBuilder:
    _edifact_format = default_test_format
    _edifact_format_version = default_test_version

    _h_583 = Hint(condition_key="583", hint="[583] Hinweis: Verwendung der ID der Marktlokation")
    _h_584 = Hint(condition_key="584", hint="[584] Hinweis: Verwendung der ID der Messlokation")
    _ufc_955 = UnevaluatedFormatConstraint(condition_key="955")
    _ufc_907 = UnevaluatedFormatConstraint(condition_key="907")

    @staticmethod
    def _make_context(
        rc_evaluator: RcEvaluator,
        hints_provider: HintsProvider,
    ) -> AhbContext:
        return AhbContext(
            rc_evaluator=rc_evaluator,
            fc_evaluator=empty_default_fc_evaluator,
            hints_provider=hints_provider,
            package_resolver=empty_default_package_resolver,
            evaluatable_data=empty_default_test_data,
        )

    @pytest.fixture()
    def ahb_context(self) -> AhbContext:
        _hints_provider = JsonFileHintsProvider(
            TestConditionNodeBuilder._edifact_format,
            TestConditionNodeBuilder._edifact_format_version,
            file_path=Path("unittests/provider_test_files/example_hints_file.json"),
        )
        return self._make_context(DummyRcEvaluator(), _hints_provider)

    def test_initiating_condition_node_builder(self, ahb_context: AhbContext) -> None:
        """Tests if condition node builder is initiated correctly."""

        condition_keys = ["501", "12", "903"]
        condition_node_builder = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)

        assert condition_node_builder.condition_keys == condition_keys
        assert condition_node_builder.requirement_constraints_condition_keys == ["12"]
        assert condition_node_builder.hints_condition_keys == ["501"]
        assert condition_node_builder.format_constraints_condition_keys == ["903"]

    def test_invalid_initiating_condition_node_builder(self, ahb_context: AhbContext) -> None:
        """Test that correct error is shown if condition keys are out of range."""
        condition_keys = ["5", "1011"]

        with pytest.raises(ValueError) as excinfo:
            _ = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)

        assert "Condition key is not in valid number range." in str(excinfo.value)

    async def test_build_hint_nodes(self, ahb_context: AhbContext) -> None:
        """Tests that hint nodes are build correctly."""
        condition_keys = ["584", "583"]
        condition_node_builder = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)
        hint_nodes = await condition_node_builder._build_hint_nodes()
        excepted_hints_nodes = {"583": self._h_583, "584": self._h_584}
        assert hint_nodes == excepted_hints_nodes

    async def test_invalid_hint_nodes(self, ahb_context: AhbContext) -> None:
        """Tests that correct error is shown, when hint is not implemented."""
        condition_keys = ["500"]
        # it is possible that a hint with [500] will be implemented in the future as not all hints are collected yet.
        # If test fails, look up if hint exist. And if hint list is completed take one that does not exist.
        condition_node_builder = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)
        with pytest.raises(MissingConditionKeyError) as excinfo:
            _ = await condition_node_builder._build_hint_nodes()

        assert excinfo.value.condition_key == "500"
        assert str(excinfo.value) == "There seems to be no hint implemented with condition key '500'."

    def test_build_unevaluated_format_constraint_nodes(self, ahb_context: AhbContext) -> None:
        """Tests that unevaluated format constraints nodes are build correctly."""
        condition_keys = ["907", "955"]
        condition_node_builder = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)
        unevaluated_fc_nodes = condition_node_builder._build_unevaluated_format_constraint_nodes()
        expected_unevaluated_fc_nodes = {"907": self._ufc_907, "955": self._ufc_955}
        assert unevaluated_fc_nodes == expected_unevaluated_fc_nodes

    @pytest.mark.parametrize(
        "expected_conditions_fulfilled_11, expected_conditions_fulfilled_78",
        [
            pytest.param(ConditionFulfilledValue.FULFILLED, ConditionFulfilledValue.UNKNOWN),
            pytest.param(ConditionFulfilledValue.UNFULFILLED, ConditionFulfilledValue.NEUTRAL),
        ],
    )
    async def test_build_requirement_constraint_nodes(
        self,
        mocker: Any,
        expected_conditions_fulfilled_11: ConditionFulfilledValue,
        expected_conditions_fulfilled_78: ConditionFulfilledValue,
        ahb_context: AhbContext,
    ) -> None:
        """Tests that requirement constraint nodes are build correctly."""

        mocker.patch(
            "ahbicht.content_evaluation.rc_evaluators.RcEvaluator.evaluate_single_condition",
            side_effect=[expected_conditions_fulfilled_11, expected_conditions_fulfilled_78],
        )

        condition_keys = ["11", "78"]
        condition_node_builder = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)

        evaluated_requirement_constraints = await condition_node_builder._build_requirement_constraint_nodes(
            evaluatable_data=ahb_context.evaluatable_data
        )

        expected_requirement_constraints = {
            "11": RequirementConstraint(condition_key="11", conditions_fulfilled=expected_conditions_fulfilled_11),
            "78": RequirementConstraint(condition_key="78", conditions_fulfilled=expected_conditions_fulfilled_78),
        }
        assert evaluated_requirement_constraints == expected_requirement_constraints

    async def test_requirement_evaluation_for_all_condition_keys(self, mocker: Any, ahb_context: AhbContext) -> None:
        mocker.patch(
            "ahbicht.content_evaluation.rc_evaluators.RcEvaluator.evaluate_single_condition",
            side_effect=[ConditionFulfilledValue.FULFILLED, ConditionFulfilledValue.UNFULFILLED],
        )

        condition_keys = ["78", "907", "11", "583"]
        condition_node_builder = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)

        evaluated_requirement_constraints = (
            await condition_node_builder.requirement_content_evaluation_for_all_condition_keys()
        )

        expected_input_nodes = {
            "11": RequirementConstraint(condition_key="11", conditions_fulfilled=ConditionFulfilledValue.UNFULFILLED),
            "78": RequirementConstraint(condition_key="78", conditions_fulfilled=ConditionFulfilledValue.FULFILLED),
            "583": self._h_583,
            "907": self._ufc_907,
        }
        assert evaluated_requirement_constraints == expected_input_nodes

    @pytest.mark.parametrize(
        "expected_conditions_fulfilled_10, expected_conditions_fulfilled_77, expected_conditions_fulfilled_1_2",
        [
            pytest.param(
                ConditionFulfilledValue.FULFILLED, ConditionFulfilledValue.FULFILLED, ConditionFulfilledValue.FULFILLED
            ),
        ],
    )
    async def test_build_requirement_constraint_nodes_with_repeatabilities(
        self,
        mocker: Any,
        expected_conditions_fulfilled_10: ConditionFulfilledValue,
        expected_conditions_fulfilled_77: ConditionFulfilledValue,
        expected_conditions_fulfilled_1_2: ConditionFulfilledValue,
        ahb_context: AhbContext,
    ) -> None:
        """Tests that requirement constraint nodes are build correctly."""

        mocker.patch(
            "ahbicht.content_evaluation.rc_evaluators.RcEvaluator.evaluate_single_condition",
            side_effect=[
                expected_conditions_fulfilled_10,
                expected_conditions_fulfilled_77,
                expected_conditions_fulfilled_1_2,
            ],
        )

        condition_keys = ["10", "77", "1..2"]
        condition_node_builder = ConditionNodeBuilder(condition_keys, ahb_context=ahb_context)

        evaluated_requirement_constraints = await condition_node_builder._build_requirement_constraint_nodes(
            evaluatable_data=ahb_context.evaluatable_data
        )

        expected_requirement_constraints = {
            "10": RequirementConstraint(condition_key="10", conditions_fulfilled=expected_conditions_fulfilled_10),
            "77": RequirementConstraint(condition_key="77", conditions_fulfilled=expected_conditions_fulfilled_77),
            "1..2": RequirementConstraint(condition_key="1..2", conditions_fulfilled=expected_conditions_fulfilled_1_2),
        }
        assert evaluated_requirement_constraints == expected_requirement_constraints


class TestConditionNodeBuilderWithAhbContext:
    """Tests that ConditionNodeBuilder works with an explicit AhbContext (no inject setup)."""

    @staticmethod
    def _make_context(
        rc_results: dict[str, ConditionFulfilledValue],
        hints: dict[str, str],
    ) -> AhbContext:
        rc_evaluator = DictBasedRcEvaluator(rc_results)
        rc_evaluator.edifact_format = default_test_format
        rc_evaluator.edifact_format_version = default_test_version
        hints_provider = DictBasedHintsProvider(hints)
        hints_provider.edifact_format = default_test_format
        hints_provider.edifact_format_version = default_test_version
        return AhbContext(
            rc_evaluator=rc_evaluator,
            fc_evaluator=empty_default_fc_evaluator,
            hints_provider=hints_provider,
            package_resolver=empty_default_package_resolver,
            evaluatable_data=empty_default_test_data,
        )

    def test_init_with_ahb_context(self) -> None:
        """AhbContext path works correctly."""
        ctx = self._make_context(rc_results={}, hints={})
        builder = ConditionNodeBuilder(["501", "12", "903"], ahb_context=ctx)
        assert builder.requirement_constraints_condition_keys == ["12"]
        assert builder.hints_condition_keys == ["501"]
        assert builder.format_constraints_condition_keys == ["903"]

    async def test_build_hint_nodes_with_ahb_context(self) -> None:
        ctx = self._make_context(
            rc_results={},
            hints={
                "583": "[583] Hinweis: Verwendung der ID der Marktlokation",
                "584": "[584] Hinweis: Verwendung der ID der Messlokation",
            },
        )
        builder = ConditionNodeBuilder(["584", "583"], ahb_context=ctx)
        hint_nodes = await builder._build_hint_nodes()
        assert "583" in hint_nodes
        assert "584" in hint_nodes
        assert hint_nodes["583"].hint == "[583] Hinweis: Verwendung der ID der Marktlokation"

    async def test_build_rc_nodes_with_ahb_context(self) -> None:
        ctx = self._make_context(
            rc_results={
                "11": ConditionFulfilledValue.FULFILLED,
                "78": ConditionFulfilledValue.UNFULFILLED,
            },
            hints={},
        )
        builder = ConditionNodeBuilder(["11", "78"], ahb_context=ctx)
        rc_nodes = await builder._build_requirement_constraint_nodes(evaluatable_data=ctx.evaluatable_data)
        assert rc_nodes["11"].conditions_fulfilled == ConditionFulfilledValue.FULFILLED
        assert rc_nodes["78"].conditions_fulfilled == ConditionFulfilledValue.UNFULFILLED

    async def test_full_evaluation_with_ahb_context(self) -> None:
        ctx = self._make_context(
            rc_results={
                "78": ConditionFulfilledValue.FULFILLED,
                "11": ConditionFulfilledValue.UNFULFILLED,
            },
            hints={"583": "[583] Hinweis: Verwendung der ID der Marktlokation"},
        )
        builder = ConditionNodeBuilder(["78", "907", "11", "583"], ahb_context=ctx)
        result = await builder.requirement_content_evaluation_for_all_condition_keys()
        assert result["78"].conditions_fulfilled == ConditionFulfilledValue.FULFILLED
        assert result["11"].conditions_fulfilled == ConditionFulfilledValue.UNFULFILLED
        assert isinstance(result["583"], Hint)
        assert isinstance(result["907"], UnevaluatedFormatConstraint)
