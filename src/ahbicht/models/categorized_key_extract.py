"""
Contains the CategorizedKeyExtract and a schema for (de)serialization.
"""

from itertools import product

from pydantic import BaseModel, Field, RootModel, constr

from ahbicht.models.condition_nodes import ConditionFulfilledValue, EvaluatedFormatConstraint
from ahbicht.models.content_evaluation_result import ContentEvaluationResult


# pylint: disable=too-few-public-methods,  unused-argument
class CategorizedKeyExtract(BaseModel):
    """
    A Categorized Key Extract contains those condition keys that are contained inside an expression.
    For expressions (that do not contain any unresolved package) it's possible to pre-generate all possible outcomes of
    a content evaluation. CategorizedKeyExtract is also the answer to the question:
    'Which information do I need to provide in a ContentEvaluationResult in order to evaluate a given expression?'
    """

    #: list of keys for which you'll need to provide hint texts in a ContentEvaluationResult
    hint_keys: list[str] = Field(default_factory=list)
    #: list of keys for which you'll need to provide EvaluatedFormatConstraints
    format_constraint_keys: list[str] = Field(default_factory=list)

    #: list of keys for which you'll need to provide ConditionFulfilledValues
    requirement_constraint_keys: list[str] = Field(default_factory=list)

    # for the valid-type ignore: https://stackoverflow.com/questions/67009123/how-can-mypy-accept-pydantics-constr-types

    #: list of packages that need to be resolved (additionally)
    package_keys: list[constr(pattern=r"^\d+P$")] = Field(default_factory=list)  # type: ignore[valid-type]

    #: a list of time conditions, if present
    time_condition_keys: list[constr(pattern=r"^UB(?:1|2|3)$")] = Field(  # type: ignore[valid-type]
        default_factory=list,
    )

    def _remove_duplicates(self) -> None:
        """
        remove duplicates from all lists
        """
        self.hint_keys = [*set(self.hint_keys)]
        self.format_constraint_keys = [*set(self.format_constraint_keys)]
        self.requirement_constraint_keys = [*set(self.requirement_constraint_keys)]
        self.package_keys = [*set(self.package_keys)]
        self.time_condition_keys = [*set(self.time_condition_keys)]

    def _sort_keys(self) -> None:
        """
        sort the keys in all lists in ascending order
        """
        self.hint_keys.sort(key=int)
        self.format_constraint_keys.sort(key=int)
        self.requirement_constraint_keys.sort(key=self._sort_repeat_key)
        self.package_keys.sort()
        self.time_condition_keys.sort()

    def _sort_repeat_key(self, item: str) -> tuple[int, ...]:
        """
        Custom sort key for requirement_constraint_keys to handle 'n..m' format.
        """
        if ".." in item:
            n, m = map(int, item.split(".."))
            return (n, m)
        return (int(item),)

    def __add__(self, other: "CategorizedKeyExtract") -> "CategorizedKeyExtract":
        """
        Joins both this and the other categorized key extract.
        The result returned contains all those keys (once) that are present in either one or both of the summands.
        Duplicates will be removed.
        :param other: another categorized key extract
        :return: a new categorized key extract with the keys from both summands (which will be left untouched)
        """
        result = CategorizedKeyExtract(
            hint_keys=self.hint_keys + other.hint_keys,
            requirement_constraint_keys=self.requirement_constraint_keys + other.requirement_constraint_keys,
            format_constraint_keys=self.format_constraint_keys + other.format_constraint_keys,
            package_keys=self.package_keys + other.package_keys,
            time_condition_keys=self.time_condition_keys + other.time_condition_keys,
        )
        result.sanitize()  # removes duplicates, sorts the keys
        return result

    def sanitize(self) -> None:
        """
        Sanitize the result (remove duplicates, sort keys)
        """
        self._remove_duplicates()
        self._sort_keys()

    def generate_possible_content_evaluation_results(self) -> list[ContentEvaluationResult]:
        """
        A categorized key extract allows generating nearly all possible content evaluation results,
        except for hints, error messages, resolving packages.
        The number of results is 2^(format constraints) * 3^(requirement constraints). Examples from the AHBs:
        ORDERS AHB 1.1b, p. 16, 17102, SG2 LOC DE3225 contains 8 requirement and 2 format constraints: 26244 results.
        REMADV AHB 1.0a, p. 18, 33003, SG7 FTX contains 24 requirement constraints, which is too many for this method.
        """
        if not self.format_constraint_keys and not self.requirement_constraint_keys:
            return []
        # dict.fromkeys removes duplicates and keeps the order
        fc_keys = list(dict.fromkeys(self.format_constraint_keys))
        rc_keys = list(dict.fromkeys(self.requirement_constraint_keys))
        # NEUTRAL is the state of hints and format constraints, never of a requirement constraint
        possible_rc_values = [value for value in ConditionFulfilledValue if value != ConditionFulfilledValue.NEUTRAL]
        # Each tuple of values assigns one value to each key. Without any keys, there is exactly one (empty) tuple.
        possible_fcs = product([True, False], repeat=len(fc_keys))
        possible_rcs = product(possible_rc_values, repeat=len(rc_keys))
        return [
            ContentEvaluationResult(
                hints={hint_key: f"Hinweis {hint_key}" for hint_key in self.hint_keys},
                format_constraints={
                    key: EvaluatedFormatConstraint(format_constraint_fulfilled=is_fulfilled)
                    for key, is_fulfilled in zip(fc_keys, fc_values, strict=True)
                },
                requirement_constraints=dict(zip(rc_keys, rc_values, strict=True)),
                packages={},  # is always empty because looping over all packages does not make sense in this context
            )
            for fc_values, rc_values in product(possible_fcs, possible_rcs)
        ]


CategorizedKeyExtracts = RootModel[list[CategorizedKeyExtract]]

__all__ = ["CategorizedKeyExtract", "CategorizedKeyExtracts"]
