"""
Evaluators are classes that evaluate AHB conditions, meaning: Based on a condition key and a message they return either
FULFILLED (true), UNFULFILLED (false) or NEUTRAL (None). Their results are used as input for the condition validation of
the entire message.
"""

import inspect
import logging
import re
from abc import ABC
from collections.abc import Callable
from typing import Any, ClassVar

from efoli import EdifactFormat, EdifactFormatVersion

# pylint: disable=too-few-public-methods


class Evaluator(ABC):  # subclasses are discovered via evaluate_<condition_key> naming, not abstractmethod
    """
    Base of all evaluators.
    To implement a content_evaluation create or update an inheriting class that has edifact_format and
    edifact_format_version set accordingly. Then create a method named "evaluate_123" where "123" is the condition key
    of the condition it evaluates.
    """

    # define some common attributes. They will be needed to find the correct validator for each use case.
    edifact_format: EdifactFormat = NotImplementedError(  # type: ignore[assignment]
        "The inheriting class needs to define a format to which it is applicable."
    )

    edifact_format_version: EdifactFormatVersion = NotImplementedError(  # type: ignore[assignment]
        "The inheriting class needs to define a format version."
    )
    _evaluation_method_name_pattern = re.compile(r"^evaluate_(?P<condition_key>\d+)$")
    _evaluation_method_names: ClassVar[dict[str, str]]  # is set by _get_evaluation_method_names

    def __init__(self) -> None:
        """
        initializes a cache with all evaluation methods defined in the (child) class
        """
        self._evaluation_methods: dict[str, Callable[..., Any]] = {}
        self.logger: logging.Logger = logging.getLogger(self.__module__)
        self.logger.setLevel(logging.DEBUG)
        for condition_key, method_name in self._get_evaluation_method_names().items():
            method = getattr(self, method_name, None)  # None, if the method has been removed from the class meanwhile
            if inspect.ismethod(method):
                self._evaluation_methods[condition_key] = method
        self.logger.info(
            "Instantiated %s and found %i evaluation methods", self.__class__.__name__, len(self._evaluation_methods)
        )

    @classmethod
    def _get_evaluation_method_names(cls) -> dict[str, str]:
        """
        Maps the condition keys to the names of the methods that evaluate them, e.g. "59" to "evaluate_59".
        A class is only searched once, when its first instance is created. Searching it takes longer than
        everything else that happens when an evaluator is created, and the result is the same for all its instances.
        """
        # Look into the __dict__ of exactly this class, because getattr would also find the names of a parent class.
        names: dict[str, str] | None = cls.__dict__.get("_evaluation_method_names")
        if names is None:
            matches = (Evaluator._evaluation_method_name_pattern.match(name) for name in dir(cls))
            names = {match["condition_key"]: match.string for match in matches if match}
            cls._evaluation_method_names = names
        return names

    def get_evaluation_method(self, condition_key: str) -> Callable[..., Any] | None:
        """
        Returns the method that evaluates the condition with key condition_key
        :param condition_key: unique key of the condition, e.g. "59"
        :return: The method that can be used for content_evaluation; None if no such method is implemented.
        """
        if condition_key in self._evaluation_methods:
            return self._evaluation_methods[condition_key]
        return None
