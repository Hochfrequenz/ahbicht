"""
Tests conditions that stand next to each other without an operator.
The expected results follow the "Allgemeine Festlegungen zu den EDIFACT- und XML-Nachrichten" 6.1d,
chapter 6.4.6, p. 61.
Where the AHBs leave out an operator that this chapter requires, it is read as "U":
https://github.com/Hochfrequenz/ahbicht/issues/922

The tests name the source of published expressions: AHB and version (valid from 2026-10-01), page of the PDF,
Prüfidentifikator and data element. All other expressions are constructed.
"""

import pytest
from efoli import EdifactFormat, EdifactFormatVersion

from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.content_evaluation.expression_check import is_valid_expression
from ahbicht.expressions.requirement_constraint_expression_evaluation import requirement_constraint_evaluation
from ahbicht.models.condition_nodes import ConditionFulfilledValue
from ahbicht.models.content_evaluation_result import ContentEvaluationResult
from ahbicht.models.evaluation_results import RequirementConstraintEvaluationResult

_FORMAT = EdifactFormat.UTILMD
_FORMAT_VERSION = EdifactFormatVersion.FV2610


# as defined in the "Allgemeine Festlegungen" 6.1d, chapter 3.8, p. 40 ([UB1]) and p. 44 ([UB3])
_UB1 = "(([931] U [932] [490]) X ([931] U [933] [491]))"
_UB3 = (
    "(([931] U [932] [492] U [490]) X ([931] U [933] [492] U [491])"
    " X ([931] U [934] [493] U [490]) X ([931] U [935] [493] U [491]))"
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
        "expression, expected_format_constraints",
        [
            pytest.param("[950] [951]", "[950] U [951]"),
            pytest.param("([950] U [951]) [952]", "([950] U [951]) U [952]"),
            pytest.param("[952] ([950] X [951])", "[952] U ([950] X [951])"),
            # IFTSTA AHB 2.1, p. 44, 21035, SG16 QTY DE6060
            # [902] Format: Wert darf nur positiv oder 0 sein, [906] Format: max. 3 Nachkommastellen
            pytest.param("[902] [906] U [530]", "[902] U [906]"),
        ],
    )
    async def test_missing_operator_between_format_constraints(
        self, expression: str, expected_format_constraints: str
    ) -> None:
        actual = await _evaluate(expression)
        assert actual.requirement_constraints_fulfilled is True
        assert actual.requirement_is_conditional is False
        assert _without_outer_brackets(actual.format_constraints_expression) == expected_format_constraints
        assert await is_valid_expression(f"X {expression}", _FORMAT, _FORMAT_VERSION) == (True, None)

    @pytest.mark.parametrize(
        "expression",
        [
            # UTILTS AHB 1.1, p. 10, 25010, SG5 STS DE9012
            pytest.param("X ([914] ∧ [937]) [532]", id="UTILTS, Hinweis"),
            # UTILTS AHB 1.1, p. 35, 25005, SG8 DTM DE2380
            pytest.param("X ([931] [31] ∧ [32] ∧ [33]) ⊻ (([964] ∧ [965]) [34] ∧ [507])", id="UTILTS, Voraussetzung"),
            # PRICAT AHB 2.1, p. 15 and 25, 27002, SG40 RNG DE6162
            pytest.param("X ([909] ∧ [937]) (([521] ∧ [34]) ⊻ ([66] ∧ [57]))", id="PRICAT"),
            # MSCONS AHB 3.2, p. 132, 13027, SG6 LOC DE3225
            pytest.param("X ([950] ([514] ∨ [518])) ∨ ([951] [510]) ∨ ([960] [575])", id="MSCONS"),
        ],
    )
    async def test_published_expressions_are_valid(self, expression: str) -> None:
        assert await is_valid_expression(expression, _FORMAT, _FORMAT_VERSION) == (True, None)

    async def test_published_spellings_of_the_same_rule_are_equivalent(self) -> None:
        """
        UTILTS AHB 1.1 contains both spellings with the same condition texts, each in SG8 DTM DE2380:
        "([964] ∧ [965]) [34] ∧ [507]" on p. 35 (25005), "([964] ∧ [965] [34]) ∧ [507]" on p. 37 and 39 (25008, 25009).
        The case that [34] is unfulfilled belongs to https://github.com/Hochfrequenz/ahbicht/issues/918
        """
        assert await _evaluate("([964] U [965]) [34] U [507]", "34") == await _evaluate(
            "([964] U [965] [34]) U [507]", "34"
        )

    async def test_iftsta_uses_every_requirement_constraint(self) -> None:
        """
        IFTSTA AHB 2.1, p. 21, 21010, SG15 DTM DE2380: X ([UB3] [26] ∧ ([521] ⊻ [522])) ⊻ ([931] [117])
        [26] Wenn MP-ID in SG1 NAD+MR in der Rolle NB
        [26] had no influence on the result.
        """
        expression = f"({_UB3} [26] U ([521] X [522])) X ([931] [117])"
        assert (await _evaluate(expression, "492", "490", "26")).requirement_constraints_fulfilled is True
        assert (await _evaluate(expression, "492", "490")).requirement_constraints_fulfilled is False

    async def test_mscons_uses_every_requirement_constraint(self) -> None:
        """
        MSCONS AHB 3.2, p. 56, 13009, SG10 QTY DE6060
        [152] Wenn BGM+7 (Prozessdatenbericht) vorhanden
        [152] had no influence on the result.
        """
        expression = (
            "(([902] U [937] [46] U [573]) O ([902] U [907] [48] U [62]) O ([910] U [906] [62]) [152])"
            " X ([902] U [906] U [151])"
        )
        assert (await _evaluate(expression, "62", "152")).requirement_constraints_fulfilled is True
        assert (await _evaluate(expression, "62")).requirement_constraints_fulfilled is False

    async def test_published_hints_are_kept(self) -> None:
        # ORDERS AHB 1.1b, p. 83, 17011, DTM DE2380: X [UB1] [579]
        assert (await _evaluate(f"{_UB1} [579]", "490")).hints == "Hinweis 579"
        # MSCONS AHB 3.2, p. 71, 13025, SG6 LOC DE3225
        mscons = await _evaluate("[950] (([514] O [518]) U ([35] O ([32] U [77])))", "35")
        assert mscons.hints == "Hinweis 514 oder Hinweis 518"

    async def test_format_constraint_next_to_time_condition(self) -> None:
        """
        UTILMD AHB Strom 1.2a (FV2410), 55218 and others, SG4 DTM DE2380: X [956] [UB1]
        By default, [UB1] is replaced with the format constraint [932].
        """
        assert (await _evaluate(f"[956] {_UB1}", "490")).requirement_constraints_fulfilled is True
        assert await is_valid_expression("X [956] [UB1]", _FORMAT, _FORMAT_VERSION) == (True, None)

    async def test_neutral_group_or_conditional_group_is_invalid(self) -> None:
        """
        MSCONS AHB 3.2, p. 121, 13007, SG10 QTY DE6060
        The rule for a neutral element and a boolean value in an or_composition is older.
        Whether ahbicht should interpret such expressions is discussed in https://github.com/Hochfrequenz/ahbicht/issues/923
        """
        expression = "X ([902] U [907]) O (([910] U [907]) ([49] O [50]))"
        is_valid, error_message = await is_valid_expression(expression, _FORMAT, _FORMAT_VERSION)
        assert is_valid is False
        assert error_message is not None and "no useful result" in error_message

    @pytest.mark.parametrize("expression", ["[950] ([1] U [500])", "([1] U [500]) [950]"])
    async def test_unknown(self, expression: str) -> None:
        actual = await _evaluate(expression, otherwise=ConditionFulfilledValue.UNKNOWN)
        assert actual.requirement_constraints_fulfilled is None
        assert actual.requirement_is_conditional is None
        assert actual.format_constraints_expression is None
        assert actual.hints == "Hinweis 500"

    @pytest.mark.parametrize(
        "expression",
        [
            "([950] [1]) [951]",
            "[1] [950] [951]",
            "[950] [1] [951]",
            "([950] U [500]) [951]",
            "[950] [500] [951]",
            "([950] [1]) ([951] [2])",
            "[950] [951] [1]",
        ],
    )
    async def test_position_of_format_constraints_does_not_matter(self, expression: str) -> None:
        actual = await _evaluate(expression, "1", "2")
        assert actual.requirement_constraints_fulfilled is True
        assert actual.format_constraints_expression == "[950] U [951]"


def _without_outer_brackets(expression: str | None) -> str | None:
    """'([950] U [951])' and '[950] U [951]' are the same expression"""
    if expression is not None and expression.startswith("(") and expression.endswith(")"):
        return expression[1:-1]
    return expression
