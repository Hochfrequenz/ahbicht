"""
Tests "O" and "X" between a part without Voraussetzung and a part with a Voraussetzung.
How ahbicht interprets such expressions is described in https://github.com/Hochfrequenz/ahbicht/issues/923

The tests name the source of published expressions: page of the MSCONS AHB 3.2 (valid from 2026-10-01),
Prüfidentifikator and data element. All other expressions are constructed.
"""

import pytest
from efoli import EdifactFormat, EdifactFormatVersion

from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.content_evaluation.expression_check import is_valid_expression
from ahbicht.expressions import InvalidExpressionError
from ahbicht.expressions.requirement_constraint_expression_evaluation import requirement_constraint_evaluation
from ahbicht.models.condition_nodes import ConditionFulfilledValue
from ahbicht.models.content_evaluation_result import ContentEvaluationResult
from ahbicht.models.evaluation_results import RequirementConstraintEvaluationResult

_FORMAT = EdifactFormat.MSCONS
_FORMAT_VERSION = EdifactFormatVersion.FV2610

_P56_13002 = "([902] ∧ [906]) ∨ ([902] ∧ [907] [48])"  # SG10 QTY DE6060
_P80_13008_QTY = "([902] ∧ [906]) ∨ ([902] ∧ [907] [125]) ∨ ([910] ∧ [907] [45])"  # SG10 QTY DE6060
_P121_13007 = "([902] ∧ [907]) ∨ (([910] ∧ [907]) ([49] ∨ [50]))"  # SG10 QTY DE6060
_P112_13022 = "([950] ([514] ∨ [518]) ∧ [32]) ∨ ([922] [554])"  # SG6 LOC DE3225
_P111_13022 = "([1] ∧ [538]) ∨ [557]"  # SG1 (Soll)
_P80_13008_PIA = "[501] ⊻ ([108] ∧ [36])"  # SG9 PIA DE7140
_P54_13009 = (  # SG6 LOC DE3225
    "([951] [510] ∧ ([522] ∨ [524])) ⊻ ([950] [514] ∧ ([151] ⊻ [152] ∧ (([523] ∨ [525]))))"
)


async def _evaluate(
    expression: str, *fulfilled: str, otherwise: ConditionFulfilledValue = ConditionFulfilledValue.UNFULFILLED
) -> RequirementConstraintEvaluationResult:
    """evaluates the expression; the given Voraussetzungen are fulfilled, all others are `otherwise`"""
    content_evaluation_result = ContentEvaluationResult(
        hints={str(key): f"Hinweis {key}" for key in range(500, 600)},
        format_constraints={},
        requirement_constraints={
            str(key): ConditionFulfilledValue.FULFILLED if str(key) in fulfilled else otherwise for key in range(1, 500)
        },
    )
    context = AhbContext.from_content_evaluation_result(content_evaluation_result, _FORMAT, _FORMAT_VERSION)
    return await requirement_constraint_evaluation(expression, context)


def _without_brackets(expression: str | None) -> str | None:
    return None if expression is None else expression.replace("(", "").replace(")", "")


