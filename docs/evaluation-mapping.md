# Acceptance report

Local validation used Python 3.12, Node 24, the offline provider, a mocked Google SDK call, an isolated SQLite database for tests and the actual built application for browser and HTTP checks.

| Acceptance check | Result | How to verify |
|---|---|---|
| Supported claims, answers and goals cite existing evidence | Pass | backend/tests/test_grounding.py rejects empty and invented links. test_analysis.py checks the sample. test_versions.py and test_resilience.py check plan links. Abstentions contain no factual claim or invented citation. |
| Thin and missing evidence is explicit | Pass | test_grounding.py, test_analysis.py and test_qa.py cover the confidence cap, July gap and unsupported answers. frontend/src/workflow.test.tsx checks the badge. |
| Which months drained me most, and why? | Pass | test_qa.py and scripts/smoke.py. The browser showed three low-energy mentions in March, two in September and one in April with expandable notes. |
| Challenges preserve versions and allow disagreement | Pass | test_versions.py exercises defended, needs_more_evidence, revised and pin selection. test_edges.py checks a travel revision reaches the plan while staying out of the story. |
| Plan links and capacity | Pass | test_versions.py checks citations and protected March. test_resilience.py rejects invented insight IDs and a fully protected quarter. |
| Private material excluded from story and downloads | Pass | test_privacy.py tests planted markers, normalized matches and repeated leaks. test_api.py verifies Markdown and HTML. test_edges.py covers an all-private year. |
| Secrets stay on the backend | Pass for tested paths | test_gemini.py checks that logs contain token counts and omit the mock key and text. Static scans found no common key patterns in project code or bundles and no Gemini environment key in the bundle. |
| Malformed, oversized and adversarial input | Pass | test_ingest.py, test_model.py and test_api.py check binary and oversized content, prompt delimiters, formula prefixes, script escaping, invalid requests, origin and rate controls. |
| Session isolation and deletion | Pass | test_api.py replaces the session cookie and checks reads, writes and exports. test_storage.py checks stale writes and TTL. |
| Ruff, strict mypy, ESLint, TypeScript, Vitest, pytest and frontend production build | Pass | 25 Python tests, 94.92% application statement coverage, four frontend tests. Strict mypy includes application and tests. GNU Make ran lint, test and build successfully. |
| Keyboard and accessibility | Pass for automated checks | frontend/src/workflow.test.tsx exercises keyboard activation, a private paste and axe checks on the upload panel. Desktop and phone layout inspected. jsdom color contrast checks are disabled. No full WCAG certification. |
| Docker one-command run | Unverified locally | Docker is unavailable on the evaluation workstation. Dockerfile, compose.yaml and the compose job in .github/workflows/ci.yml build the image and run scripts/smoke.py. The same script passed against native Uvicorn. |
| README walkthrough | Pass in demo mode | scripts/smoke.py covers a fresh session from sample load through export and deletion. The browser walkthrough confirmed counts, insights, streamed answers, scheduling, omission summary and share preview. |
| Live Gemini quality and availability | Unverified locally | No API key was available. test_gemini.py checks SDK configuration, schema handling, retry, failure and routing with mocked network responses. |
| Dependency checks | Pass at local audit time | npm audit and pip-audit on the pinned lists reported no known vulnerabilities. CI repeats the audits. |

The source ZIP excludes local data, the virtual environment, installed packages, generated frontend assets and real environment files. Build from the lockfiles using the README.

