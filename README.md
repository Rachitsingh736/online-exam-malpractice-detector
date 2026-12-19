
<div align="center">

# 🎓 Exam Integrity Lab

### Intelligent Online Examination & Malpractice Detection Platform

A full-stack examination platform integrating automated assessments, browser activity monitoring, machine learning, and evidence-based integrity review.

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Scikit Learn](https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white)

![Tests](https://img.shields.io/badge/Automated_Tests-157_Passed-brightgreen?style=flat-square)
![Random Forest](https://img.shields.io/badge/Random_Forest-96.88%25-blue?style=flat-square)
![Dataset](https://img.shields.io/badge/Dataset-Synthetic-orange?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Full_Stack-purple?style=flat-square)

[Overview](#-overview) •
[Features](#-key-features) •
[Machine Learning](#-machine-learning) •
[Installation](#-getting-started) •
[Testing](#-testing) •
[Documentation](#-documentation)

</div>

---

## 📌 Overview

**Exam Integrity Lab** is a full-stack online examination platform designed to simplify digital assessments while supporting transparent and evidence-based exam integrity reviews.

The platform provides dedicated workflows for administrators, teachers, and students, covering the complete examination lifecycle — from course management and question creation to examination delivery, automated grading, result publishing, and behavioral activity analysis.

It integrates machine learning techniques to analyze simulated behavioral patterns and provide experimental integrity indicators through an interactive ML dashboard.

Academic performance and integrity assessment are maintained separately, ensuring that behavioral indicators do not automatically affect examination marks.

> **Project Scope:** This application is a locally runnable prototype. Machine learning models are evaluated using synthetic data. Behavioral indicators and model predictions are intended to support human review, not independently establish academic misconduct.

---

## ✨ Key Features

### 👨‍💼 Administrator Dashboard

- Department and program management.
- Course and course offering management.
- Teacher invitations and account onboarding.
- Teacher-to-course assignment.
- Centralized academic administration.

### 👨‍🏫 Teacher Dashboard

- Create and manage multiple-choice question banks.
- Import examination questions.
- Create, configure, and schedule examinations.
- Assign examinations to students.
- Monitor examination attempts.
- Review browser activity and behavioral indicators.
- Inspect individual student attempts.
- Publish academic results.
- Record independent integrity assessments.

### 👨‍🎓 Student Dashboard

- Access assigned examinations.
- Start and resume examination attempts.
- Interactive examination interface.
- Real-time countdown timer.
- Automatic answer saving.
- Connection interruption recovery.
- Secure server-side submission and grading.
- View published examination results.
- Download academic results as PDF.

### 🔀 Examination Randomization

- Independent question order for each examination attempt.
- Randomized answer option order.
- Persistent question and option mapping across page refreshes.
- Server-side grading using saved option identities.
- Frozen answer keys for consistent evaluation.

### 🛡️ Exam Integrity Review

- Browser visibility and focus event monitoring.
- Navigation and timing event tracking.
- Copy and paste occurrence monitoring.
- Individual attempt activity timelines.
- Experimental ML-based behavioral indicators.
- Insufficient telemetry detection.
- Teacher-led evidence review.
- Separation of academic grades and integrity assessments.

### 🧠 Machine Learning Lab

- Synthetic behavioral dataset generation.
- Behavioral feature analysis.
- Random Forest classification.
- Calibrated Support Vector Machine classification.
- Principal Component Analysis (PCA).
- K-Means clustering.
- Confusion matrix visualization.
- Model performance comparison.
- Reproducible training and evaluation.

---

## 🖥️ Application Preview

### Live Examination Interface

An interactive examination environment featuring question navigation, randomized options, automatic answer saving, and a countdown timer.

![Live Examination Interface](docs/screenshots/11-live-examination-interface.png)

The server preserves each student's question and option order across page refreshes. Pending saves can be retried within the same browser tab.

The **Saved** indicator confirms that the selected answer has been received by the server. Answer correctness is determined during grading.

### Individual Attempt Analysis

Teachers can inspect examination performance, available browser activity, experimental integrity indicators, and human review status.

![Individual Attempt Analysis](docs/screenshots/15-individual-attempt-analysis.png)

In this demonstration, the student achieved a score of 10/10. Since no behavioral events were received, the system displays **Insufficient telemetry** instead of applying an unsupported experimental assessment.

A teacher can review the available evidence without changing the student's academic grade.

### Machine Learning Dashboard

An integrated dashboard for exploring dataset characteristics, classification performance, dimensionality reduction, and behavioral patterns.

![Machine Learning Dashboard](docs/screenshots/16-ml-lab-dashboard.png)

All application screenshots use synthetic demonstration accounts.

Explore the complete application workflow in the [Product Tour](docs/PRODUCT_TOUR.md).

---

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| UI & Styling | Tailwind CSS |
| State & Data Fetching | TanStack Query |
| Data Visualization | Recharts, Matplotlib |
| Backend | Python, FastAPI |
| ORM | SQLAlchemy |
| Database | SQLite |
| Database Migrations | Alembic |
| Machine Learning | scikit-learn |
| Data Processing | pandas, NumPy |
| Model Serialization | joblib |
| Backend Testing | pytest |
| Frontend Testing | Vitest, React Testing Library |
| End-to-End Testing | Playwright |
| Continuous Integration | GitHub Actions |

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[Administrator] --> D[React + TypeScript Frontend]
    B[Teacher] --> D
    C[Student] --> D

    D --> E[FastAPI REST API]

    E --> F[Account and Course Management]
    E --> G[Examination Management]
    E --> H[Attempt and Grading Services]
    E --> I[Integrity Review Services]

    F --> J[(SQLite Database)]
    G --> J
    H --> J
    I --> J

    I --> K[Experimental ML Pipeline]

    K --> L[Random Forest]
    K --> M[Calibrated SVM]
    K --> N[PCA and K-Means]

    L --> O[ML Analysis and Visualization]
    M --> O
    N --> O

    O --> D
```

### Architecture Highlights

- Separation of frontend, backend, and ML components.
- REST API-based communication.
- Server-side examination and grading logic.
- Persistent database-backed examination attempts.
- Independent academic grading and integrity review.
- Reproducible ML training and evaluation.
- Automated testing across application layers.

For detailed architectural information, refer to the [Architecture Documentation](docs/ARCHITECTURE.md).

---

## 🔄 Examination Workflow

```mermaid
flowchart TD
    A[Administrator Configures Courses] --> B[Teacher Creates Examination]
    B --> C[Examination Assigned to Students]
    C --> D[Student Starts Examination]
    D --> E[Questions and Options Randomized]
    E --> F[Answer Saving and Browser Event Collection]
    F --> G[Examination Submission]

    G --> H[Automatic Academic Grading]
    G --> I[Integrity Review]

    H --> J[Teacher Releases Results]
    J --> K[Student Downloads Result]

    I --> L[Available Evidence and ML Indicators]
    L --> M[Independent Teacher Assessment]
```

Academic grading and integrity review are independent workflows.

---

## 🧠 Machine Learning

The Machine Learning module explores behavioral classification using simulated examination activity.

The objective is to demonstrate a reproducible ML workflow and provide interpretable experimental indicators for teacher-led review.

### Dataset

The synthetic data generator creates 160 examples containing 11 behavioral features across 10 simulated cohorts.

| Dataset Property | Value |
|---|---:|
| Total examples | 160 |
| Behavioral features | 11 |
| Simulated cohorts | 10 |
| Training examples | 96 |
| Validation examples | 32 |
| Held-out testing examples | 32 |

### Dataset Distribution

| Dataset | Samples | Percentage |
|---|---:|---:|
| Training | 96 | 60% |
| Validation | 32 | 20% |
| Testing | 32 | 20% |
| **Total** | **160** | **100%** |

Six cohorts are used for training, two for validation, and two for held-out testing.

### ML Techniques

| Technique | Purpose |
|---|---|
| Random Forest | Behavioral pattern classification |
| Calibrated SVM | Alternative classification model |
| PCA | Dimensionality reduction and visualization |
| K-Means | Exploratory clustering of behavioral patterns |
| Confusion Matrix | Classification error analysis |
| ROC AUC | Evaluation of model ranking performance |

### Machine Learning Pipeline

```mermaid
flowchart LR
    A[Synthetic Data Generation] --> B[Behavioral Features]
    B --> C[Cohort-Based Data Split]
    C --> D[Model Training]
    D --> E[Validation and Model Selection]
    E --> F[Held-Out Testing]
    F --> G[Performance Evaluation]
    G --> H[Visualization and ML Dashboard]
```

### Model Performance

The following results were obtained using the 32 held-out synthetic test examples.

| Evaluation Metric | Random Forest | Calibrated SVM |
|---|---:|---:|
| Correct Predictions | 31/32 | 28/32 |
| Accuracy | **96.88%** | 87.50% |
| Precision | 100% | 100% |
| Recall | 93.75% | 75.00% |
| F1 Score | 96.77% | 85.71% |
| ROC AUC | 1.0000 | 0.9766 |

Both classifiers tied on the validation selection criteria. Random Forest was selected according to the configured tie-breaking rule.

### Confusion Matrices

![Model Confusion Matrices](docs/figures/confusion_matrices.png)

Random Forest correctly classified 31 of the 32 held-out examples, while the calibrated SVM correctly classified 28.

### PCA and K-Means Visualization

![PCA and K-Means Visualization](docs/figures/pca_kmeans.png)

Principal Component Analysis projects behavioral features into a lower-dimensional representation. K-Means clustering provides an exploratory view of similarities between simulated behavioral patterns.

### Evaluation and Limitations

- The models are trained and evaluated on synthetic behavioral data.
- Reported metrics measure agreement with simulated labels.
- Real-world classroom performance has not been established.
- Random Forest achieved a ROC AUC of 1.0000 but missed one positive example at the selected classification threshold.
- The positive held-out examples represent only rapid completion and frequent answer revisions.
- Browser activity can be affected by accessibility requirements, connectivity problems, and ordinary interruptions.
- Model predictions must not be treated as definitive evidence of misconduct.

The repository reproduces the 160-example baseline. Results from a separate 6,000-row augmented experiment are excluded because the corresponding dataset and generation procedure are unavailable in this checkout.

For additional information:

- [ML Methodology](docs/ML_METHODOLOGY.md)
- [Synthetic Data Generator](backend/app/ml/synthetic_data.py)
- [Project Report](docs/PROJECT_REPORT.md)
- [Privacy and Limitations](docs/PRIVACY_AND_LIMITATIONS.md)

---

## 📂 Repository Structure

```text
online-exam-malpractice-detector/
│
├── backend/
│   ├── app/
│   │   ├── ml/
│   │   ├── scripts/
│   │   ├── services/
│   │   └── main.py
│   └── requirements.txt
│
├── frontend/
│   └── src/
│
├── docs/
│   ├── screenshots/
│   ├── figures/
│   ├── ARCHITECTURE.md
│   ├── API.md
│   ├── DATABASE_SCHEMA.md
│   ├── ML_METHODOLOGY.md
│   ├── PRODUCT_TOUR.md
│   ├── PROJECT_REPORT.md
│   ├── PRIVACY_AND_LIMITATIONS.md
│   └── TESTING.md
│
├── scripts/
│   └── check_public_files.py
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── .env.example
├── DEMO_SETUP_GUIDE.md
├── MACOS_SETUP.md
└── README.md
```

The structure above highlights the primary application components and documentation files.

---

## 🚀 Getting Started

Follow the instructions below to run the application locally.

### Prerequisites

Ensure the following tools are available:

- Git
- Python
- Node.js
- npm
- Bash-compatible terminal

The release was verified locally on macOS using Python 3.14, Node.js 26, and npm 11.

The GitHub Actions workflow uses Python 3.12 and Node.js 24.

For platform-specific instructions, see the [macOS Setup Guide](MACOS_SETUP.md).

### 1. Clone the Repository

```bash
git clone https://github.com/Rachitsingh736/online-exam-malpractice-detector.git

cd online-exam-malpractice-detector
```

### 2. Configure the Backend

Navigate to the backend directory:

```bash
cd backend
```

Create and activate a Python virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the required dependencies:

```bash
python -m pip install -r requirements.txt
```

### 3. Configure Environment Variables

Create a local environment configuration with a randomly generated secret key:

```bash
if [ ! -f .env ]; then
  (umask 077 && python -c 'from pathlib import Path; import secrets; Path(".env").write_text(Path("../.env.example").read_text().replace("SECRET_KEY=\n", "SECRET_KEY=" + secrets.token_urlsafe(32) + "\n"))')
fi
```

This command preserves an existing `.env` file.

Review existing environment settings before applying database migrations.

### 4. Initialize the Database

Run the database migrations:

```bash
alembic upgrade head
```

Create the initial administrator account:

```bash
python -m app.scripts.bootstrap_admin
```

Use a local test identity and a unique password.

The default SQLite database is created at:

```text
backend/exam_fresh.db
```

No external database or Azure account is required for the default local setup.

The development provider previews invitations locally without sending emails.

### 5. Train the ML Models (Optional)

Generate the synthetic dataset and train the demonstration models:

```bash
python -m app.scripts.train_demo
```

Generate evaluation metrics and visualizations:

```bash
python -m app.ml.evaluate --artifact-dir artifacts
```

These commands regenerate demonstration data and evaluation plots, archive the previously active model record, and activate the newly trained model.

Use a disposable checkout and load only artifacts generated from trusted code.

ML training is optional for the core examination workflow.

### 6. Start the Backend Server

From the backend directory, with the virtual environment activated:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 7. Configure and Start the Frontend

Open a new terminal and navigate to the repository root.

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

### 8. Access the Application

| Service | URL |
|---|---|
| Frontend Application | http://127.0.0.1:5173 |
| Backend API | http://127.0.0.1:8000 |
| API Documentation | http://127.0.0.1:8000/api/docs |
| Health Check | http://127.0.0.1:8000/api/health |

Vite proxies `/api` requests to the backend running on port 8000.

Sign in using the administrator account created during setup.

---

## 🎮 Demo Setup

The application supports a fresh installation without demonstration records.

To explore preconfigured courses, examination workflows, and sample results, follow the dedicated demonstration guides.

- [Demo Setup Guide](DEMO_SETUP_GUIDE.md)
- [Complete Demo Walkthrough](docs/DEMO_GUIDE.md)
- [Product Tour](docs/PRODUCT_TOUR.md)

Use synthetic demonstration records rather than real student information.

---

## 🧪 Testing

The application includes automated testing across backend services, frontend components, and complete browser-based workflows.

### Test Results

| Test Category | Passed |
|---|---:|
| Backend Tests | 109 |
| Frontend Tests | 30 |
| End-to-End Tests | 18 |
| **Total Automated Tests** | **157** |

The end-to-end browser suite covers Chromium and WebKit.

### Run Backend Tests

From the repository root:

```bash
(cd backend && .venv/bin/python -m pytest -q)
```

### Run Frontend Tests

```bash
(cd frontend && npm run test -- --run)
```

### Verify Production Build

```bash
(cd frontend && npm run build)
```

### End-to-End Testing

Playwright is used to validate complete application workflows in supported browsers.

The browser testing suite uses temporary databases and disposable test accounts.

Refer to the [Testing Guide](docs/TESTING.md) for browser installation, environment configuration, and end-to-end test commands.

### Continuous Integration

The repository includes a GitHub Actions workflow for automated verification.

[View CI Configuration](.github/workflows/ci.yml)

---

## 🔐 Privacy and Responsible Use

Exam Integrity Lab is designed to keep academic evaluation separate from experimental behavioral analysis.

### Data Collection

The application records browser activity events such as:

- Visibility changes.
- Focus changes.
- Navigation events.
- Copy and paste occurrences.
- Examination timing information.

The examination interface does not read clipboard contents or record audio or video.

### Human Review

- Behavioral indicators are not proof of misconduct.
- Missing telemetry is explicitly identified.
- Teachers can inspect available evidence.
- Final integrity assessments require human judgment.
- Experimental model predictions do not automatically modify academic marks.

### Connection Recovery

If an answer fails to save:

1. Keep the same browser tab open.
2. Reconnect before the examination deadline.
3. Wait for the **Saved** indicator or select **Retry save**.
4. Submit the examination and verify the submission receipt.

Only answers received by the server before the deadline are included in grading.

### Local Data Handling

Keep the following information private:

- Account credentials and environment secrets.
- Local SQLite databases.
- Application logs and backups.
- Examination exports.
- Generated ML model artifacts.
- Real student information.

See the [Privacy and Limitations Documentation](docs/PRIVACY_AND_LIMITATIONS.md) for additional details.

---

## 📚 Documentation

| Documentation | Description |
|---|---|
| [Product Tour](docs/PRODUCT_TOUR.md) | Application screenshots and feature walkthrough |
| [Project Report](docs/PROJECT_REPORT.md) | Detailed project methodology and evaluation |
| [Architecture](docs/ARCHITECTURE.md) | System design and application architecture |
| [API Documentation](docs/API.md) | Backend API reference |
| [Database Schema](docs/DATABASE_SCHEMA.md) | Database structure and relationships |
| [Database Migrations](DATABASE_MIGRATIONS.md) | Database migration procedures |
| [Authentication](AUTHENTICATION_AND_ONBOARDING.md) | Account authentication and onboarding |
| [Teacher and Course Management](docs/MULTI_TEACHER_COURSES.md) | Multi-teacher and course workflows |
| [ML Methodology](docs/ML_METHODOLOGY.md) | Dataset generation, model training, and evaluation |
| [Demo Setup](DEMO_SETUP_GUIDE.md) | Demonstration environment configuration |
| [Demo Guide](docs/DEMO_GUIDE.md) | Step-by-step demonstration workflow |
| [Testing Guide](docs/TESTING.md) | Automated testing instructions |
| [Privacy and Limitations](docs/PRIVACY_AND_LIMITATIONS.md) | Responsible use and data handling |
| [macOS Setup](MACOS_SETUP.md) | Platform-specific installation instructions |

---

## 📈 Future Improvements

Potential directions for further development include:

- Evaluation using representative, consented real-world datasets.
- Expanded behavioral feature validation.
- Improved model interpretability.
- Additional accessibility-focused examination controls.
- Enhanced teacher review and reporting tools.
- PostgreSQL support for larger deployments.
- Docker-based application deployment.
- Performance and scalability evaluation.
- Additional automated testing coverage.

These are proposed improvements rather than currently implemented features.

---

## 📦 Publishing and Repository Hygiene

When publishing a copy of this repository, retain the source code, migrations, automated tests, dependency lockfiles, environment template, documentation, and required empty directory markers.

Exclude local databases, credentials, generated models, logs, mail previews, dependency folders, exports, private academic documents, and screenshots containing real account information.

Before publishing staged changes, run:

```bash
python3 scripts/check_public_files.py
git diff --cached --check
```

The public file checker validates indexed paths. File contents, attribution, and existing Git history should be reviewed separately.

---

## 🤝 Feedback and Contributions

Suggestions, bug reports, and constructive feedback are welcome.

Areas of particular interest include:

- Full-stack application architecture.
- Examination workflow improvements.
- Machine learning evaluation.
- Model interpretability.
- Accessibility and responsible data handling.
- Automated software testing.

Feel free to open an issue to discuss potential improvements.

---

<div align="center">

### ⭐ Support the Project

If you find this project interesting or useful, consider giving the repository a star.

**Built with Python, React, FastAPI, and Machine Learning.**

[Back to Top](#-exam-integrity-lab)

</div>
