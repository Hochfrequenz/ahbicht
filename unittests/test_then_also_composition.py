"""
Tests conditions that stand next to each other without an operator.
The expected results follow the "Allgemeine Festlegungen zu den EDIFACT- und XML-Nachrichten", chapter 6.4.6.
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

_FORMAT = EdifactFormat.UTILMD
_FORMAT_VERSION = EdifactFormatVersion.FV2610


async def _evaluate(expression: str, *fulfilled: str) -> RequirementConstraintEvaluationResult:
    """evaluates the expression; only the given Voraussetzungen are fulfilled"""
    content_evaluation_result = ContentEvaluationResult(
        hints={str(key): f"Hinweis {key}" for key in range(500, 600)},
        format_constraints={},
        requirement_constraints={
            str(key): ConditionFulfilledValue.FULFILLED
            if str(key) in fulfilled
            else ConditionFulfilledValue.UNFULFILLED
            for key in range(1, 500)
        },
    )
    context = AhbContext.from_content_evaluation_result(content_evaluation_result, _FORMAT, _FORMAT_VERSION)
    return await requirement_constraint_evaluation(expression, context)


class TestThenAlsoComposition:
    """
    Each test covers both orders of the operands where the order is not part of the expected result.
    """

    @pytest.mark.parametrize(
        "expression, expected_format_constraints, expected_hints",
        [
            pytest.param("([950] U [951]) [500]", "[950] U [951]", "Hinweis 500"),
            pytest.param("[500] ([950] U [951])", "[950] U [951]", "Hinweis 500"),
            pytest.param("([950] X [951]) [500]", "[950] X [951]", "Hinweis 500"),
            pytest.param("[950] ([500] O [501])", "[950]", "Hinweis 500 oder Hinweis 501"),
            pytest.param("([500] O [501]) [950]", "[950]", "Hinweis 500 oder Hinweis 501"),
            pytest.param("([500] U [501]) [502]", None, "Hinweis 500 und Hinweis 501 und Hinweis 502"),
        ],
    )
    async def test_without_requirement_constraints(
        self, expression: str, expected_format_constraints: str | None, expected_hints: str
    ) -> None:
        actual = await _evaluate(expression)
        assert actual.requirement_constraints_fulfilled is True
        assert actual.requirement_is_conditional is False
        assert _without_outer_brackets(actual.format_constraints_expression) == expected_format_constraints
        assert actual.hints == expected_hints

    @pytest.mark.parametrize(
        "expression, fulfilled, expected_format_constraints, expected_hints",
        [
            pytest.param("([950] U [951]) [1]", ["1"], "[950] U [951]", None),
            pytest.param("[1] ([950] U [951])", ["1"], "[950] U [951]", None),
            pytest.param("([950] U [951]) ([1] O [2])", ["1", "2"], "[950] U [951]", None),
            pytest.param("([950] U [951]) ([1] O [2])", ["1"], "[950] U [951]", None),
            pytest.param("([950] U [951]) ([1] O [2])", ["2"], "[950] U [951]", None),
            pytest.param("([1] O [2]) ([950] U [951])", ["2"], "[950] U [951]", None),
            pytest.param("[1] [2]", ["1", "2"], None, None),
            pytest.param("[500] [1]", ["1"], None, "Hinweis 500"),
            pytest.param("[1] [500]", ["1"], None, "Hinweis 500"),
            pytest.param("[950] ([1] U [500])", ["1"], "[950]", "Hinweis 500"),
            pytest.param("([1] U [500]) [950]", ["1"], "[950]", "Hinweis 500"),
        ],
    )
    async def test_fulfilled(
        self,
        expression: str,
        fulfilled: list[str],
        expected_format_constraints: str | None,
        expected_hints: str | None,
    ) -> None:
        actual = await _evaluate(expression, *fulfilled)
        assert actual.requirement_constraints_fulfilled is True
        assert actual.requirement_is_conditional is True
        assert _without_outer_brackets(actual.format_constraints_expression) == expected_format_constraints
        assert actual.hints == expected_hints

    @pytest.mark.parametrize(
        "expression, fulfilled",
        [
            pytest.param("([950] U [951]) [1]", []),
            pytest.param("[1] ([950] U [951])", []),
            pytest.param("([950] U [951]) ([1] O [2])", []),
            pytest.param("[1] [2]", ["1"]),
            pytest.param("[1] [2]", ["2"]),
            pytest.param("[1] [2]", []),
            pytest.param("[500] [1]", []),
            pytest.param("[1] [500]", []),
            pytest.param("[950] ([1] U [500])", []),
        ],
    )
    async def test_unfulfilled(self, expression: str, fulfilled: list[str]) -> None:
        actual = await _evaluate(expression, *fulfilled)
        assert actual.requirement_constraints_fulfilled is False
        assert actual.requirement_is_conditional is True
        assert actual.format_constraints_expression is None
        assert actual.hints is None

    @pytest.mark.parametrize(
        "expression", ["[950] [951]", "([950] U [951]) [952]", "[952] ([950] X [951])", "[902] [906] U [530]"]
    )
    async def test_format_constraints_need_an_operator(self, expression: str) -> None:
        with pytest.raises(InvalidExpressionError, match="without an operator"):
            await _evaluate(expression)
        is_valid, error_message = await is_valid_expression(f"X {expression}", _FORMAT, _FORMAT_VERSION)
        assert is_valid is False
        assert error_message is not None and "without an operator" in error_message

    @pytest.mark.parametrize(
        "expression",
        [
            pytest.param("X ([914] ∧ [937]) [532]", id="UTILTS, Hinweis"),
            pytest.param("X ([931] [31] ∧ [32] ∧ [33]) ⊻ (([964] ∧ [965]) [34] ∧ [507])", id="UTILTS, Voraussetzung"),
            pytest.param("X ([909] ∧ [937]) (([521] ∧ [34]) ⊻ ([66] ∧ [57]))", id="PRICAT"),
            pytest.param("X ([950] ([514] ∨ [518])) ∨ ([951] [510]) ∨ ([960] [575])", id="MSCONS"),
        ],
    )
    async def test_published_expressions_are_valid(self, expression: str) -> None:
        assert await is_valid_expression(expression, _FORMAT, _FORMAT_VERSION) == (True, None)

    async def test_published_spellings_of_the_same_rule_are_equivalent(self) -> None:
        """The UTILTS AHB contains both spellings with the same condition texts."""
        assert await _evaluate("([964] U [965]) [34] U [507]", "34") == await _evaluate(
            "([964] U [965] [34]) U [507]", "34"
        )

    async def test_published_expression_uses_every_requirement_constraint(self) -> None:
        """IFTSTA: X ([UB3] [26] ∧ ([521] ⊻ [522])) ⊻ ([931] [117]), where [26] had no influence"""
        ub3 = "([932] [492] X [934] [493])"
        expression = f"({ub3} [26] U ([521] X [522])) X ([931] [117])"
        assert (await _evaluate(expression, "492", "26")).requirement_constraints_fulfilled is True
        assert (await _evaluate(expression, "492")).requirement_constraints_fulfilled is False


def _without_outer_brackets(expression: str | None) -> str | None:
    """'([950] U [951])' and '[950] U [951]' are the same expression"""
    if expression is not None and expression.startswith("(") and expression.endswith(")"):
        return expression[1:-1]
    return expression
