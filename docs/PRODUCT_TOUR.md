# Exam Integrity Lab · Product tour

[Back to the project](../README.md) · [Run the demo](../DEMO_SETUP_GUIDE.md) · [Data and privacy](PRIVACY_AND_LIMITATIONS.md)

Follow an exam from course setup to human review. These examples come from a local demo with synthetic accounts and several quizzes. Names, times and counts will vary with the demo state. Open any screenshot at full size to inspect the details.

## 1. Assign a course to a cohort

An administrator connects a subject to its program, term and section. The table shows which teacher, students and exams belong to each offering.

![Course offerings form and five active offerings with their teachers and enrollment counts](screenshots/03-academic-management.png)

## 2. Plan the next quiz

The teaching workspace shows published and upcoming exams alongside submitted attempts. The teacher can open a recent quiz or start a new one.

![Teaching workspace with course totals, recent exams, one assigned offering and a Create exam action](screenshots/04-teacher-dashboard.png)

## 3. Choose five questions worth ten marks

The teacher filters the subject bank by topic and difficulty. The selection summary updates before the teacher reviews the draft. Assignment follows draft creation.

![Step two of the exam wizard with five checked data structures questions worth a total of ten marks](screenshots/08-exam-creation-wizard.png)

## 4. Explain browser monitoring before the timer starts

The instructions describe which events the page records, what happens after a refresh and how to recover from a lost connection. The browser records that a copy or paste event occurred without collecting clipboard text.

![Pre-exam instructions with browser activity disclosure, save guidance, quiz duration and Start exam button](screenshots/10-exam-instructions.png)

[Open the live exam view](screenshots/11-live-examination-interface.png) to see the timer, answer status and question navigator. A student can revisit questions before submitting. After submission, the student receives a receipt and waits for the teacher to release marks.

## 5. Decide what needs review

A teacher can filter attempts by exam, evidence quality and review status. An analysis can be pending or have too few events for an assessment. Neither state establishes what happened during the exam.

![Integrity review queue with filters, pending analysis and insufficient telemetry labels, and links to individual attempts](screenshots/14-integrity-review-dashboard.png)

[Open an individual review](screenshots/15-individual-attempt-analysis.png). The teacher can inspect question history, the event timeline and the experimental assessment before recording a decision. The student result PDF excludes review notes and model scores.

## 6. Inspect the experiment

The [ML Lab dashboard](screenshots/16-ml-lab-dashboard.png) compares two classifiers trained on simulated labels. The training data comes from a synthetic generator separate from the exam accounts shown above.

- [Training clusters](figures/pca_kmeans.png) show the projection of the 96 training points. Colors identify arbitrary clusters.
- [Test confusion matrices](figures/confusion_matrices.png) show one missed simulated positive for Random Forest and four for the calibrated SVM.
- The [project report](PROJECT_REPORT.md) explains why the test covers only two positive scenarios.

[Try the walkthrough](DEMO_GUIDE.md) · [Read the test plan](TESTING.md) · [Return to the README](../README.md)
