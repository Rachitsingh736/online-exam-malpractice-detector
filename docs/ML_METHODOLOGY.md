# ML methodology

## Experiment

Run `python -m app.scripts.train_demo` from the activated backend terminal after applying migrations. The default generator uses seed 42 and creates 160 synthetic examples across ten simulated cohorts. Half receive the positive proxy label. These examples come from scenario distributions defined in [synthetic_data.py](../backend/app/ml/synthetic_data.py).

The optional export command produces unlabeled rows that include student and attempt IDs. Keep those files private. They do not provide a ground truth for misconduct.

## Features and evaluation

The [11 features](../backend/app/ml/features.py) cover tab visibility, focus loss, active question time, idle time, answer changes, backtracking, question visits, rapid answers, copying, pasting and completion time. The classifier inputs exclude grades and correct answers.

1. The trainer discards rows with missing feature or target values. Two `GroupShuffleSplit` calls separate the cohorts into training, validation and test sets. With the default data these contain 96, 32 and 32 rows.
2. A median imputer and standard scaler are fitted on the training set. PCA gives a two-dimensional view. K-Means groups the scaled training features into two clusters whose numbers have no intrinsic meaning.
3. Random Forest and a calibrated SVM are compared using validation data. Each model's threshold is chosen by maximizing precision minus false-positive rate, then recall. Final model choice uses precision, lower false-positive rate and F1 in that order.
4. The selected model is evaluated on held-out cohorts. Use `python -m app.ml.evaluate --artifact-dir artifacts` to recompute its metrics on the saved test rows.

Training creates a model, JSON reports, held-out CSV files and charts under `backend/artifacts/`. The presentation training script also registers the active model in the local database. When the model is replaced, future inference loads its new file version. Previously recorded results retain their historical scores. Keep training separate from live exams.

## Reference run

See the [project report](PROJECT_REPORT.md) for the seed-42 results. The validation ranking is a tie. The trainer resolves it in favor of Random Forest. The report records source counts, discarded rows, label counts and split IDs alongside the metrics. The two test cohorts cover only two of five simulated positive scenarios.

## Interpretation

The reported score multiplies the model probability of a simulated label by 100. It has no validated interpretation as a real-world cheating probability. A missing model yields `NOT_TRAINED`. Sparse evidence suppresses the ML review flag. Rule-based observations and the teacher's assessment are stored separately.

The outer split tests generalization across synthetic cohorts. The SVM's internal calibration uses three-fold cross-validation without cohort grouping. Evaluation on a small synthetic test set offers limited evidence about other populations.
