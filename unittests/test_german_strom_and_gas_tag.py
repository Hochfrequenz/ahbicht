"""
Tests the evaluation of the start/end of a German Strom- or Gastag.
"""

from datetime import datetime, timedelta, timezone

import pytest

from ahbicht.content_evaluation.german_strom_and_gas_tag import (
    berlin,
    has_no_utc_offset,
    is_gastag_limit,
    is_stromtag_limit,
    parse_as_datetime,
)
from ahbicht.models.condition_nodes import EvaluatedFormatConstraint


class TestGermanStromAndGasTag:
    @pytest.mark.parametrize(
        "dt_string, expected_datetime",
        [
            pytest.param(
                "2019-12-31T23:00:00+01:00", datetime(2019, 12, 31, 23, 0, 0, tzinfo=timezone(timedelta(seconds=3600)))
            ),
            pytest.param("2022-01-01T00:00:00+00:00", datetime(2022, 1, 1, 0, 0, 0, tzinfo=timezone.utc)),
            pytest.param("2022-01-01T00:00:00Z", datetime(2022, 1, 1, 0, 0, 0, tzinfo=timezone.utc)),
            pytest.param("2021-12-31T23:00:00-01:00", datetime(2022, 1, 1, 0, 0, 0, tzinfo=timezone.utc)),
            pytest.param("202201110011+00", datetime(2022, 1, 11, 0, 11, 0, tzinfo=timezone.utc)),
            pytest.param("20220101000010+00", datetime(2022, 1, 1, 0, 0, 10, tzinfo=timezone.utc)),
        ],
    )
    def test_successful_parsing(self, dt_string: str, expected_datetime: datetime) -> None:
        actual, error = parse_as_datetime(dt_string)
        assert error is None
        assert actual == expected_datetime

    @pytest.mark.parametrize(
        "dt_string, expected_error_msg",
        [
            pytest.param("2019-12-31T00:00:00", "Neither offset nor timezone was given"),
            pytest.param("2019-12-31T25:00:00+00:00", "hour must be in 0..23"),
            pytest.param("foo", "Invalid isoformat string"),
            pytest.param("", "empty or None"),
            pytest.param("2025", "EDIFACT time string cannot be parsed as datetime 2025 as it is of format CCYY."),
            pytest.param("202501", "EDIFACT time string cannot be parsed as datetime 202501"),
            pytest.param("202501010010", "Neither offset nor timezone was given"),
            pytest.param("20250101001010", "Neither offset nor timezone was given"),
            pytest.param("03", "EDIFACT time string cannot be parsed as datetime 03 as it is of format MM."),
            pytest.param("10TQ", "EDIFACT time string cannot be parsed as datetime 10TQ as it is of format ZZRB."),
            pytest.param(
                "10011203", "EDIFACT time string cannot be parsed as datetime 10011203 as it is of format MMWWMMWW."
            ),
        ],
    )
    def test_errornous_parsing(self, dt_string: str, expected_error_msg: str) -> None:
        actual, error = parse_as_datetime(dt_string)
        assert actual is None
        assert error is not None
        assert error.format_constraint_fulfilled is False
        assert expected_error_msg in error.error_message  # type: ignore[operator]

    @pytest.mark.parametrize(
        "dt, expected_is_start_or_end_of_german_stromtag",
        [
            pytest.param(datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc), False),
            pytest.param(datetime(2019, 12, 31, 23, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime(2019, 12, 31, 22, 0, 0, tzinfo=timezone.utc), False),
            pytest.param(datetime(2010, 1, 1, 0, 0, 0, tzinfo=berlin), True),
            pytest.param(datetime(2010, 1, 1, 0, 0, 0, tzinfo=timezone(timedelta(seconds=3600))), True),
            pytest.param(datetime(2022, 3, 26, 23, 0, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime.fromisoformat("2022-03-27T00:00:00+01:00"), True),
            pytest.param(datetime.fromisoformat("2022-03-27T00:00:00+02:00"), False),
            pytest.param(datetime(2022, 3, 27, 22, 0, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime.fromisoformat("2022-03-28T00:00:00+02:00"), True),
            pytest.param(datetime(2022, 10, 29, 22, 0, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime.fromisoformat("2022-10-30T00:00:00+02:00"), True),
            pytest.param(datetime(2022, 10, 30, 23, 0, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime.fromisoformat("2022-10-31T00:00:00+01:00"), True),
            pytest.param(datetime.fromisoformat("2022-10-31T00:00:00+02:00"), False),
            pytest.param(datetime.fromisoformat("2022-10-29T12:00:00-10:00"), True, id="Hawaii, German DST"),
            pytest.param(datetime.fromisoformat("2022-10-30T13:00:00-10:00"), True, id="Hawaii, German standard time"),
            pytest.param(datetime.fromisoformat("2022-10-30T07:00:00+09:00"), True, id="Tokyo, German DST"),
            pytest.param(datetime.fromisoformat("2022-10-31T08:00:00+09:00"), True, id="Tokyo, German standard time"),
        ],
    )
    def test_stromtag(self, dt: datetime, expected_is_start_or_end_of_german_stromtag: bool) -> None:
        actual = is_stromtag_limit(dt)
        assert actual == expected_is_start_or_end_of_german_stromtag

    @pytest.mark.parametrize(
        "dt, expected_is_start_or_end_of_german_gastag",
        [
            pytest.param(datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc), False),
            pytest.param(datetime(2020, 1, 1, 5, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime(2020, 1, 1, 4, 0, 0, tzinfo=timezone.utc), False),
            pytest.param(datetime(2022, 3, 26, 5, 0, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime.fromisoformat("2022-03-26T06:00:00+01:00"), True),
            pytest.param(datetime.fromisoformat("2022-03-27T04:00:00+02:00"), False),
            pytest.param(datetime(2022, 3, 27, 4, 0, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime.fromisoformat("2022-03-27T06:00:00+02:00"), True),
            pytest.param(datetime(2022, 10, 29, 4, 0, 0, 0, tzinfo=timezone.utc), True),
            pytest.param(datetime.fromisoformat("2022-10-30T06:00:00+01:00"), True),
            pytest.param(datetime.fromisoformat("2022-10-30T06:00:00+02:00"), False),
            pytest.param(datetime.fromisoformat("2022-10-29T19:00:00-10:00"), True, id="Hawaii, German DST"),
            pytest.param(datetime.fromisoformat("2022-10-30T19:00:00-10:00"), True, id="Hawaii, German standard time"),
            pytest.param(datetime.fromisoformat("2022-10-29T09:45:00+05:45"), True, id="Nepal, German DST"),
            pytest.param(datetime.fromisoformat("2022-10-30T10:45:00+05:45"), True, id="Nepal, German standard time 1"),
            pytest.param(datetime.fromisoformat("2022-10-31T10:45:00+05:45"), True, id="Nepal, German standard time 2"),
        ],
    )
    def test_gastag(self, dt: datetime, expected_is_start_or_end_of_german_gastag: bool) -> None:
        actual = is_gastag_limit(dt)
        assert actual == expected_is_start_or_end_of_german_gastag

    @pytest.mark.parametrize(
        "dt_string, expected_result",
        [
            pytest.param(
                "202607010000+00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="midnight UTC",
            ),
            pytest.param(
                "202607012200+00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="22:00 UTC (German summer Stromtag boundary)",
            ),
            pytest.param(
                "202601012300+00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="23:00 UTC (German winter Stromtag boundary)",
            ),
            pytest.param(
                "202607010400+00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="04:00 UTC (German summer Gastag boundary)",
            ),
            pytest.param(
                "202601010500+00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="05:00 UTC (German winter Gastag boundary)",
            ),
            pytest.param(
                "202607011315+00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="arbitrary time 13:15 UTC (EDIFACT 303)",
            ),
            pytest.param(
                "20260701131542+00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="arbitrary time with seconds 13:15:42 UTC (EDIFACT 304)",
            ),
            pytest.param(
                "2026-07-01T13:15:00+00:00",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="ISO 8601 +00:00",
            ),
            pytest.param(
                "2026-07-01T13:15:00Z",
                EvaluatedFormatConstraint(format_constraint_fulfilled=True, error_message=None),
                id="ISO 8601 Z",
            ),
            pytest.param(
                "202607010000+02",
                EvaluatedFormatConstraint(
                    format_constraint_fulfilled=False,
                    error_message="The provided date time '202607010000+02' has a UTC offset of +02:00.",
                ),
                id="EDIFACT +02 offset",
            ),
            pytest.param(
                "202607010200+02",
                EvaluatedFormatConstraint(
                    format_constraint_fulfilled=False,
                    error_message="The provided date time '202607010200+02' has a UTC offset of +02:00.",
                ),
                id="EDIFACT +02 offset at midnight UTC",
            ),
            pytest.param(
                "202607010000-03",
                EvaluatedFormatConstraint(
                    format_constraint_fulfilled=False,
                    error_message="The provided date time '202607010000-03' has a UTC offset of -03:00.",
                ),
                id="EDIFACT negative -03 offset",
            ),
            pytest.param(
                "2022-12-31T16:00:00-08:00",
                EvaluatedFormatConstraint(
                    format_constraint_fulfilled=False,
                    error_message="The provided date time '2022-12-31T16:00:00-08:00' has a UTC offset of -08:00.",
                ),
                id="ISO 8601 -08:00 offset",
            ),
            pytest.param(
                "2022-01-01T01:00:00+01:00",
                EvaluatedFormatConstraint(
                    format_constraint_fulfilled=False,
                    error_message="The provided date time '2022-01-01T01:00:00+01:00' has a UTC offset of +01:00.",
                ),
                id="ISO 8601 +01:00 offset",
            ),
            pytest.param(
                "2022-10-29T09:45:00+05:45",
                EvaluatedFormatConstraint(
                    format_constraint_fulfilled=False,
                    error_message="The provided date time '2022-10-29T09:45:00+05:45' has a UTC offset of +05:45.",
                ),
                id="ISO 8601 +05:45 sub-hour offset",
            ),
            pytest.param(
                "202607011315",
                EvaluatedFormatConstraint(
                    format_constraint_fulfilled=False,
                    error_message="Neither offset nor timezone was given: '202607011315'",
                ),
                id="missing offset",
            ),
        ],
    )
    def test_has_no_utc_offset(self, dt_string: str, expected_result: EvaluatedFormatConstraint) -> None:
        assert has_no_utc_offset(dt_string) == expected_result
