"""Tests the FC evaluator, that assumes a ContentEvaluationResult to be present in the evaluatable data"""

from typing import Optional

import pytest

from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.content_evaluation.rc_evaluators import MissingConditionKeyError
from ahbicht.models.condition_nodes import EvaluatedFormatConstraint
from ahbicht.models.content_evaluation_result import ContentEvaluationResult
from unittests.defaults import default_test_format, default_test_version


class TestCerBasedRcEvaluator:
    """Test for the evaluation using the ContentEvaluationResult Based FC Evaluator"""

    @pytest.mark.parametrize(
        "ahb_context_from_cer",
        [
            pytest.param(
                ContentEvaluationResult(
                    format_constraints={
                        "1": EvaluatedFormatConstraint(format_constraint_fulfilled=True),
                        "2": EvaluatedFormatConstraint(
                            format_constraint_fulfilled=False, error_message="something wrong"
                        ),
                    },
                    requirement_constraints={},
                    hints={},
                )
            )
        ],
        indirect=True,
    )
    @pytest.mark.parametrize(
        "condition_key, expected_result",
        [
            pytest.param("1", EvaluatedFormatConstraint(format_constraint_fulfilled=True)),
            pytest.param(
                "2",
                EvaluatedFormatConstraint(format_constraint_fulfilled=False, error_message="something wrong"),
            ),
            pytest.param(
                "789",
                None,
            ),
        ],
    )
    async def test_evaluation(
        self, condition_key: str, expected_result: Optional[EvaluatedFormatConstraint], ahb_context_from_cer: AhbContext
    ) -> None:
        fc_evaluator = ahb_context_from_cer.fc_evaluator
        if expected_result is not None:
            actual = await fc_evaluator.evaluate_single_format_constraint(condition_key)
            assert actual == expected_result
        else:
            with pytest.raises(MissingConditionKeyError) as exc_info:
                await fc_evaluator.evaluate_single_format_constraint(condition_key)
            assert exc_info.value.condition_key == condition_key
            assert str(exc_info.value) == f"No result was provided for condition '{condition_key}'."
