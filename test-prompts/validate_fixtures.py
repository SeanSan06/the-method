"""Lightweight validation for the analyze/cover-letter test fixtures.

Usage:
    python test-prompts/validate_fixtures.py [path-to-fixtures.json]

Checks required keys, match-label enum values, score-range sanity
(min <= max, within 0-100), unique ids, and that expected score ranges
for different match labels never overlap.

Exits 0 when valid, 1 otherwise. Uses only the standard library.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_FIXTURE_PATH = Path(__file__).with_name("analyze_cover_letter_fixtures.json")

MATCH_LABELS = frozenset(
    {
        "VERY LOW MATCH",
        "LOW MATCH",
        "MEDIUM MATCH",
        "GOOD MATCH",
        "HIGH MATCH",
    }
)

REQUIRED_TOP_LEVEL = (
    "description",
    "version",
    "scoring_notes",
    "analyze_tests",
    "cover_letter_tests",
)
REQUIRED_ANALYZE_TEST = (
    "id",
    "match_label",
    "expected_score_min",
    "expected_score_max",
    "notes",
    "resume",
    "job_description",
)
REQUIRED_COVER_LETTER_TEST = ("id", "resume", "job_description")
OPTIONAL_COVER_LETTER_STRINGS = (
    "company_name",
    "position_title",
    "hiring_manager_name",
)
REQUIRED_RESUME = (
    "name",
    "email",
    "phone",
    "is_us_citizen",
    "links",
    "about_section",
    "education",
    "relevant_coursework",
    "experience",
    "projects",
    "skills",
)
REQUIRED_LINK = ("type", "url")
REQUIRED_EDUCATION = ("school", "major", "gpa", "start_year", "end_year")
REQUIRED_EXPERIENCE = (
    "company",
    "title",
    "location",
    "description",
    "start_date",
    "end_date",
)
REQUIRED_PROJECT = ("name", "description", "start_date", "end_date")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_required_keys(
    obj: dict, keys: tuple[str, ...], path: str, errors: list[str]
) -> None:
    for key in keys:
        if key not in obj:
            errors.append(f"{path}: missing required key '{key}'")


def _validate_field(
    obj: dict, key: str, path: str, errors: list[str], *, kind: str
) -> None:
    if key not in obj:
        return
    value = obj[key]
    if kind == "bool":
        if not isinstance(value, bool):
            errors.append(f"{path}.{key}: must be a boolean")
    elif kind == "number":
        if not _is_number(value):
            errors.append(f"{path}.{key}: must be a number")
    else:
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{path}.{key}: must be a non-empty string")


def _validate_string_list(obj: dict, key: str, path: str, errors: list[str]) -> None:
    if key not in obj:
        return
    value = obj[key]
    if not isinstance(value, list):
        errors.append(f"{path}.{key}: must be a list")
        return
    if not value:
        errors.append(f"{path}.{key}: must not be empty")
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            errors.append(f"{path}.{key}[{index}]: must be a non-empty string")


def _validate_record(
    record: Any,
    keys: tuple[str, ...],
    path: str,
    errors: list[str],
    *,
    flexible_keys: tuple[str, ...] = (),
) -> None:
    if not isinstance(record, dict):
        errors.append(f"{path}: must be an object")
        return
    _check_required_keys(record, keys, path, errors)
    for key in keys:
        if key not in record:
            continue
        if key in flexible_keys:
            value = record[key]
            if not (_is_number(value) or isinstance(value, str)):
                errors.append(f"{path}.{key}: must be a number or string")
        else:
            _validate_field(record, key, path, errors, kind="string")


def _validate_record_list(
    obj: dict,
    key: str,
    keys: tuple[str, ...],
    path: str,
    errors: list[str],
    *,
    flexible_keys: tuple[str, ...] = (),
) -> None:
    if key not in obj:
        return
    value = obj[key]
    if not isinstance(value, list):
        errors.append(f"{path}.{key}: must be a list")
        return
    for index, record in enumerate(value):
        _validate_record(
            record,
            keys,
            f"{path}.{key}[{index}]",
            errors,
            flexible_keys=flexible_keys,
        )


def _validate_resume(resume: Any, path: str, errors: list[str]) -> None:
    if not isinstance(resume, dict):
        errors.append(f"{path}: must be an object")
        return
    _check_required_keys(resume, REQUIRED_RESUME, path, errors)
    for key in ("name", "email", "phone", "about_section"):
        _validate_field(resume, key, path, errors, kind="string")
    _validate_field(resume, "is_us_citizen", path, errors, kind="bool")
    _validate_record_list(resume, "links", REQUIRED_LINK, path, errors)
    _validate_string_list(resume, "relevant_coursework", path, errors)
    _validate_string_list(resume, "skills", path, errors)
    _validate_record_list(
        resume,
        "education",
        REQUIRED_EDUCATION,
        path,
        errors,
        flexible_keys=("gpa", "start_year", "end_year"),
    )
    _validate_record_list(resume, "experience", REQUIRED_EXPERIENCE, path, errors)
    _validate_record_list(resume, "projects", REQUIRED_PROJECT, path, errors)


def _validate_match_label(test: dict, path: str, errors: list[str]) -> None:
    if "match_label" not in test:
        return
    label = test["match_label"]
    if not isinstance(label, str) or label not in MATCH_LABELS:
        allowed = ", ".join(sorted(MATCH_LABELS))
        errors.append(f"{path}.match_label: must be one of [{allowed}], got {label!r}")


def _validate_score_range(low: Any, high: Any, path: str, errors: list[str]) -> bool:
    valid = True
    if not _is_number(low):
        errors.append(f"{path}.expected_score_min: must be a number")
        valid = False
    if not _is_number(high):
        errors.append(f"{path}.expected_score_max: must be a number")
        valid = False
    if not valid:
        return False
    if not 0 <= low <= 100:
        errors.append(f"{path}.expected_score_min: must be within 0-100, got {low}")
        valid = False
    if not 0 <= high <= 100:
        errors.append(f"{path}.expected_score_max: must be within 0-100, got {high}")
        valid = False
    if low > high:
        errors.append(
            f"{path}: expected_score_min ({low}) must be <= "
            f"expected_score_max ({high})"
        )
        valid = False
    return valid


def _check_unique_id(value: Any, path: str, seen: set[str], errors: list[str]) -> None:
    if not isinstance(value, str) or not value.strip():
        return
    if value in seen:
        errors.append(f"{path}.id: duplicate id {value!r}")
    else:
        seen.add(value)


def _validate_no_cross_label_overlap(
    ranges: list[tuple[str, Any, float, float]], errors: list[str]
) -> None:
    for first in range(len(ranges)):
        id_a, label_a, low_a, high_a = ranges[first]
        for second in range(first + 1, len(ranges)):
            id_b, label_b, low_b, high_b = ranges[second]
            if label_a == label_b:
                continue
            if low_a <= high_b and low_b <= high_a:
                errors.append(
                    "score ranges overlap across different match labels: "
                    f"{id_a} ({label_a}) [{low_a}, {high_a}] and "
                    f"{id_b} ({label_b}) [{low_b}, {high_b}]"
                )


def _validate_analyze_tests(tests: Any, errors: list[str], seen_ids: set[str]) -> None:
    if not isinstance(tests, list) or not tests:
        errors.append("analyze_tests: must be a non-empty list")
        return

    ranges: list[tuple[str, Any, float, float]] = []
    for index, test in enumerate(tests):
        path = f"analyze_tests[{index}]"
        if not isinstance(test, dict):
            errors.append(f"{path}: must be an object")
            continue
        _check_required_keys(test, REQUIRED_ANALYZE_TEST, path, errors)
        _validate_field(test, "id", path, errors, kind="string")
        _validate_field(test, "notes", path, errors, kind="string")
        _validate_field(test, "job_description", path, errors, kind="string")
        _validate_match_label(test, path, errors)
        if "resume" in test:
            _validate_resume(test["resume"], f"{path}.resume", errors)
        _check_unique_id(test.get("id"), path, seen_ids, errors)

        low = test.get("expected_score_min")
        high = test.get("expected_score_max")
        if _validate_score_range(low, high, path, errors):
            ranges.append((test.get("id", path), test.get("match_label"), low, high))

    _validate_no_cross_label_overlap(ranges, errors)


def _validate_cover_letter_tests(
    tests: Any, errors: list[str], seen_ids: set[str]
) -> None:
    if not isinstance(tests, list) or not tests:
        errors.append("cover_letter_tests: must be a non-empty list")
        return

    for index, test in enumerate(tests):
        path = f"cover_letter_tests[{index}]"
        if not isinstance(test, dict):
            errors.append(f"{path}: must be an object")
            continue
        _check_required_keys(test, REQUIRED_COVER_LETTER_TEST, path, errors)
        _validate_field(test, "id", path, errors, kind="string")
        _validate_field(test, "job_description", path, errors, kind="string")
        for key in OPTIONAL_COVER_LETTER_STRINGS:
            _validate_field(test, key, path, errors, kind="string")
        if "resume" in test:
            _validate_resume(test["resume"], f"{path}.resume", errors)
        _check_unique_id(test.get("id"), path, seen_ids, errors)


def validate(data: Any) -> list[str]:
    """Return a list of human-readable validation errors (empty when valid)."""
    if not isinstance(data, dict):
        return ["<root>: fixture file must contain a JSON object"]

    errors: list[str] = []
    _check_required_keys(data, REQUIRED_TOP_LEVEL, "<root>", errors)

    if "version" in data and not (
        isinstance(data["version"], int) and not isinstance(data["version"], bool)
    ):
        errors.append("version: must be an integer")
    for key in ("description", "scoring_notes"):
        _validate_field(data, key, "<root>", errors, kind="string")

    seen_ids: set[str] = set()
    if "analyze_tests" in data:
        _validate_analyze_tests(data["analyze_tests"], errors, seen_ids)
    if "cover_letter_tests" in data:
        _validate_cover_letter_tests(data["cover_letter_tests"], errors, seen_ids)

    return errors


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0]) if args else DEFAULT_FIXTURE_PATH

    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        print(f"ERROR: cannot read {path}: {exc}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"ERROR: {path} is not valid JSON: {exc}", file=sys.stderr)
        return 1

    errors = validate(data)
    if errors:
        print(f"FAIL: {path} has {len(errors)} validation error(s):", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(f"OK: {path} is valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
