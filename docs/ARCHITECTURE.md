# Architecture

## Exam delivery

The React app calls FastAPI through the Vite `/api` proxy during local development. FastAPI resolves the current user from a session cookie and enforces role and course checks. SQLAlchemy persists the exam and its review history in SQLite.

| Stage | Server responsibility |
| --- | --- |
| Authoring | Copy question text, options, marks and the key from the question bank. Validate eligibility and assignments before publication. |
| Publication | Store the publication time and snapshot the review policy for the exam. |
| Start | Create an attempt with a deadline. Store shuffled question and option positions as `attempt_questions` and `attempt_options`. |
| Save and resume | Resolve public references within the student's attempt. Retrieve the saved positions and selected options on reload. |
| Finalization | Grade against the frozen options. Compute behavioral features, optional model output and a policy assessment. |
| Review | Show the teacher the observations, evidence quality and experimental scores. Record manual decisions and their history separately. |
| Release | Make marks and the academic result PDF available to the student after release. |

## Saving and reconnecting

The [exam runner](../frontend/src/pages/student/ExamRunnerPage.tsx) creates a [pending queue](../frontend/src/lib/attemptQueue.ts) after the API confirms the signed-in student owns an active attempt. Each question keeps its latest unsent choice. Answer writes run sequentially. A successful response removes the pending entry only if it still matches the acknowledged choice. Manual submission checks that the queue is empty.

Visibility and activity records use stable event IDs and batches of at most 20. A short server grace period can accept late activity events after submission. It does not extend the deadline for answers. At zero the page checks server status and retries if disconnected. Only the server can finalize expiry.

## Offline model development

The [training script](../backend/app/scripts/train_demo.py) generates synthetic features, trains the models and registers the selected model version. The API uses a saved artifact for inference. No retraining is required on submission.

The [ML methodology](ML_METHODOLOGY.md) describes the validation procedure. The [privacy notes](PRIVACY_AND_LIMITATIONS.md) explain the limits of the observations.
