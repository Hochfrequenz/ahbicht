"""
contains a high-level function that checks if a given expression is valid or not.
"""

from collections.abc import Mapping
from typing import Any

from efoli import EdifactFormat, EdifactFormatVersion
from lark import Token, Tree
from lark.exceptions import UnexpectedCharacters, VisitError

from ahbicht.condition_node_distinction import PACKAGE_1P_HINT_KEY
from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.expressions import InvalidExpressionError
from ahbicht.expressions.condition_expression_parser import extract_categorized_keys_from_tree
from ahbicht.expressions.expression_resolver import parse_expression_including_unresolved_subexpressions
from ahbicht.expressions.hints_provider import PACKAGE_1P_HINT_TEXT
from ahbicht.expressions.requirement_constraint_expression_evaluation import RequirementConstraintTransformer
from ahbicht.models.condition_nodes import (
    ConditionFulfilledValue,
    ConditionNode,
    Hint,
    RequirementConstraint,
    UnevaluatedFormatConstraint,
)

_transformer = RequirementConstraintTransformer({})  # only used for its composition methods


def _get_possible_nodes(condition_tree: Tree[Token]) -> dict[str, list[ConditionNode]]:
    """
    Maps each condition key of the tree to the nodes that it can have in an evaluation.
    Raises the same errors as an evaluation, if the tree contains unresolved packages or keys in no valid range.
    """
    all_keys = [token.value for token in condition_tree.scan_values(lambda value: isinstance(value, Token))]
    categorized_keys = extract_categorized_keys_from_tree(all_keys)
    possible_nodes: dict[str, list[ConditionNode]] = {}
    for key in categorized_keys.requirement_constraint_keys:
        possible_nodes[key] = [
            RequirementConstraint(condition_key=key, conditions_fulfilled=value)
            for value in ConditionFulfilledValue
            if value != ConditionFulfilledValue.NEUTRAL
        ]
    for key in categorized_keys.hint_keys:
        hint_text = PACKAGE_1P_HINT_TEXT if key == PACKAGE_1P_HINT_KEY else f"Hinweis {key}"
        possible_nodes[key] = [Hint(condition_key=key, hint=hint_text)]
    for key in categorized_keys.format_constraint_keys:
        possible_nodes[key] = [UnevaluatedFormatConstraint(condition_key=key)]
    return possible_nodes


def _get_possible_results(tree: Tree[Token], possible_nodes: Mapping[str, list[ConditionNode]]) -> list[ConditionNode]:
    """
    Returns one example for each distinguishable result that the tree can have.

    There are only a few of them per (sub)tree, no matter how many conditions it contains. So the number of calls of the
    composition methods grows linearly with the length of the expression, whereas the number of possible content
    evaluation results grows exponentially. (The examples contain the hints and format constraints of their subtree as
    strings. The time to copy them is irrelevant for the length of the expressions in the AHBs.)
    The results of the subtrees are combined as if they were independent of each other, although the same key may occur
    in both. This is correct as long as the following holds:
    - The composition methods only raise errors depending on the types of the nodes, on whether they are neutral and, if
      they are, on whether they have hints or format constraints.
    - The type of the result of a composition is always the same, and whether it is neutral does not depend on which of
      the values FULFILLED, UNFULFILLED or UNKNOWN the requirement constraints have.
    If a composition method ever raises an error because of a specific value, keys that occur twice need special care.
    """
    if tree.data == "condition":
        return possible_nodes[tree.children[0].value]  # type: ignore[union-attr]
    left_results, right_results = (
        _get_possible_results(child, possible_nodes)  # type: ignore[arg-type]
        for child in tree.children
    )
    composition = getattr(_transformer, tree.data)
    results: dict[tuple[ConditionFulfilledValue, bool, bool], ConditionNode] = {}
    for left in left_results:
        for right in right_results:
            result = composition(left, right)
            distinguishing_features = (
                result.conditions_fulfilled,
                result.format_constraints_expression is None,
                result.hint is None,
            )
            results.setdefault(distinguishing_features, result)
    return list(results.values())


async def is_valid_expression(
    expression_or_tree: str | Tree[Token],
    edifact_format: EdifactFormat,
    edifact_format_version: EdifactFormatVersion,
    ahb_context: AhbContext | None = None,
) -> tuple[bool, str | None]:
    """
    Returns true iff the given expression is both well-formed and valid.
    An expression is valid if and only if all possible content evaluations lead to a meaningful results.

    :param expression_or_tree: "Muss [1] U [2]" (returns True)  "Muss [501] o [901]" (returns False)
    :param edifact_format: has no influence on the result; kept for compatibility
    :param edifact_format_version: has no influence on the result; kept for compatibility
    :param ahb_context: optional AhbContext; it is passed on to the parser if the expression is a string
    :return: (True,None) iff the expression is valid; (False, error message) otherwise
    """
    tree: Tree[Token]
    parse_context_kwargs: dict[str, Any] = {}
    if ahb_context is not None:
        parse_context_kwargs["ahb_context"] = ahb_context
    if isinstance(expression_or_tree, str):
        try:
            tree = await parse_expression_including_unresolved_subexpressions(
                expression_or_tree, **parse_context_kwargs
            )
        except SyntaxError as syntax_error:
            return False, str(syntax_error)
        except VisitError as visit_error:
            return False, str(visit_error)
        except UnexpectedCharacters as unexpected_characters_error:
            return False, str(unexpected_characters_error)
    elif isinstance(expression_or_tree, Tree):
        tree = expression_or_tree
    else:
        raise ValueError(f"{expression_or_tree} is neither a string nor a Tree")
    categorized_key_extract = extract_categorized_keys_from_tree(tree, sanitize=True)
    if not categorized_key_extract.requirement_constraint_keys and not categorized_key_extract.format_constraint_keys:
        return True, None  # there is nothing to evaluate, e.g. "Muss", "Muss [501]" or "X [1P0..n]"
    condition_trees = [
        child
        for single_expression in tree.find_data("single_requirement_indicator_expression")
        for child in single_expression.children
        if isinstance(child, Tree)
    ]
    try:
        for condition_tree in condition_trees or [tree]:  # the tree itself, if there is no requirement indicator
            _get_possible_results(condition_tree, _get_possible_nodes(condition_tree))
    except InvalidExpressionError as invalid_expression_error:
        return False, invalid_expression_error.error_message
    return True, None


__all__ = ["is_valid_expression"]
