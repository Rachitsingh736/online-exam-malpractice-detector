# Exam Integrity Lab · project report

A team project for the MCA Machine Learning Lab at JIIT. This public summary covers the experiment that can be reproduced from this checkout. It omits student identifiers, private records and account screenshots.

## Research question

Can a teacher inspect the browser activity behind a review signal while keeping academic grading independent? The project combines an MCQ examination system with a small synthetic classification experiment. It cannot determine intent or identify what happened on another device.

## From an exam to a review

1. An administrator sets up academic offerings. A teacher selects a cohort, prepares questions, sets a time window and publishes an exam.
2. FastAPI creates an attempt and stores a fixed shuffle of the questions and choices. The server checks ownership and the deadline when an answer arrives. It grades saved choices against the frozen key.
3. The React exam page records navigation, changes to answers, visibility, focus, idle periods, copy and paste occurrences, timing and connectivity changes. It collects no camera feed, microphone recording, typed text or clipboard contents.
4. At finalization, the API computes 11 behavioral features and assesses the evidence quality. A trained classifier can supply a separate experimental score. A teacher reviews the observations and records an assessment. Students see marks after release.

See the [architecture](ARCHITECTURE.md) and [data handling notes](PRIVACY_AND_LIMITATIONS.md).

## Data and experiment

Run the [reproduction commands](../ML_METHODOLOGY.md) in a fresh local installation. The [generator](../backend/app/ml/synthetic_data.py) uses seed 42. It creates 160 synthetic rows with 11 features, cohort and scenario IDs, an origin field and a binary label. The labels are balanced. No rows were dropped in the reference run.

The generator draws feature values directly from scenario distributions. The training set does not consist of student attempts from the demo database. Cohort IDs are artificial. They do not identify participants in a field study.

| Split | Cohorts | Rows | Label 0 | Label 1 | Positive scenarios |
| --- | ---: | ---: | ---: | ---: | --- |
| Training | 6 | 96 | 48 | 48 | Visibility changes, rapid navigation, revisions, rapid completion |
| Validation | 2 | 32 | 16 | 16 | Mixed overlap only |
| Test | 2 | 32 | 16 | 16 | Rapid completion and revisions, eight each |

Cohorts are disjoint. The generator assigns the positive scenario and cohort from the same row index, so scenario coverage differs substantially across splits. This is a limitation of the experiment.

## Model selection and results

The [training code](../backend/app/ml/train.py) fits preprocessing on training data, compares three parameter settings per classifier and selects thresholds on validation data. Both candidates reached validation precision and F1 of 1.00 with zero false positives. The tie rule selected Random Forest at a threshold of 0.681369. The held-out results below were calculated after selection.

| Classifier | Correct | Accuracy | Precision | Recall | F1 | ROC AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Random Forest | 31 / 32 | 96.88% | 100% | 93.75% | 96.77% | 1.0000 |
| Calibrated SVM | 28 / 32 | 87.50% | 100% | 75.00% | 85.71% | 0.9766 |

![Held-out matrices. Random Forest has 16 true negatives, 0 false positives, 1 false negative and 15 true positives. SVM has 16, 0, 4 and 12 respectively.](figures/confusion_matrices.png)

Random Forest missed one of the 16 positive simulations. The SVM missed four. One example changes overall accuracy by 3.125 percentage points. Neither classifier produced a false positive among the 16 negative simulations. Such a small sample cannot establish the false-positive rate in a classroom.

### Exploratory analysis

The two principal components explain 26.82% and 17.44% of the training variance. K-Means fitted to scaled training features assigned 46 and 50 examples to two clusters. The silhouette score was 0.228. The colors below identify clusters. They have no disciplinary meaning.

![PCA projection of the 96 training examples, colored by their K-Means cluster.](figures/pca_kmeans.png)

## What would improve the evidence

- Generate scenario assignments independently of cohort IDs, then repeat the evaluation across several disjoint splits. Preserve this baseline for comparison.
- Evaluate calibration with group-aware folds. The current SVM uses ordinary three-fold internal calibration.
- Before any real-world use, assess accessibility, false positives, retention, review procedures and the opportunity for students to challenge a decision. An independent evaluation would be needed.

Only the reproducible synthetic baseline is reported here. A separate 6,000-row augmented experiment lacks its matching dataset and generation procedure in this checkout. No deployment or real-world accuracy claim follows from these results.
