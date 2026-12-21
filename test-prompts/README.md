# Test Prompt Fixtures

Manual prompt/analysis fixtures with a documented schema, validated by script.

## Files
- `analyze_cases.json` — resume/JD analysis cases (`resume_job_analyze_cases`).
- `cover_letter_cases.json` — cover-letter generation-input cases (`cover_letter_generation_cases`).
- `validate_fixtures.py` — schema/sanity validator (std lib only).

## Schema (v2)
Each file:
- `schema_version` (int), `kind` (string), `description` (string), `cases` (non-empty list)
- Analyze files also include `scoring_notes` and `scoring_rubric` (weights/source/assumptions).

Each case:
- `id` (string, unique across cases in the file)
- `input` (object) — inputs to the prompt/analyzer
- `expected` (object) — machine-checkable expectations
- `rationale` (string) — why the expected result holds (maps to scoring/grounding reasons)

### `resume_job_analyze_cases`
- `input`: `{ "resume": <resume object>, "job_description": <string> }`
- `expected`: `{ "match_label": <enum>, "score_min": 0-100, "score_max": 0-100, "rank": <1..N> }`
- Scoring is tolerance-based: `score_min/max` is a wide band (JD skill extraction is LLM/non-deterministic) and `rank` asserts relative ordering (1 = best). No exact numeric score asserted.

### `cover_letter_generation_cases`
- `input`: `{ "resume": <resume object>, "job_description": <string>, "company_name": <string>, "position_title": <string>, "hiring_manager_name"?: <string> }`
- `expected`: generation constraints (no gold letter text), e.g. `should_generate`, word-count bounds, must include name/company/role, must reference JD, must not include claims not in resume.
- `rationale` explains the grounding/quality constraints.

## Validate
```bash
python3 test-prompts/validate_fixtures.py
# or specific files
python3 test-prompts/validate_fixtures.py test-prompts/analyze_cases.json test-prompts/cover_letter_cases.json
```

The validator also accepts the legacy `analyze_cover_letter_fixtures.json` schema for backward compatibility.
