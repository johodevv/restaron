# Security remediation verification

Scope: isolated Windows Python 3.12 environment; production data and the live Python environment were not modified.

| Package | Verified version |
|---|---|
| FastAPI | 0.162.0 |
| Starlette | 1.10.0 |
| Uvicorn | 0.54.0 |
| Pydantic / settings | 2.14.2 / 2.16.2 |
| Pillow | 13.0.0 |
| PyJWT | 2.15.1 |
| python-dotenv / multipart | 1.2.4 / 0.0.33 |
| Application HTTPX | 0.28.1 |

Unused JWE/ECDSA dependencies were removed by replacing python-jose with PyJWT. HS256 algorithm restrictions, signatures, token revocation and existing token payload compatibility remain tested. Current shared-IP login budget permits 30 distinct staff names while limiting aggregate requests to 120/minute in addition to the existing per-name limit.

Request bodies are bounded at 8 MiB, including chunked requests and bodies without Content-Length. Multipart text parts use Starlette's bounded parser. Oversize declared bodies receive 413 with the application's CORS policy. Guest WebSockets require the QR token for their active table. QR and staff tokens are redacted from logs.

DB dependency cleanup explicitly precedes response transmission on the new FastAPI version. A regression test reads the committed value from another session when response headers are first sent.

Verification: 349 backend tests, 71 frontend tests, 50 portability/supervision tests and production frontend build passed. Backend suite completed without warnings. OSV querybatch matched no advisories for the 55 packages installed in the isolated verification environment, including current pip and test dependencies. This is a dated dependency scan, not a guarantee against unknown vulnerabilities.

Reproduce in a new environment with Python 3.12: upgrade pip, install `backend/requirements-dev.txt`, then run `python -m pytest backend/tests tests` and `node --test frontend/tests/*.test.mjs` from the repository root. Keep real database, upload/archive paths and printers isolated as in the test fixtures. Do not run the separate legacy E2E script against a live restaurant without checking its target and guards.

Primary references: [FastAPI dependency scopes](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/), [Starlette advisories](https://github.com/Kludex/starlette/security/advisories), [OSV API](https://google.github.io/osv.dev/api/).
