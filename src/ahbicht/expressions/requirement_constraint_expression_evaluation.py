"""
This module evaluates the parsed condition expression tree regarding the requirement constraints using ConditionNodes.
The RequirementConstraintTransformer defines the rules how the different parts and nodes
of the condition expression tree are handled.

The used terms are defined in the README_conditions.md.
"""

from collections.abc import Mapping
from typing import Literal

from lark import Token, Tree, v_args
from lark.exceptions import VisitError

from ahbicht.condition_node_builder import ConditionNodeBuilder, TRCTransformerArgument
from ahbicht.content_evaluation.ahb_context import AhbContext
from ahbicht.expressions import InvalidExpressionError
from ahbicht.expressions.base_transformer import BaseTransformer
from ahbicht.expressions.condition_expression_parser import parse_condition_expression_to_tree
from ahbicht.expressions.expression_builder import FormatConstraintExpressionBuilder, HintExpressionBuilder
from ahbicht.models.condition_nodes import (
    ConditionFulfilledValue,
    ConditionNode,
    EvaluatedComposition,
    FormatConstraint,
    Hint,
    RequirementConstraint,
    UnevaluatedFormatConstraint,
)
from ahbicht.models.evaluation_results import RequirementConstraintEvaluationResult


@v_args(inline=True)  # Children are provided as *args instead of a list argument
# pylint:disable=inherit-non-class
class RequirementConstraintTransformer(BaseTransformer[TRCTransformerArgument, EvaluatedComposition]):
    """
    Transformer that evaluates the trees built from the condition expressions regarding the requirement constraints.
    The input are the conditions as defined in the AHBs in the form of ConditionNodes.
    In the case of a Bedingung/RequirementConstraint already evaluated for the single condition.
    Hints are evaluated as neutral element in the boolean logic: and_composition: True, or_composition: False.

    After two nodes are evaluated in a composition, the resulting node has the node type EvalutatedComposition.
    The return value is a ConditionNode whose attribute `conditions_fulfilled` describes whether it is a required field,
    its hints are the gathered hints and its `format_constraint_expression` contains the gathered format constraints
    for the field in a newly built expression.
    The hints and format constraints of an and_composition or then_also_composition that is unfulfilled are dropped,
    because they only apply together with the fulfilled requirement constraints.
    """

    def and_composition(self, left: TRCTransformerArgument, right: TRCTransformerArgument) -> EvaluatedComposition:
        """Evaluates logical and_composition"""

        # if one of the nodes is neutral the condition_fulfilled.value of the other one is the resulting one
        evaluated_composition = EvaluatedComposition(
            conditions_fulfilled=left.conditions_fulfilled & right.conditions_fulfilled
        )

        # Hints and format constraints do not apply if the branch is unfulfilled.
        # UTILMD AHB Strom 2.2 (edition of 2026-11-19), p. 572, 55557, SG9 QTY DE6060:
        # "X ([914] ∧ [930] [138]) ⊻ ([926] ∧ [937] [180])"
        # [914] does not apply if [138] is unfulfilled, although an "and" stands between them.
        if evaluated_composition.conditions_fulfilled != ConditionFulfilledValue.UNFULFILLED:
            evaluated_composition.hint = (
                HintExpressionBuilder(getattr(left, "hint", None)).land(getattr(right, "hint", None)).get_expression()
            )
            evaluated_composition.format_constraints_expression = (
                FormatConstraintExpressionBuilder(left).land(right).get_expression()
            )

        return evaluated_composition

    @staticmethod
    def _is_neutral_with_format_constraints(node: ConditionNode) -> bool:
        """True iff the node contains format constraints but no requirement constraint"""
        return node.conditions_fulfilled == ConditionFulfilledValue.NEUTRAL and (
            isinstance(node, UnevaluatedFormatConstraint)
            or getattr(node, "format_constraints_expression", None) is not None
        )

    def _or_xor_composition(
        self, left: ConditionNode, right: ConditionNode, composition: Literal["or_composition", "xor_composition"]
    ) -> EvaluatedComposition:
        """
        Determine the condition_fulfilled attribute for or_/xor_compostions.

        The AHBs also combine neutral elements with boolean values. AHBicht interprets these expressions, see
        https://github.com/Hochfrequenz/ahbicht/issues/923:
        - If the neutral element contains format constraints, the field is required in any case: The result is neutral.
          This deliberately differs from the "Allgemeine Festlegungen" 6.1d, chapter 6.6, p. 63 f. Read literally, the
          requirement constraint alone would decide whether the data element has to be given.
          MSCONS AHB 3.2, p. 56, 13002, SG10 QTY DE6060: "X ([902] ∧ [906]) ∨ ([902] ∧ [907] [48])"
          3 decimal places are always allowed, 4 only if [48] is fulfilled.
        - A neutral element that only consists of hints has no influence, the boolean value decides
          ("Allgemeine Festlegungen" 6.1d, chapter 6.4.6, p. 61).
          MSCONS AHB 3.2, p. 111, 13022, SG1: "Soll ([1] ∧ [538]) ∨ [557]"
          The authors probably want such a hint to be evaluated like a requirement constraint. But according to their
          own rules, it is a plain hint. If you find such an expression, please message the EDI@Energy Arbeitsgruppe.
        - A part without hints and format constraints is only neutral if a requirement constraint was evaluated as
          NEUTRAL. It is still rejected next to a boolean value.
        """
        # combining a hint with a format constraint in an or_/xor_composition has no useful result
        if (isinstance(left, Hint) and isinstance(right, UnevaluatedFormatConstraint)) or (
            isinstance(right, Hint) and isinstance(left, UnevaluatedFormatConstraint)
        ):
            raise InvalidExpressionError(
                error_message=f"Combining a {left.__class__} and a {right.__class__} in an"
                f"{composition} is not implemented as it has no useful result."
            )

        for element, other in ((left, right), (right, left)):
            if (
                element.conditions_fulfilled != ConditionFulfilledValue.NEUTRAL
                or other.conditions_fulfilled == ConditionFulfilledValue.NEUTRAL
            ):
                continue
            if self._is_neutral_with_format_constraints(element):
                # The element does not depend on any requirement constraint. So it always applies.
                return EvaluatedComposition(conditions_fulfilled=ConditionFulfilledValue.NEUTRAL)
            if getattr(element, "hint", None) is None:
                # Neither a hint nor a format constraint: a requirement constraint was evaluated as NEUTRAL.
                # That is an error of the evaluator and nothing that could be interpreted.
                raise InvalidExpressionError(
                    error_message=f"Combining a neutral element '{element}' with a boolean value {other} "
                    f"in an {composition} is not implemented as it has no useful result."
                )

        if composition == "or_composition":
            resulting_conditions_fulfilled = left.conditions_fulfilled | right.conditions_fulfilled
        elif composition == "xor_composition":
            resulting_conditions_fulfilled = left.conditions_fulfilled ^ right.conditions_fulfilled
        # resulting_conditions_fulfilled is never referenced before assignment when you obey the type hint
        # pylint:disable=possibly-used-before-assignment
        evaluated_composition = EvaluatedComposition(conditions_fulfilled=resulting_conditions_fulfilled)
        return evaluated_composition

    def or_composition(self, left: ConditionNode, right: ConditionNode) -> EvaluatedComposition:
        """Evaluates logical (inclusive) or_composition"""

        evaluated_composition = self._or_xor_composition(left, right, "or_composition")

        evaluated_composition.format_constraints_expression = (
            # todo: ask annika why the case of "invalid arguments" never happens here...
            FormatConstraintExpressionBuilder(left)  # type: ignore[arg-type]
            .lor(right)  # type: ignore[arg-type]
            .get_expression()
        )
        evaluated_composition.hint = (
            HintExpressionBuilder(getattr(left, "hint", None)).lor(getattr(right, "hint", None)).get_expression()
        )

        return evaluated_composition

    def xor_composition(self, left: ConditionNode, right: ConditionNode) -> EvaluatedComposition:
        """Evaluates exclusive xor_composition"""

        evaluated_composition = self._or_xor_composition(left, right, "xor_composition")

        evaluated_composition.format_constraints_expression = (
            # todo: ask annika why the case of "invalid arguments" never happens here...
            FormatConstraintExpressionBuilder(left)  # type: ignore[arg-type]
            .xor(right)  # type: ignore[arg-type]
            .get_expression()
        )
        evaluated_composition.hint = (
            HintExpressionBuilder(getattr(left, "hint", None)).xor(getattr(right, "hint", None)).get_expression()
        )

        return evaluated_composition

    def then_also_composition(
        self, left: TRCTransformerArgument, right: TRCTransformerArgument
    ) -> EvaluatedComposition:
        """
        Evaluates two conditions or compositions that stand next to each other without an operator.
        Typically, one of them consists of format constraints: If the other one is fulfilled (or neutral, like a hint),
        then also the format constraints have to be fulfilled.
        They are not evaluated here but only attached to the evaluated composition such that we keep a strict separation
        of the Mussfeldprüfung itself and the evaluation of format constraints on fields that have been marked
        obligatory by the (previously run) Mussfeldprüfung.
        (Things that are obligatory, are obligatory regardless of the format constraints.)

        Examples from the AHBs valid from 2026-10-01:
        - UTILTS AHB 1.1, p. 10: "X ([914] ∧ [937]) [532]", format constraints and a hint
        - PRICAT AHB 2.1, p. 15: "X ([909] ∧ [937]) (([521] ∧ [34]) ⊻ ([66] ∧ [57]))", both sides are compositions

        Regarding everything else, the missing operator has the same meaning as an "and".
        The AHBs also leave out operators that the "Allgemeine Festlegungen" require (6.1d, chapter 6.4.6, p. 61).
        They are read as "and", too, see https://github.com/Hochfrequenz/ahbicht/issues/922:
        - IFTSTA AHB 2.1, p. 44: "X [902] [906] ∧ [530]", two format constraints
        - IFTSTA AHB 2.1, p. 21: "X ([UB3] [26] ∧ ([521] ⊻ [522])) ⊻ ([931] [117])", [UB3] and a requirement constraint
        """
        evaluated_composition = self.and_composition(left, right)
        if evaluated_composition.conditions_fulfilled not in (
            ConditionFulfilledValue.FULFILLED,
            ConditionFulfilledValue.NEUTRAL,
        ):
            evaluated_composition.format_constraints_expression = None
        return evaluated_composition


