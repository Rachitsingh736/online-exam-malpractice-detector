# Testing a fresh checkout

Install the dependencies in the [README](../README.md). Use a separate working directory without private configuration. Start these commands from the repository root.

```bash
(cd backend && .venv/bin/python -m pytest -q)
(cd frontend && npm run test -- --run)
(cd frontend && npm run build)
```

pytest creates its SQLite database and artifacts under a temporary directory. The fresh-install test migrates another temporary database and checks that an independent synthetic administrator remains separate. Tests cover invitations, reset links, course boundaries, question order, grading, result visibility, activity, ML and PDF generation.

Vitest checks the save queue, answer ordering, storage isolation, event retries and form behavior. The build type-checks the application and generates the production bundle.

## Browser tests

```bash
cd frontend
npx playwright install chromium webkit
npm run test:e2e
```

Playwright starts the API on 8011 and serves the production build through Vite preview on 5174 using `backend/.venv`. It generates a temporary password and a uniquely named local SQLite file in `backend/local/`. This ignored file contains synthetic test data. Use `npm run test:e2e -- --project=chromium` to run one browser.

The [reconnect test](../frontend/e2e/reconnect.spec.ts) blocks answer requests while submission remains reachable. It checks that the latest choice survives a reload, submission waits for saved answers and a failed receipt request can be retried. The [lifecycle test](../frontend/e2e/exam-lifecycle.spec.ts) checks a 20-minute exam across a refresh. The [shared identity tests](../backend/tests/test_shared_student_identity.py) exercise enrollment across teachers.

## Manual verification

Follow the [walkthrough](DEMO_GUIDE.md) with synthetic accounts. Check that the teacher can inspect evidence quality, the student cannot see confidential review data and the released result matches the frozen answer key. Disconnect briefly in the exam tab, change a choice, reconnect well before the deadline, confirm **Saved** and reload. Confirm the receipt after submitting.

## Automated checks

The [workflow](../.github/workflows/ci.yml) checks the Git file list, runs backend tests and synthetic training, builds the web client, runs Vitest and exercises both browser engines. It has read-only repository permissions and uses test mail. The file list check is a path filter. Review staged contents and prior commits separately before publication.
