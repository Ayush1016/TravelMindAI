# TravelMind AI — Test Suites

TravelMind AI organizes automated tests by runtime layer while providing a cross-stack runner here:

- **Backend Unit, Integration, Security, Database & Load Tests:** [`../backend/tests/`](../backend/tests/)
  - Offline suite: `cd backend && .\.venv\Scripts\pytest.exe -p no:langsmith -v -m "not live"`
  - Live API suite: `cd backend && .\.venv\Scripts\pytest.exe -p no:langsmith -v -m "live"`
  - Load benchmark (P50/P95 latency & throughput): `cd backend && .\.venv\Scripts\python.exe tests\load_test.py`
- **Frontend End-to-End Browser Tests (Playwright):** [`../frontend/e2e/app.spec.ts`](../frontend/e2e/app.spec.ts)
  - Run E2E journeys: `cd frontend && npx playwright test`
- **Cross-Stack Verification Runner:** [`./run_all_tests.ps1`](./run_all_tests.ps1)
  - Executes backend offline `pytest`, frontend TypeScript verification, and Docker Compose config validation.