def evaluate_requirement_constraint_tree(
    parsed_tree: Tree[Token], input_values: Mapping[str, TRCTransformerArgument]
) -> EvaluatedComposition:
    """
    Evaluates the tree built from the expressions with the help of the ConditionsTransformer.

    :param parsed_tree: Tree
    :param input_values: dict(condition_key, ConditionNode)
        :return: EvaluatedComposition
    """
    if not all(isinstance(input_value, ConditionNode) for input_value in input_values.values()):
        raise ValueError("Please make sure that the passed values are ConditionNodes.")
    if not all(
        isinstance(input_value, (RequirementConstraint, Hint, FormatConstraint))
        for input_value in input_values.values()
    ):
        raise ValueError("""Please make sure that the passed values are ConditionNodes \
of the type RequirementConstraint, Hint or FormatConstraint.""")
    try:
        result = RequirementConstraintTransformer(input_values).transform(parsed_tree)
    except VisitError as visit_err:
        raise visit_err.orig_exc from None

    return result  # type: ignore[no-any-return]


async def requirement_constraint_evaluation(
    condition_expression: str | Tree[Token],
    ahb_context: AhbContext,
) -> RequirementConstraintEvaluationResult:
    """
    Evaluation of the condition expression in regard to the requirement conditions (rc).
    The condition expression can either be a string that still needs to be parsed as condition expression or a tree
    that has already been parsed.
    :param ahb_context: AhbContext providing all evaluators and data
    """
    if isinstance(condition_expression, str):
        parsed_tree_rc: Tree[Token] = parse_condition_expression_to_tree(condition_expression)
    else:
        parsed_tree_rc = condition_expression

    # get all condition keys from tree
    all_condition_keys: list[str] = [t.value for t in parsed_tree_rc.scan_values(lambda v: isinstance(v, Token))]
    condition_node_builder = ConditionNodeBuilder(all_condition_keys, ahb_context=ahb_context)
    input_nodes = await condition_node_builder.requirement_content_evaluation_for_all_condition_keys()

    resulting_condition_node: EvaluatedComposition = evaluate_requirement_constraint_tree(parsed_tree_rc, input_nodes)

    requirement_constraints_fulfilled: bool | None = (
        resulting_condition_node.conditions_fulfilled == ConditionFulfilledValue.FULFILLED
    )
    requirement_is_conditional: bool | None = True
    if resulting_condition_node.conditions_fulfilled == ConditionFulfilledValue.NEUTRAL:  # pylint:disable=no-member
        requirement_constraints_fulfilled = True
        requirement_is_conditional = False
    if resulting_condition_node.conditions_fulfilled == ConditionFulfilledValue.UNKNOWN:  # pylint:disable=no-member
        # unknown_keys = [
        #    node_key
        #    for node_key, node_value in input_nodes.items()
        #    if isinstance(node_value, RequirementConstraint)
        #    and node_value.conditions_fulfilled == ConditionFulfilledValue.UNKNOWN
        # ]
        # a NotImplementedError was raised here in ahbicht<=v0.5.11
        # https://github.com/Hochfrequenz/ahbicht/issues/275
        requirement_constraints_fulfilled = None
        requirement_is_conditional = None

    format_constraints_expression = getattr(resulting_condition_node, "format_constraints_expression", None)
    if isinstance(resulting_condition_node, UnevaluatedFormatConstraint):
        format_constraints_expression = f"[{resulting_condition_node.condition_key}]"
    hints = getattr(resulting_condition_node, "hint", None)

    requirement_constraint_evaluation_result = RequirementConstraintEvaluationResult(
        requirement_constraints_fulfilled=requirement_constraints_fulfilled,
        hints=hints,
        format_constraints_expression=format_constraints_expression,
        requirement_is_conditional=requirement_is_conditional,
    )

    return requirement_constraint_evaluation_result
