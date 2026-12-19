# Online Exam Malpractice Detector

**Exam Integrity Lab** is a team project built for the MCA Machine Learning Lab at JIIT. It runs multiple-choice exams and helps teachers review browser activity. Teachers can see the events behind a review signal and record their own assessment. Students receive their academic results separately.

**Scope** · Local academic prototype. The model learns from simulated labels. A high score cannot establish that a student cheated.

[Product tour](docs/PRODUCT_TOUR.md) · [Run locally](#run-locally) · [Project report](docs/PROJECT_REPORT.md) · [Local demo](DEMO_SETUP_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Tests](docs/TESTING.md)

## What can a teacher conclude from a 10/10 score?

In this demo, the student earned full marks. The system received no behavioral events for the attempt, so it shows **Insufficient telemetry** and leaves the experimental assessment unapplied. The teacher can inspect the evidence and record a review without changing the grade.

![Teacher view of a submitted demo attempt showing 10/10 marks, insufficient telemetry and a pending human review](docs/screenshots/15-individual-attempt-analysis.png)

All screenshots use synthetic demo accounts. Browser activity alone cannot establish misconduct.

## What the application does

| Role | Workflow |
| --- | --- |
| Administrator | Set up departments, programs and course offerings. Invite teachers and assign courses. |
| Teacher | Import or write MCQs, schedule exams, assign students, monitor attempts, review activity and release marks. |
| Student | Start or resume an assigned exam, save answers, submit and download released results as a PDF. |

The server stores an independent question and option order for each attempt. Refreshing preserves that mapping. Grading uses the saved option identity and the frozen answer key. Browser activity and ML output stay separate from marks.

### From selection to submission

The server [shuffles questions and choices](backend/app/services/randomization.py) for each attempt and preserves their order across refreshes. The [web client](frontend/src/lib/attemptQueue.ts) retries pending saves in the same tab. The server checks the deadline and [grades saved answers](backend/app/services/grading.py) against a frozen key.

![Live demo quiz with a selected option, Saved status, countdown and navigation for five questions](docs/screenshots/11-live-examination-interface.png)

**Saved** confirms receipt of a choice. The highlight shows the student's selection. Correctness is determined during grading.

Follow the full sequence in the [product tour](docs/PRODUCT_TOUR.md).

| Layer | Tools |
| --- | --- |
| Web | React, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts |
| API and storage | FastAPI, SQLAlchemy, SQLite, Alembic |
| Experiment | pandas, NumPy, scikit-learn, Matplotlib, joblib |
| Tests | pytest, Vitest, React Testing Library, Playwright |

## Reproducible ML example

The [generator](backend/app/ml/synthetic_data.py) creates **160 synthetic examples** with 11 behavioral features across ten simulated cohorts. Six cohorts train the models, two guide validation and two remain for testing. With the default data these contain 96 training rows, 32 validation rows and 32 held-out test rows. Both models tied on the validation criteria. The tie rule selected Random Forest.

| Model | Correct | Held-out accuracy | Precision | Recall | F1 | ROC AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Random Forest | 31/32 | 96.88% | 100% | 93.75% | 96.77% | 1.0000 |
| Calibrated SVM | 28/32 | 87.50% | 100% | 75.00% | 85.71% | 0.9766 |

![ML Lab showing the training split, RF and SVM metrics, and training examples projected onto two principal components](docs/screenshots/16-ml-lab-dashboard.png)

Random Forest ranked all 16 simulated positives above the negatives, giving an AUC of 1.0000. At the threshold chosen on validation data, it still missed one positive. The positive test examples cover only rapid completion and frequent revisions. **These results measure agreement with simulated labels.** Classroom performance remains unknown.

![Synthetic test confusion matrices for Random Forest and calibrated SVM](docs/figures/confusion_matrices.png)

[Confusion matrices](docs/figures/confusion_matrices.png) · [PCA and K-Means](docs/figures/pca_kmeans.png) · [Evaluation and limitations](docs/PROJECT_REPORT.md)

This checkout can reproduce the 160-example baseline and its 32 held-out test rows. A separate 6,000-row augmented study lacks its matching dataset and generation procedure here, so those results are not reported.

## Run locally

Use a fresh checkout and a Bash-compatible terminal. This release was checked on macOS with Python 3.14, Node.js 26 and npm 11. The GitHub Actions workflow uses Python 3.12 and Node.js 24. See the [macOS notes](MACOS_SETUP.md) for Mac-specific setup.

### 1. Create a database and your first administrator

Start in the repository root. The optional settings file belongs in `backend/.env`. The command below preserves an existing file. Check any existing settings before running migrations.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
if [ ! -f .env ]; then
  (umask 077 && python -c 'from pathlib import Path; import secrets; Path(".env").write_text(Path("../.env.example").read_text().replace("SECRET_KEY=\n", "SECRET_KEY=" + secrets.token_urlsafe(32) + "\n"))')
fi
alembic upgrade head
python -m app.scripts.bootstrap_admin
```

Use a local test identity and a unique password. The default database is `backend/exam_fresh.db`. The development provider previews invitations locally and sends no mail. No Azure account or existing database is needed.

### 2. Choose what to demonstrate

The empty installation works immediately. For sample courses and released results, run the [presentation setup](DEMO_SETUP_GUIDE.md) in this same terminal. For ML charts, optionally train on synthetic data before starting the server.

```bash
python -m app.scripts.train_demo
python -m app.ml.evaluate --artifact-dir artifacts
```

These commands regenerate the demo CSV and plots, archive the current active model record and activate the new model. Use a disposable checkout. Use only artifacts generated from trusted code. Training is optional for the exam workflow. The [ML notes](docs/ML_METHODOLOGY.md) explain the split and metrics.

### 3. Start the API and web app

In the same backend terminal run

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal, start from the repository root.

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open [the app](http://127.0.0.1:5173) and sign in. Vite proxies `/api` to port 8000. The [health check](http://127.0.0.1:8000/api/health) and [API reference](http://127.0.0.1:8000/api/docs) are available while the API is running.

## Verify a checkout

Run each command from the repository root after installing dependencies.

```bash
(cd backend && .venv/bin/python -m pytest -q)
(cd frontend && npm run test -- --run)
(cd frontend && npm run build)
```

The [testing guide](docs/TESTING.md) covers Chromium, WebKit, temporary databases and the [CI workflow](.github/workflows/ci.yml).

## Limits and data handling

- Browser events include visibility changes, focus, navigation, copy or paste occurrences and timing. The exam page does not read clipboard text or record audio or video.
- If a save fails, keep the same tab open. Reconnect before the deadline, wait for **Saved** or use **Retry save**, then submit and check your receipt. Only choices received by the server before expiry count.
- Use synthetic records on localhost. Keep credentials, logs, SQLite files, backups, exports and generated models private. The browser suite creates disposable test accounts with a temporary password.
- Accessibility needs, interruptions and connectivity problems can all affect event counts. Review the context before interpreting any flag.

## Before publishing a copy

Keep the source, migrations, tests, lockfile, root `.env.example`, documentation and the three empty directory markers. Exclude local databases, credentials, mail, exports, dependency folders, generated models, raw academic documents and captures of real accounts. Only the curated synthetic demo screens and reference plots belong in the public documentation.

After reviewing and staging the intended files, run `python3 scripts/check_public_files.py` and `git diff --cached --check`. The first check covers indexed paths. Review actual contents, attribution and any existing history separately.

## Project guide

| Topic | Files |
| --- | --- |
| Delivery and storage | [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Schema](docs/DATABASE_SCHEMA.md) · [Migrations](DATABASE_MIGRATIONS.md) |
| Accounts | [Onboarding](AUTHENTICATION_AND_ONBOARDING.md) · [Teachers and courses](docs/MULTI_TEACHER_COURSES.md) |
| Walkthrough | [Product tour](docs/PRODUCT_TOUR.md) · [Demo setup](DEMO_SETUP_GUIDE.md) · [Demo steps](docs/DEMO_GUIDE.md) · [Testing](docs/TESTING.md) |
| Responsible use | [Privacy and limitations](docs/PRIVACY_AND_LIMITATIONS.md) · [ML methodology](docs/ML_METHODOLOGY.md) |
