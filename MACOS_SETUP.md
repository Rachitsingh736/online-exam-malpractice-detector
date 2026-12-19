# macOS setup

Use the [main setup guide](README.md) from a new checkout. A fresh virtual environment and a local npm installation let package managers select binaries for your Mac.

1. Check `python3 --version`, `node --version` and `npm --version`. Python 3.12+ and Node.js 20+ are required. This Mac check used Python 3.14 and Node.js 26. The CI workflow uses Python 3.12 and Node.js 24.
2. Follow the database and administrator steps in the README. Keep `backend/.env` private and use the local development mail provider.
3. For a populated demo, use the [presentation setup](DEMO_SETUP_GUIDE.md). Keep any existing presentation database and its private settings in a separate folder.
4. Run `npm ci` inside `frontend`. Start the API and Vite in separate terminals as shown in the README.

For subsequent local runs you can use `bash scripts/run_backend.sh` and `bash scripts/run_frontend.sh` from the project root. The first script installs dependencies and applies outstanding migrations. The second uses `npm ci` only when `node_modules` is missing. Use `npm ci` when the lockfile changes.

The [browser tests](docs/TESTING.md) start separate servers. Reserve ports 8011 and 5174 for them.
