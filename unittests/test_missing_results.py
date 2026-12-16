"""
Tests that an evaluation names the condition for which the ContentEvaluationResult contains no result.
"""

import pytest
from efoli import EdifactFormat, EdifactFormatVersion

from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.content_evaluation.rc_evaluators import MissingConditionKeyError
from ahbicht.expressions.ahb_expression_evaluation import evaluate_ahb_expression_tree
from ahbicht.expressions.expression_resolver import parse_expression_including_unresolved_subexpressions
from ahbicht.models.condition_nodes import ConditionFulfilledValue
from ahbicht.models.content_evaluation_result import ContentEvaluationResult


@pytest.mark.parametrize(
    ("expression", "hints", "missing_key"),
    [
        pytest.param("Muss [2]", {}, "2", id="Voraussetzung"),
        pytest.param("Muss [1] U [902]", {}, "902", id="Formatbedingung"),
        pytest.param("Muss [1] U [UB1]", {}, "931", id="time condition"),
        pytest.param("Muss [1] U [501]", {}, "501", id="Hinweis"),
        pytest.param("Muss [1] U [501]", {"501": None}, "501", id="Hinweis without a text"),
    ],
)
async def test_missing_result(expression: str, hints: dict[str, str | None], missing_key: str) -> None:
    cer = ContentEvaluationResult(
        hints=hints,
        format_constraints={},
        requirement_constraints={
            "1": ConditionFulfilledValue.FULFILLED,
            "490": ConditionFulfilledValue.FULFILLED,
            "491": ConditionFulfilledValue.UNFULFILLED,
        },
    )
    ahb_context = AhbContext.from_content_evaluation_result(cer, EdifactFormat.UTILMD, EdifactFormatVersion.FV2610)
    tree = await parse_expression_including_unresolved_subexpressions(
        expression, replace_time_conditions=False, ahb_context=ahb_context
    )
    with pytest.raises(MissingConditionKeyError) as exc_info:
        await evaluate_ahb_expression_tree(tree, ahb_context=ahb_context)
    assert exc_info.value.condition_key == missing_key
    assert str(exc_info.value) == f"No result was provided for condition '{missing_key}'."
