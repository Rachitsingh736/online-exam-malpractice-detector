# API guide

Open [Swagger UI](http://127.0.0.1:8000/api/docs) after starting the API. The [OpenAPI document](http://127.0.0.1:8000/api/openapi.json) contains the full route and schema definitions. The paths below are relative to `/api`.

Signed-in browser requests use a session cookie. Authenticated write requests also use the CSRF cookie value in the `X-CSRF-Token` header.

| Area | Representative operations |
| --- | --- |
| Health | `GET /health` |
| Account | `GET /auth/csrf`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout` |
| Onboarding | `POST /auth/activate`, `POST /auth/forgot`, `POST /auth/reset` |
| Administration | `GET /admin/structure`, `GET /admin/teachers`, `GET /admin/offerings` |
| Teaching | `GET /teacher/courses`, `POST /teacher/questions`, `POST /teacher/exams` |
| Publication | `POST /teacher/exams/{exam_id}/assign`, `POST /teacher/exams/{exam_id}/publish` |
| Analysis | `GET /teacher/integrity-reviews`, `GET /teacher/ml-status`, `GET /teacher/ml-insights` |

## Student workflow

1. List assignments with `GET /student/exams` and read `GET /student/exams/{exam_id}/instructions`.
2. Call `POST /student/exams/{exam_id}/start` to start or resume. Use `GET /student/attempts/{attempt_ref}` to reload the saved order.
3. Save the selected `attempt_option_ref` with `PUT /student/attempts/{attempt_ref}/answers/{attempt_question_ref}`.
4. Send activity batches to `POST /student/attempts/{attempt_ref}/events/batch`. Submit with `POST /student/attempts/{attempt_ref}/submit`.
5. Read `GET /student/attempts/{attempt_ref}/result`. After release the PDF is available at `GET /student/results/{attempt_ref}/download`.

Keep account links and student records out of examples, logs shared for support and public screenshots.
