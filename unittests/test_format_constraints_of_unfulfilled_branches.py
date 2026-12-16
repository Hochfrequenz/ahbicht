"""
Tests that format constraints of a part that is not fulfilled do not apply.
See the "Allgemeine Festlegungen zu den EDIFACT- und XML-Nachrichten" 6.1d,
chapters 3.8 (p. 40 to 44) and 6.4.6 (p. 61).

The tests name the source of published expressions: AHB and version with the date of the edition, page of the PDF,
Prüfidentifikator and data element. All other expressions are constructed.
"""

import pytest
from efoli import EdifactFormat, EdifactFormatVersion

from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.expressions.ahb_expression_evaluation import evaluate_ahb_expression_tree
from ahbicht.expressions.expression_resolver import parse_expression_including_unresolved_subexpressions
from ahbicht.models.condition_nodes import ConditionFulfilledValue, EvaluatedFormatConstraint
from ahbicht.models.content_evaluation_result import ContentEvaluationResult
from ahbicht.models.evaluation_results import AhbExpressionEvaluationResult

_ALL_FORMAT_CONSTRAINTS = {
    "902",
    "906",
    "914",
    "926",
    "930",
    "931",
    "932",
    "933",
    "934",
    "935",
    "937",
    "950",
    "951",
    "952",
}


async def _evaluate(
    expression: str,
    fulfilled: set[str],
    violated_formats: set[str] | None = None,
    otherwise: ConditionFulfilledValue = ConditionFulfilledValue.UNFULFILLED,
) -> AhbExpressionEvaluationResult:
    """evaluates the expression; all other requirement constraints are `otherwise`, all other formats are correct"""
    content_evaluation_result = ContentEvaluationResult(
        hints={},
        requirement_constraints={
            key: ConditionFulfilledValue.FULFILLED if key in fulfilled else otherwise
            for key in ("1", "2", "22", "44", "138", "151", "180", "490", "491", "492", "493")
        },
        format_constraints={
            key: EvaluatedFormatConstraint(format_constraint_fulfilled=False, error_message=f"[{key}] is violated")
            if key in (violated_formats or set())
            else EvaluatedFormatConstraint(format_constraint_fulfilled=True)
            for key in _ALL_FORMAT_CONSTRAINTS
        },
    )
    tree = await parse_expression_including_unresolved_subexpressions(
        expression, resolve_time_conditions=True, replace_time_conditions=False
    )
    context = AhbContext.from_content_evaluation_result(
        content_evaluation_result, EdifactFormat.UTILMD, EdifactFormatVersion.FV2610
    )
    return await evaluate_ahb_expression_tree(tree, ahb_context=context)


