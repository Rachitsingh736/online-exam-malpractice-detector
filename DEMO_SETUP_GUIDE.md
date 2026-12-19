# Local presentation setup

Use this walkthrough with the fresh SQLite database and initial administrator from the [README](README.md). It creates synthetic records and local passwords. Keep this demonstration separate from any private installation.

## Prepare the data

In the activated backend terminal, confirm that you are using a disposable local database. The default is `backend/exam_fresh.db`. This checkout expects Alembic revision `0013`.

```bash
alembic current
python -m app.scripts.seed_presentation_demo --dry-run
```

Review the target and counts in the terminal. A dry run rolls back changes. Apply once to the fresh demo database.

```bash
python -m app.scripts.seed_presentation_demo --apply
```

The script preserves the initial administrator. On a fresh database, expect five teachers, twenty students, five subjects, five offerings, fifty MCQs, ten exams and twenty submitted attempts.

Generated credentials are written to `backend/local/demo_credentials.txt`. Keep them private. A rerun can assign new demo passwords when the old credential file is missing or no longer matches the accounts. The script accepts development and test mode only. The separate `seed_demo` script is reserved for disposable tests and should stay off this database.

## Optional shared cohort

For a separate new demo with students enrolled across subjects, add `--shared-cohort` to both the dry run and the apply command. Four additional synthetic accounts join all five offerings. A fresh setup then has 24 students and 40 enrollments. Choose one variant and keep it consistent on reruns.

## Run the demonstration

Start the two servers using the [README](README.md) and follow the [walkthrough](docs/DEMO_GUIDE.md). The example accounts use the `@demo.example` domain and require no external mail.

For ML charts, run `python -m app.scripts.train_demo` from the activated backend terminal in your disposable checkout. Training registers an active model. Refresh the ML Lab to load the new metrics. To demonstrate scoring, complete a new attempt after training.
