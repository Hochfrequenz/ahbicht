import asyncio
from itertools import product
from typing import Any

from lark import Token, Tree

from ahbicht.expressions.ahb_expression_parser import _parser as ahb_expr_parser
from ahbicht.expressions.ahb_expression_parser import parse_ahb_expression_to_single_requirement_indicator_expressions
from ahbicht.expressions.condition_expression_parser import _parser as cond_expr_parser
from ahbicht.expressions.condition_expression_parser import parse_condition_expression_to_tree


class TestCaching:
    """
    Tests the caching capabilities of both ahb and condition expression parsers
    """

    def test_ahb_expression_cache_sync(self, mocker: Any) -> None:
        ahb_expression = "Muss [3] U [4]"
        parse_spy = mocker.spy(ahb_expr_parser, "parse")
        tree_instances: list[Tree[Token]] = []
        number_of_calls: int = 100
        for _ in range(number_of_calls):
            tree_instance = parse_ahb_expression_to_single_requirement_indicator_expressions(ahb_expression)
            tree_instances.append(tree_instance)
        parse_spy.assert_called_once_with(ahb_expression)
        # The following assertion is to make sure that each cached call actually returns a new instance of a lark tree.
        # We do not want the same instance to be returned and eventually be modified over and over again.
        number_of_distinct_instances: int = (
            len(tree_instances)
            * len(tree_instances)
            // len([1 for x, y in product(tree_instances, tree_instances) if x is y])
        )
        assert number_of_distinct_instances == number_of_calls

    async def test_ahb_expression_cache_async(self, mocker: Any) -> None:
        ahb_expression = "Muss [5] U [6]"
        parse_spy = mocker.spy(ahb_expr_parser, "parse")

        async def parsing_task() -> None:
            parse_ahb_expression_to_single_requirement_indicator_expressions(ahb_expression)

        tasks = [parsing_task() for _ in range(100)]
        await asyncio.gather(*tasks)
        parse_spy.assert_called_once_with(ahb_expression)

    def test_condition_expression_cache_sync(self, mocker: Any) -> None:
        cond_expression = "[1] U [2]"
        parse_spy = mocker.spy(cond_expr_parser, "parse")
        tree_instances: list[Tree[Token]] = []
        number_of_calls: int = 100
        for _ in range(number_of_calls):
            tree_instance = parse_condition_expression_to_tree(cond_expression)
            tree_instances.append(tree_instance)
        parse_spy.assert_called_once_with(cond_expression)
        number_of_distinct_instances: int = (
            len(tree_instances)
            * len(tree_instances)
            // len([1 for x, y in product(tree_instances, tree_instances) if x is y])
        )
        assert number_of_distinct_instances == number_of_calls

    async def test_condition_expression_cache_async(self, mocker: Any) -> None:
        # test expression has to be different from the cond_expression in the sync test case because the tests interfere
        cond_expression = "[3] U [4]"
        parse_spy = mocker.spy(cond_expr_parser, "parse")

        async def parsing_task() -> None:
            parse_condition_expression_to_tree(cond_expression)

        tasks = [parsing_task() for _ in range(100)]
        await asyncio.gather(*tasks)
        parse_spy.assert_called_once_with(cond_expression)

    def test_cache_is_large_enough_for_one_format_version(self, mocker: Any) -> None:
        """
        The AHBs of format version FV2610 contain about 1,600 different expressions.
        If the cache was smaller than that, looping over all of them repeatedly would never hit the cache.
        """
        ahb_parse_spy = mocker.spy(ahb_expr_parser, "parse")
        condition_parse_spy = mocker.spy(cond_expr_parser, "parse")
        expressions = [f"[{first}] U [{second}]" for first, second in product(range(1, 41), range(101, 151))]
        for _ in range(2):
            for expression in expressions:
                parse_ahb_expression_to_single_requirement_indicator_expressions(f"Muss {expression}")
                parse_condition_expression_to_tree(expression)
        assert ahb_parse_spy.call_count == len(expressions)
        assert condition_parse_spy.call_count == len(expressions)
