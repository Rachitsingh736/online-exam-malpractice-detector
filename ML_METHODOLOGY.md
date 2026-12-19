# Machine learning experiment

See the [full methodology](docs/ML_METHODOLOGY.md) for the 11 behavioral features, cohort split, model selection and limitations. The default experiment uses synthetic scenarios for a classroom demonstration.

Run from the repository root after [setup](README.md).

```bash
cd backend
source .venv/bin/activate
python -m app.scripts.train_demo
python -m app.ml.evaluate --artifact-dir artifacts
```

The first command after activation regenerates the training data and artifacts and registers a model in the configured database. The second evaluates the saved model on held-out groups. The model cache detects replacement of the artifact. Reload the ML Lab view to see new metrics. See the [reference results](docs/PROJECT_REPORT.md). Keep exports and artifacts local.
