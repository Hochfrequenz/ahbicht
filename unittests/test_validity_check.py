from itertools import product

import pytest

from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.content_evaluation.expression_check import is_valid_expression
from ahbicht.expressions import InvalidExpressionError
from ahbicht.expressions.ahb_expression_evaluation import evaluate_ahb_expression_tree
from ahbicht.expressions.condition_expression_parser import extract_categorized_keys_from_tree
from ahbicht.expressions.expression_resolver import parse_expression_including_unresolved_subexpressions
from ahbicht.models.content_evaluation_result import ContentEvaluationResult
from unittests.defaults import default_test_format, default_test_version


class TestValidityCheck:
    """
    a test class for the expression validation feature
    """

    @pytest.mark.parametrize(
        "ahb_expression,expected_result",
        [
            pytest.param("Foo", False),
            pytest.param("Muss [1] U [2]", True),
            pytest.param("Muss [61] O [584]", False),  # connecting a hint with LOR is not valid
            pytest.param("Muss [123] O [584]", False),
            pytest.param("Muss [501] X [999]", False),  # connecting a hint XOR fc is not valid
            pytest.param("Muss [501] O [999]", False),  # connecting a hint LOR fc is not valid
            # The verdict depends on which operands stand next to each other in the tree.
            # Adapt these two tests as soon as https://github.com/Hochfrequenz/ahbicht/issues/932 is decided.
            pytest.param("Muss [501] X [502] X [901]", True),  # = ([501] X [502]) X [901]
            pytest.param("Muss [501] X ([502] X [901])", False),
            pytest.param("Muss [983][1] X [984][2]", True),
            pytest.param(
                "([446] ∧ ([465] ∨ [466]) ∧ [467] ∧ ([468] ⊻ ([469] ∧ [470])) ⊻ [448]", False
            ),  # unbalanced brackets
            pytest.param("Muss [15] ∧ [2050]", True),  # contains a 'Geschütztes' Leerzeichen
            pytest.param("Muss [15]🙄∧ [2050]", False),
            pytest.param(
                "X ([950] [509] ∧ ([64] V [70])) V ([960] [522] ∧ [71] ∧ [53])", True
            ),  # nur echt mit 'V' statt LOR
            pytest.param("X [1P0..n]", True),
            pytest.param("x", True),  # lower case, e.g. PARTIN AHB 1.1, p. 80, 37014, SG4 FTX DE4451, code Z13
            pytest.param("x [1]", True),
            pytest.param("Muss [1] Soll [501] O [901]", False),  # only the second modal mark is invalid
            pytest.param("Muss [501] O [901] Soll [1]", False),  # only the first modal mark is invalid
        ],
    )
    async def test_is_valid_expression(self, ahb_expression: str, expected_result: bool) -> None:
        """Tests validity using AhbContext (no inject setup needed)."""
        actual_str = await is_valid_expression(
            ahb_expression,
            edifact_format=default_test_format,
            edifact_format_version=default_test_version,
        )
        assert actual_str[0] == expected_result
        # check the tree as argument, too
        try:
            tree = await parse_expression_including_unresolved_subexpressions(ahb_expression)
        except SyntaxError:
            return  # ok, the syntax error is actually raised on parsing already
        actual_tree = await is_valid_expression(
            tree,
            edifact_format=default_test_format,
            edifact_format_version=default_test_version,
        )
        assert actual_tree[0] == expected_result

    async def test_is_valid_expression_value_error(self) -> None:
        with pytest.raises(ValueError):
            await is_valid_expression(
                12345,  # type: ignore[arg-type]
                edifact_format=default_test_format,
                edifact_format_version=default_test_version,
            )
        with pytest.raises(ValueError):
            await is_valid_expression(
                None,  # type: ignore[arg-type]
                edifact_format=default_test_format,
                edifact_format_version=default_test_version,
            )

    async def test_published_expression_with_24_requirement_constraints(self) -> None:
        """
        There are 3^24 possible content evaluation results for this expression. So they must not be tried one by one.
        Source: REMADV AHB 1.0a (also used in format version FV2610), p. 18, 33003, SG7 FTX
        """
        expression = (
            "Muss ((([40] ⊻ [41]) ∧ [22]) ⊻ (([41] ⊻ [102] ⊻ [112] ⊻ [113]) ∧ [39]) ⊻ ([49] ∧ [57]) ⊻ ([50] ∧ [58])) "
            "⊻ (([81] ⊻ [82] ⊻ [83] ⊻ [84] ⊻ [85] ⊻ [86] ⊻ [101] ⊻ [102]) ∧ [87]) "
            "⊻ (([84] ⊻ [85] ⊻ [86]) ∧ ([120] ⊻ [88])) ⊻ (([110] ⊻ [111] ⊻ [112] ⊻ [113]) ∧ [109]) Kann"
        )
        assert await is_valid_expression(expression, default_test_format, default_test_version) == (True, None)
        # A part that is invalid is found, even if it is the very last one.
        is_valid, error_message = await is_valid_expression(
            expression.replace(" Kann", " U ([501] O [901])"), default_test_format, default_test_version
        )
        assert is_valid is False
        assert error_message is not None and "Hint" in error_message

    @pytest.mark.parametrize("bracket_left", [True, False])
    async def test_same_result_as_evaluating_everything(self, bracket_left: bool) -> None:
        """
        An expression is valid iff all possible content evaluation results can be evaluated.
        This test evaluates them all for every expression with three operands (the same key may occur several times).
        It fails if a rule raises an error depending on whether a requirement constraint is fulfilled, because then
        it's not allowed to look at the operands of a composition independently of each other.
        """

        async def evaluate_everything(expression: str) -> tuple[bool, str | None] | str:
            tree = await parse_expression_including_unresolved_subexpressions(expression)
            keys = extract_categorized_keys_from_tree(tree, sanitize=True)
            for cer in keys.generate_possible_content_evaluation_results():
                context = AhbContext.from_content_evaluation_result(cer, default_test_format, default_test_version)
                try:
                    await evaluate_ahb_expression_tree(tree, context)
                except InvalidExpressionError as invalid_expression_error:
                    return False, invalid_expression_error.error_message
                except NotImplementedError as not_implemented_error:
                    return str(not_implemented_error)
            return True, None

        async def check(expression: str) -> tuple[bool, str | None] | str:
            try:
                return await is_valid_expression(expression, default_test_format, default_test_version)
            except NotImplementedError as not_implemented_error:
                return str(not_implemented_error)

        keys = ["[1]", "[2]", "[501]", "[901]"]
        operators = [" U ", " O ", " X ", " "]
        for a, b, c in product(keys, repeat=3):
            for first_operator, second_operator in product(operators, repeat=2):
                if bracket_left:
                    expression = f"Muss ({a}{first_operator}{b}){second_operator}{c}"
                else:
                    expression = f"Muss {a}{first_operator}({b}{second_operator}{c})"
                assert await check(expression) == await evaluate_everything(expression), expression

    @pytest.mark.parametrize(
        "expression, expected_result",
        [pytest.param("[1] U [2]", True), pytest.param("[501] O [901]", False)],
    )
    async def test_expression_without_requirement_indicator(self, expression: str, expected_result: bool) -> None:
        actual = await is_valid_expression(expression, default_test_format, default_test_version)
        assert actual[0] is expected_result

    @pytest.mark.parametrize(
        "expression, expected_result, expected_message",
        [
            pytest.param("X [1] U [2P0..1]", True, None),
            pytest.param("X [901] O [1P]", False, "Hint"),
        ],
    )
    async def test_resolved_packages(
        self, expression: str, expected_result: bool, expected_message: str | None
    ) -> None:
        content_evaluation_result = ContentEvaluationResult(
            hints={}, format_constraints={}, requirement_constraints={}, packages={"2P": "[901] U [502]"}
        )
        tree = await parse_expression_including_unresolved_subexpressions(
            expression,
            resolve_packages=True,
            include_package_repeatabilities=True,
            ahb_context=AhbContext.from_content_evaluation_result(
                content_evaluation_result, default_test_format, default_test_version
            ),
        )
        is_valid, error_message = await is_valid_expression(tree, default_test_format, default_test_version)
        assert is_valid is expected_result
        assert error_message is None if expected_message is None else expected_message in str(error_message)

    async def test_unresolved_package(self) -> None:
        with pytest.raises(NotImplementedError):
            await is_valid_expression("Muss [1] U [4P]", default_test_format, default_test_version)

    async def test_key_outside_of_the_valid_ranges(self) -> None:
        with pytest.raises(ValueError):
            await is_valid_expression("Muss [1] U [4999]", default_test_format, default_test_version)
