# Privacy and limitations

## What the app records

The exam page records question navigation, selections and answer changes, document visibility, focus changes, idle periods, copy and paste occurrences, connectivity changes, a periodic heartbeat and submission events. The browser uses tab-scoped session storage for pending question and option references, event metadata and a sequence number. Keys are scoped to the signed-in user and attempt. The app clears the queue after a confirmed finish or explicit sign-out in that tab. Activity resets an idle timer without collecting typed text. The page does not read clipboard contents or capture camera or microphone input.

The backend also stores account information, enrollment records, sessions, answers, marks, review history and audit events. A teacher's review can contain sensitive comments. A student's result PDF includes identifying academic information and excludes model scores, reviewer notes and answer keys.

## Keep local records private

- Use synthetic accounts in public demonstrations. Avoid sharing account links, PDFs, rosters, logs, database snapshots, local mail and event exports.
- The local preview provider sends no messages and exposes no HTTP outbox. Treat any mail logs from older versions as private. Keep the API and Vite bound to the loopback interface.
- The optional export script includes student and attempt identifiers and does not verify individual consent. A CSV filename cannot establish consent.
- Keep generated credentials and models out of version control. The application reads local model files through joblib. Train on a trusted checkout.
- The prototype has no automatic retention schedule. Check the configured database path and associated backups before any cleanup. Use a new database filename for an independent demo.

## Interpret results carefully

Client activity may be incomplete. Background tabs, accessibility tools, system dialogs, sleeping devices and network interruptions can affect the signals. A hidden page reveals nothing about the content the student viewed. Use human review and give the student an opportunity to explain.

The system is designed for a local demonstration. Use one tab per attempt. The app retries pending answers after reconnecting and periodically while the exam is active. **Retry save** triggers an immediate attempt. Keep the tab open until you see **Saved**. A reload needs the server to load the exam. A closed tab, blocked storage, sign-out or missed deadline can lose pending answers. Connectivity problems may also leave incomplete activity records. A review flag is never sufficient evidence for a disciplinary decision.
