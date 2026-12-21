"""Validate test-prompt fixture cases.

Usage:
    python test-prompts/validate_fixtures.py [path ...]

Accepts schema v2 case files (analyze_cases.json / cover_letter_cases.json)
and legacy analyze_cover_letter_fixtures.json. With no args, validates the
default v2 files in the test-prompts directory.

Checks required keys, enum values, score-range sanity, unique ids, and
tolerance-based ranking for analyze cases. Cover-letter cases are validated
as generation-input fixtures with explicit expected constraints.

Exits 0 when valid, 1 otherwise. Uses only the standard library.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_FIXTURE_PATHS = (
    Path(__file__).with_name("analyze_cases.json"),
    Path(__file__).with_name("cover_letter_cases.json"),
)

MATCH_LABELS = frozenset({"VERY LOW MATCH", "LOW MATCH", "MEDIUM MATCH", "GOOD MATCH", "HIGH MATCH"})
ALLOWED_KINDS = {"resume_job_analyze_cases", "cover_letter_generation_cases"}

REQUIRED_ANALYZE_CASE = ("id", "input", "expected", "rationale")
REQUIRED_ANALYZE_INPUT = ("resume", "job_description")
REQUIRED_ANALYZE_EXPECTED = ("match_label", "score_min", "score_max", "rank")

REQUIRED_COVER_CASE = ("id", "input", "expected", "rationale")
REQUIRED_COVER_INPUT = ("resume", "job_description", "company_name", "position_title")
REQUIRED_COVER_EXPECTED = (
    "should_generate",
    "min_word_count",
    "max_word_count",
    "must_include_resume_name",
    "must_include_company_name",
    "must_include_position_title",
    "must_not_include_claims_not_in_resume",
    "must_reference_job_description",
)

# legacy schema support
LEGACY_TOP_LEVEL = ("description", "version", "scoring_notes", "scoring_rubric", "analyze_tests", "cover_letter_tests")
LEGACY_ANALYZE_TEST = ("id", "match_label", "expected_score_min", "expected_score_max", "expected_rank", "notes", "resume", "job_description")
LEGACY_COVER_TEST = ("id", "resume", "job_description")

REQUIRED_RESUME = ("name", "email", "phone", "is_us_citizen", "links", "about_section", "education", "relevant_coursework", "experience", "projects", "skills")
REQUIRED_LINK = ("type", "url")
REQUIRED_EDUCATION = ("school", "major", "gpa", "start_year", "end_year")
REQUIRED_EXPERIENCE = ("company", "title", "location", "description", "start_date", "end_date")
REQUIRED_PROJECT = ("name", "description", "start_date", "end_date")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_required_keys(obj: dict, keys: tuple[str, ...], path: str, errors: list[str]) -> None:
    for key in keys:
        if key not in obj:
            errors.append(f"{path}: missing required key '{key}'")


def _validate_field(obj: dict, key: str, path: str, errors: list[str], *, kind: str) -> None:
    if key not in obj:
        return
    value = obj[key]
    if kind == "bool":
        if not isinstance(value, bool):
            errors.append(f"{path}.{key}: must be a boolean")
    elif kind == "number":
        if not _is_number(value):
            errors.append(f"{path}.{key}: must be a number")
    elif kind == "int":
        if not (isinstance(value, int) and not isinstance(value, bool)):
            errors.append(f"{path}.{key}: must be an integer")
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


def _validate_record(record: Any, keys: tuple[str, ...], path: str, errors: list[str], *, flexible_keys: tuple[str, ...] = ()) -> None:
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


def _validate_record_list(obj: dict, key: str, keys: tuple[str, ...], path: str, errors: list[str], *, flexible_keys: tuple[str, ...] = ()) -> None:
    if key not in obj:
        return
    value = obj[key]
    if not isinstance(value, list):
        errors.append(f"{path}.{key}: must be a list")
        return
    for index, record in enumerate(value):
        _validate_record(record, keys, f"{path}.{key}[{index}]", errors, flexible_keys=flexible_keys)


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
    _validate_record_list(resume, "education", REQUIRED_EDUCATION, path, errors, flexible_keys=("gpa", "start_year", "end_year"))
    _validate_record_list(resume, "experience", REQUIRED_EXPERIENCE, path, errors)
    _validate_record_list(resume, "projects", REQUIRED_PROJECT, path, errors)


def _validate_match_label(obj: dict, path: str, errors: list[str]) -> None:
    if "match_label" not in obj:
        return
    label = obj["match_label"]
    if not isinstance(label, str) or label not in MATCH_LABELS:
        allowed = ", ".join(sorted(MATCH_LABELS))
        errors.append(f"{path}.match_label: must be one of [{allowed}], got {label!r}")


def _validate_score_range(low: Any, high: Any, path: str, errors: list[str]) -> bool:
    valid = True
    if not _is_number(low):
        errors.append(f"{path}.score_min: must be a number")
        valid = False
    if not _is_number(high):
        errors.append(f"{path}.score_max: must be a number")
        valid = False
    if not valid:
        return False
    if not 0 <= low <= 100:
        errors.append(f"{path}.score_min: must be within 0-100, got {low}")
        valid = False
    if not 0 <= high <= 100:
        errors.append(f"{path}.score_max: must be within 0-100, got {high}")
        valid = False
    if low > high:
        errors.append(f"{path}: score_min ({low}) must be <= score_max ({high})")
        valid = False
    return valid


def _check_unique_id(value: Any, path: str, seen: set[str], errors: list[str]) -> None:
    if not isinstance(value, str) or not value.strip():
        return
    if value in seen:
        errors.append(f"{path}.id: duplicate id {value!r}")
    else:
        seen.add(value)


def _validate_rank_order(rows: list[tuple[str, Any, float, float, int]], errors: list[str]) -> None:
    if not rows:
        return
    ranks = [r for *_, r in rows]
    if len(set(ranks)) != len(ranks):
        errors.append("cases: expected.rank values must be unique")
    expected = set(range(1, len(rows) + 1))
    if set(ranks) != expected:
        errors.append(f"cases: expected.rank values must be contiguous 1..{len(rows)}, got {sorted(ranks)}")
        return
    by_rank = {r: (id_, label, low, high) for id_, label, low, high, r in rows}
    for rank in range(1, len(rows)):
        better = by_rank[rank]
        worse = by_rank[rank + 1]
        if better[3] < worse[2]:
            errors.append(
                "rank/band inversion: "
                f"rank {rank} {better[0]} ({better[1]}) [{better[2]}, {better[3]}] is entirely below "
                f"rank {rank+1} {worse[0]} ({worse[1]}) [{worse[2]}, {worse[3]}]"
            )
        if better[2] < worse[2] and better[3] < worse[3]:
            better_mid = (better[2] + better[3]) / 2
            worse_mid = (worse[2] + worse[3]) / 2
            if better_mid < worse_mid:
                errors.append(
                    "rank/band mismatch: "
                    f"rank {rank} {better[0]} midpoint {better_mid} is below rank {rank+1} {worse[0]} midpoint {worse_mid}"
                )


def _validate_rubric(data: dict, errors: list[str]) -> None:
    if "scoring_rubric" not in data:
        return
    rubric = data["scoring_rubric"]
    if not isinstance(rubric, dict):
        errors.append("scoring_rubric: must be an object")
        return
    for k in ("source", "weights", "required_vs_nice_to_have", "leadership_weight"):
        if k not in rubric:
            errors.append(f"scoring_rubric: missing required key '{k}'")
    if "weights" in rubric:
        w = rubric["weights"]
        if not isinstance(w, dict):
            errors.append("scoring_rubric.weights: must be an object")
        else:
            for wk in ("content_relevance_tfidf", "skills_overlap", "experience"):
                if wk not in w:
                    errors.append(f"scoring_rubric.weights: missing required key '{wk}'")
                elif not _is_number(w[wk]):
                    errors.append(f"scoring_rubric.weights.{wk}: must be a number")
            nums = [w[k] for k in ("content_relevance_tfidf", "skills_overlap", "experience") if _is_number(w.get(k))]
            if len(nums) == 3 and abs(sum(nums) - 1.0) > 0.02:
                errors.append(f"scoring_rubric.weights: must sum to ~1.0, got {sum(nums)}")


def _validate_analyze_case(case: Any, path: str, errors: list[str], seen_ids: set[str]) -> tuple[str, Any, float, float, int] | None:
    if not isinstance(case, dict):
        errors.append(f"{path}: must be an object")
        return None
    _check_required_keys(case, REQUIRED_ANALYZE_CASE, path, errors)
    _validate_field(case, "id", path, errors, kind="string")
    _validate_field(case, "rationale", path, errors, kind="string")
    _check_unique_id(case.get("id"), path, seen_ids, errors)

    inp = case.get("input")
    if isinstance(inp, dict):
        _check_required_keys(inp, REQUIRED_ANALYZE_INPUT, f"{path}.input", errors)
        _validate_field(inp, "job_description", f"{path}.input", errors, kind="string")
        if "resume" in inp:
            _validate_resume(inp["resume"], f"{path}.input.resume", errors)
    elif "input" in case:
        errors.append(f"{path}.input: must be an object")

    exp = case.get("expected")
    if not isinstance(exp, dict):
        if "expected" in case:
            errors.append(f"{path}.expected: must be an object")
        return None
    _check_required_keys(exp, REQUIRED_ANALYZE_EXPECTED, f"{path}.expected", errors)
    _validate_match_label(exp, f"{path}.expected", errors)
    rank = exp.get("rank")
    if "rank" in exp and not (isinstance(rank, int) and not isinstance(rank, bool) and rank >= 1):
        errors.append(f"{path}.expected.rank: must be a positive integer")
    # score range uses score_min/max keys
    low = exp.get("score_min")
    high = exp.get("score_max")
    valid = _validate_score_range(low, high, f"{path}.expected", errors)
    if valid and isinstance(rank, int) and not isinstance(rank, bool):
        return (case.get("id", path), exp.get("match_label"), low, high, rank)
    return None


def _validate_cover_case(case: Any, path: str, errors: list[str], seen_ids: set[str]) -> None:
    if not isinstance(case, dict):
        errors.append(f"{path}: must be an object")
        return
    _check_required_keys(case, REQUIRED_COVER_CASE, path, errors)
    _validate_field(case, "id", path, errors, kind="string")
    _validate_field(case, "rationale", path, errors, kind="string")
    _check_unique_id(case.get("id"), path, seen_ids, errors)

    inp = case.get("input")
    if isinstance(inp, dict):
        _check_required_keys(inp, REQUIRED_COVER_INPUT, f"{path}.input", errors)
        for key in ("job_description", "company_name", "position_title"):
            _validate_field(inp, key, f"{path}.input", errors, kind="string")
        if "hiring_manager_name" in inp:
            _validate_field(inp, "hiring_manager_name", f"{path}.input", errors, kind="string")
        if "resume" in inp:
            _validate_resume(inp["resume"], f"{path}.input.resume", errors)
    elif "input" in case:
        errors.append(f"{path}.input: must be an object")

    exp = case.get("expected")
    if isinstance(exp, dict):
        _check_required_keys(exp, REQUIRED_COVER_EXPECTED, f"{path}.expected", errors)
        for key in ("should_generate", "must_include_resume_name", "must_include_company_name", "must_include_position_title", "must_not_include_claims_not_in_resume", "must_reference_job_description"):
            _validate_field(exp, key, f"{path}.expected", errors, kind="bool")
        _validate_field(exp, "min_word_count", f"{path}.expected", errors, kind="int")
        _validate_field(exp, "max_word_count", f"{path}.expected", errors, kind="int")
        mn = exp.get("min_word_count")
        mx = exp.get("max_word_count")
        if isinstance(mn, int) and isinstance(mx, int) and mn > mx:
            errors.append(f"{path}.expected: min_word_count ({mn}) must be <= max_word_count ({mx})")
    elif "expected" in case:
        errors.append(f"{path}.expected: must be an object")


def _validate_v2(data: dict, errors: list[str]) -> None:
    for key in ("schema_version", "kind", "description", "cases"):
        if key not in data:
            errors.append(f"<root>: missing required key '{key}'")
    _validate_field(data, "schema_version", "<root>", errors, kind="int")
    _validate_field(data, "kind", "<root>", errors, kind="string")
    _validate_field(data, "description", "<root>", errors, kind="string")
    kind = data.get("kind")
    if isinstance(kind, str) and kind not in ALLOWED_KINDS:
        errors.append(f"kind: must be one of {sorted(ALLOWED_KINDS)}, got {kind!r}")
    if "scoring_notes" in data:
        _validate_field(data, "scoring_notes", "<root>", errors, kind="string")
    _validate_rubric(data, errors)

    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        errors.append("cases: must be a non-empty list")
        return
    seen: set[str] = set()
    if kind == "resume_job_analyze_cases":
        rows = []
        for i, case in enumerate(cases):
            row = _validate_analyze_case(case, f"cases[{i}]", errors, seen)
            if row:
                rows.append(row)
        _validate_rank_order(rows, errors)
    elif kind == "cover_letter_generation_cases":
        for i, case in enumerate(cases):
            _validate_cover_case(case, f"cases[{i}]", errors, seen)


def _validate_legacy(data: dict, errors: list[str]) -> None:
    _check_required_keys(data, LEGACY_TOP_LEVEL, "<root>", errors)
    if "version" in data and not (isinstance(data["version"], int) and not isinstance(data["version"], bool)):
        errors.append("version: must be an integer")
    for key in ("description", "scoring_notes"):
        _validate_field(data, key, "<root>", errors, kind="string")
    _validate_rubric(data, errors)
    seen: set[str] = set()
    tests = data.get("analyze_tests")
    if isinstance(tests, list):
        rows = []
        for index, test in enumerate(tests):
            path = f"analyze_tests[{index}]"
            if not isinstance(test, dict):
                errors.append(f"{path}: must be an object")
                continue
            _check_required_keys(test, LEGACY_ANALYZE_TEST, path, errors)
            _validate_field(test, "id", path, errors, kind="string")
            _validate_field(test, "notes", path, errors, kind="string")
            _validate_field(test, "job_description", path, errors, kind="string")
            _validate_match_label(test, path, errors)
            if "resume" in test:
                _validate_resume(test["resume"], f"{path}.resume", errors)
            _check_unique_id(test.get("id"), path, seen, errors)
            low = test.get("expected_score_min")
            high = test.get("expected_score_max")
            rank = test.get("expected_rank")
            if "expected_rank" in test and not (isinstance(rank, int) and not isinstance(rank, bool) and rank >= 1):
                errors.append(f"{path}.expected_rank: must be a positive integer")
            ok = True
            if not _is_number(low):
                errors.append(f"{path}.expected_score_min: must be a number"); ok = False
            if not _is_number(high):
                errors.append(f"{path}.expected_score_max: must be a number"); ok = False
            if ok:
                if not 0 <= low <= 100: errors.append(f"{path}.expected_score_min: must be within 0-100, got {low}"); ok=False
                if not 0 <= high <= 100: errors.append(f"{path}.expected_score_max: must be within 0-100, got {high}"); ok=False
                if low > high: errors.append(f"{path}: expected_score_min ({low}) must be <= expected_score_max ({high})"); ok=False
            if ok and isinstance(rank, int) and not isinstance(rank, bool):
                rows.append((test.get("id", path), test.get("match_label"), low, high, rank))
        _validate_rank_order(rows, errors)
    elif "analyze_tests" in data:
        errors.append("analyze_tests: must be a list")
    cover = data.get("cover_letter_tests")
    if isinstance(cover, list):
        for index, test in enumerate(cover):
            path = f"cover_letter_tests[{index}]"
            if not isinstance(test, dict):
                errors.append(f"{path}: must be an object"); continue
            _check_required_keys(test, LEGACY_COVER_TEST, path, errors)
            _validate_field(test, "id", path, errors, kind="string")
            _validate_field(test, "job_description", path, errors, kind="string")
            if "resume" in test:
                _validate_resume(test["resume"], f"{path}.resume", errors)
            _check_unique_id(test.get("id"), path, seen, errors)
    elif "cover_letter_tests" in data:
        errors.append("cover_letter_tests: must be a list")


def validate(data: Any) -> list[str]:
    if not isinstance(data, dict):
        return ["<root>: fixture file must contain a JSON object"]
    errors: list[str] = []
    if "cases" in data and "kind" in data:
        _validate_v2(data, errors)
    elif "analyze_tests" in data or "cover_letter_tests" in data:
        _validate_legacy(data, errors)
    else:
        errors.append("<root>: unrecognized fixture schema (expected v2 'kind'+'cases' or legacy analyze/cover_letter tests)")
    return errors


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    paths = [Path(a) for a in args] if args else list(DEFAULT_FIXTURE_PATHS)
    failed = False
    for path in paths:
        try:
            with path.open(encoding="utf-8") as handle:
                data = json.load(handle)
        except OSError as exc:
            print(f"ERROR: cannot read {path}: {exc}", file=sys.stderr)
            failed = True
            continue
        except json.JSONDecodeError as exc:
            print(f"ERROR: {path} is not valid JSON: {exc}", file=sys.stderr)
            failed = True
            continue
        errors = validate(data)
        if errors:
            print(f"FAIL: {path} has {len(errors)} validation error(s):", file=sys.stderr)
            for error in errors:
                print(f"  - {error}", file=sys.stderr)
            failed = True
        else:
            kind = data.get("kind", "legacy")
            count = len(data.get("cases", data.get("analyze_tests", []))) if isinstance(data, dict) else 0
            extra = f" ({count} cases)" if "cases" in data else ""
            print(f"OK: {path} [{kind}]{extra}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