class TestNeutralAlternatives:
    """Tests "O" and "X" between a neutral and a conditional part"""

    @pytest.mark.parametrize(
        "expression, fulfilled, expected_format_constraints",
        [
            pytest.param(_P56_13002, [], "[902] U [906]"),
            pytest.param(_P56_13002, ["48"], "[902] U [906] O [902] U [907]"),
            pytest.param(_P80_13008_QTY, [], "[902] U [906]"),
            pytest.param(_P80_13008_QTY, ["45"], "[902] U [906] O [910] U [907]"),
            pytest.param(_P80_13008_QTY, ["125", "45"], "[902] U [906] O [902] U [907] O [910] U [907]"),
            pytest.param(_P121_13007, [], "[902] U [907]"),
            pytest.param(_P121_13007, ["50"], "[902] U [907] O [910] U [907]"),
            pytest.param(_P112_13022, [], "[922]"),
            pytest.param(_P112_13022, ["32"], "[950] O [922]"),
            pytest.param(_P54_13009, [], "[951]"),
            pytest.param(_P54_13009, ["151"], "[951] X [950]"),
            pytest.param("[950] O [1]", [], "[950]"),
            pytest.param("[1] X [950]", ["1"], "[950]"),
            pytest.param("[950] O ([1] X [951])", [], "[950] O [951]"),
        ],
    )
    async def test_part_with_format_constraints_always_applies(
        self, expression: str, fulfilled: list[str], expected_format_constraints: str
    ) -> None:
        actual = await _evaluate(expression, *fulfilled)
        assert actual.requirement_constraints_fulfilled is True
        assert actual.requirement_is_conditional is False
        assert _without_brackets(actual.format_constraints_expression) == expected_format_constraints

    @pytest.mark.parametrize(
        "expression, fulfilled, expected",
        [
            pytest.param(_P111_13022, ["1"], True),
            pytest.param(_P111_13022, [], False),
            pytest.param(_P80_13008_PIA, ["108", "36"], True),
            pytest.param(_P80_13008_PIA, ["108"], False),
            pytest.param("[1] O ([501] U [502])", ["1"], True),
            pytest.param("[1] O ([501] U [502])", [], False),
            pytest.param("([501] U [502]) X [1]", ["1"], True),
            pytest.param("([501] U [502]) X [1]", [], False),
        ],
    )
    async def test_part_with_hints_has_no_influence(
        self, expression: str, fulfilled: list[str], expected: bool
    ) -> None:
        actual = await _evaluate(expression, *fulfilled)
        assert actual.requirement_constraints_fulfilled is expected
        assert actual.requirement_is_conditional is True
        assert actual.hints is not None and ("557" in actual.hints or "501" in actual.hints)

    @pytest.mark.parametrize(
        "expression, expected_format_constraints",
        [
            pytest.param(_P56_13002, "[902] U [906] O [902]"),
            pytest.param(_P121_13007, "[902] U [907]"),
            pytest.param(_P112_13022, "[950] O [922]"),
        ],
    )
    async def test_unknown_with_format_constraints(self, expression: str, expected_format_constraints: str) -> None:
        """
        The format constraints of the unknown part are kept after "U" but dropped if there is no operator.
        Which of them should apply is discussed in https://github.com/Hochfrequenz/ahbicht/issues/921
        """
        actual = await _evaluate(expression, otherwise=ConditionFulfilledValue.UNKNOWN)
        assert actual.requirement_constraints_fulfilled is True
        assert actual.requirement_is_conditional is False
        assert _without_brackets(actual.format_constraints_expression) == expected_format_constraints

    @pytest.mark.parametrize("expression", [_P111_13022, "[1] O ([501] U [502])", "([501] U [502]) X [1]"])
    async def test_unknown_with_hints(self, expression: str) -> None:
        actual = await _evaluate(expression, otherwise=ConditionFulfilledValue.UNKNOWN)
        assert actual.requirement_constraints_fulfilled is None

    @pytest.mark.parametrize("value", [value for value in ConditionFulfilledValue if value.name != "NEUTRAL"])
    @pytest.mark.parametrize("expression", ["[1] O [2]", "[2] O [1]", "[1] X [2]", "[1] O ([2] U [3])"])
    async def test_requirement_constraint_evaluated_as_neutral(
        self, expression: str, value: ConditionFulfilledValue
    ) -> None:
        """A requirement constraint must not be NEUTRAL. This is an error of the evaluator, not a spelling in an AHB."""
        content_evaluation_result = ContentEvaluationResult(
            hints={},
            format_constraints={},
            requirement_constraints={
                "1": value,
                "2": ConditionFulfilledValue.NEUTRAL,
                "3": ConditionFulfilledValue.NEUTRAL,
            },
        )
        context = AhbContext.from_content_evaluation_result(content_evaluation_result, _FORMAT, _FORMAT_VERSION)
        with pytest.raises(InvalidExpressionError):
            await requirement_constraint_evaluation(expression, context)

    async def test_neutral_result_does_not_outweigh_an_unfulfilled_condition(self) -> None:
        actual = await _evaluate("([950] O ([951] [1])) U [2]", "1")
        assert actual.requirement_constraints_fulfilled is False
        assert actual.format_constraints_expression is None

    @pytest.mark.parametrize(
        "expression",
        [_P56_13002, _P80_13008_QTY, _P121_13007, _P112_13022, _P111_13022, _P80_13008_PIA, _P54_13009],
    )
    async def test_published_expressions_are_valid(self, expression: str) -> None:
        indicator = "Soll" if expression == _P111_13022 else "X"
        assert await is_valid_expression(f"{indicator} {expression}", _FORMAT, _FORMAT_VERSION) == (True, None)