class TestFormatConstraintsOfUnfulfilledBranches:
    """
    The format constraint expression may only contain format constraints of parts that are fulfilled or neutral.
    """

    @pytest.mark.parametrize(
        "expression, fulfilled, expected",
        [
            # [UB1] as defined in the "Allgemeine Festlegungen" 6.1d, chapter 3.8, p. 40
            pytest.param("([931] U [932] [490]) X ([931] U [933] [491])", {"490"}, "[931] U [932]"),
            pytest.param("([931] U [932] [490]) X ([931] U [933] [491])", {"491"}, "[931] U [933]"),
            # UTILMD AHB Strom 2.2 (2026-11-19), p. 572, 55557 and 55559, SG9 QTY DE6060
            pytest.param("([914] ∧ [930] [138]) ⊻ ([926] ∧ [937] [180])", {"138"}, "[914] U [930]"),
            pytest.param("([914] ∧ [930] [138]) ⊻ ([926] ∧ [937] [180])", {"180"}, "[926] U [937]"),
            # MSCONS AHB 3.2, p. 56, 13009, SG10 QTY DE6060 (last part); [151]: "Wenn BGM+Z27 [...] vorhanden"
            # There should be no operator in front of [151]: https://github.com/Hochfrequenz/ahbicht/issues/924
            pytest.param("[902] ∧ [906] ∧ [151]", {"151"}, "[902] U [906]"),
            pytest.param("[902] ∧ [906] ∧ [151]", set(), None),
            # UTILMD AHB Strom 2.2 (2026-11-19), p. 181 and others, e.g. 55220, SG4 STS DE9012
            # [44] describes the value itself. The operator in front of it may be intended, see the same issue.
            pytest.param("[914] ∧ [937] ∧ [44]", {"44"}, "[914] U [937]"),
            pytest.param("[914] ∧ [937] ∧ [44]", set(), None),
            # UTILMD AHB Strom 2.2 (2026-11-19), p. 186 and others, e.g. 55220, SG6 RFF DE1154: without the operator
            pytest.param("[914] ∧ [937] [22]", {"22"}, "[914] U [937]"),
            pytest.param("[914] ∧ [937] [22]", set(), None),
            pytest.param("([950] U [951] [1]) O ([952] [2])", {"2"}, "[952]"),
            pytest.param("[1] U [950]", {"1"}, "[950]"),
            pytest.param("[1] U [950]", set(), None),
            pytest.param("[950] U [1]", set(), None),
        ],
    )
    async def test_expression(self, expression: str, fulfilled: set[str], expected: str | None) -> None:
        actual = await _evaluate(f"X {expression}", fulfilled)
        assert actual.requirement_constraint_evaluation_result.requirement_constraints_fulfilled is bool(fulfilled)
        actual_expression = actual.requirement_constraint_evaluation_result.format_constraints_expression
        if actual_expression is not None and actual_expression.startswith("("):
            actual_expression = actual_expression[1:-1]
        assert actual_expression == expected

    async def test_exclusive_or_with_two_fulfilled_sides_keeps_the_format_constraints(self) -> None:
        actual = await _evaluate("X ([950] [1]) X ([951] [2])", {"1", "2"})
        assert actual.requirement_constraint_evaluation_result.requirement_constraints_fulfilled is False
        assert actual.requirement_constraint_evaluation_result.format_constraints_expression == "[950] X [951]"

    async def test_unknown_keeps_the_format_constraint(self) -> None:
        actual = await _evaluate("X [1] U [950]", set(), otherwise=ConditionFulfilledValue.UNKNOWN)
        assert actual.requirement_constraint_evaluation_result.requirement_constraints_fulfilled is None
        assert actual.requirement_constraint_evaluation_result.format_constraints_expression == "[950]"

    @pytest.mark.parametrize(
        "time_condition, fulfilled, applicable_format",
        [
            pytest.param("UB1", {"490"}, "932", id="UB1, summer"),
            pytest.param("UB1", {"491"}, "933", id="UB1, winter"),
            pytest.param("UB2", {"490"}, "934", id="UB2, summer"),
            pytest.param("UB2", {"491"}, "935", id="UB2, winter"),
            pytest.param("UB3", {"492", "490"}, "932", id="UB3, Strom, summer"),
            pytest.param("UB3", {"492", "491"}, "933", id="UB3, Strom, winter"),
            pytest.param("UB3", {"493", "490"}, "934", id="UB3, Gas, summer"),
            pytest.param("UB3", {"493", "491"}, "935", id="UB3, Gas, winter"),
        ],
    )
    async def test_time_conditions(self, time_condition: str, fulfilled: set[str], applicable_format: str) -> None:
        times = {"932", "933", "934", "935"}
        # "Allgemeine Festlegungen" 6.1d, chapter 3.8: [UB1] p. 40 f., [UB2] p. 42 f., [UB3] p. 44 f.
        # the correct time necessarily violates the format constraints of all other times
        correct = await _evaluate(f"X [{time_condition}]", fulfilled, violated_formats=times - {applicable_format})
        assert correct.requirement_constraint_evaluation_result.requirement_constraints_fulfilled is True
        assert correct.requirement_constraint_evaluation_result.format_constraints_expression in (
            f"[931] U [{applicable_format}]",
            f"([931] U [{applicable_format}])",
        )
        assert correct.format_constraint_evaluation_result.format_constraints_fulfilled is True
        wrong_time = await _evaluate(f"X [{time_condition}]", fulfilled, violated_formats=times)
        assert wrong_time.format_constraint_evaluation_result.format_constraints_fulfilled is False
        wrong_offset = await _evaluate(
            f"X [{time_condition}]", fulfilled, violated_formats=(times - {applicable_format}) | {"931"}
        )
        assert wrong_offset.format_constraint_evaluation_result.format_constraints_fulfilled is False
