# Database schema

SQLite runs through SQLAlchemy with foreign keys enabled and write-ahead logging on application connections. The [migration history](../DATABASE_MIGRATIONS.md) ends at `0013`. The [ORM models](../backend/app/models/entities.py) define 39 application tables. Alembic tracks its own revision separately.

| Area | Related tables |
| --- | --- |
| Accounts | `users`, `auth_sessions`, `action_tokens`, `email_operations` |
| Academic structure | `institutions`, `departments`, `programs`, `academic_years`, `academic_terms`, `semester_levels`, `section_groups`, `admission_batches` |
| Teaching | `courses`, `course_offerings`, `teacher_course_memberships`, `teacher_offering_assignments` |
| Enrollment | `student_profiles`, `student_course_enrollments`, `student_import_batches` |
| Questions and exams | `question_bank_questions`, `question_bank_options`, `exams`, `exam_questions`, `exam_question_options`, `exam_assignments` |
| Delivery | `exam_attempts`, `attempt_questions`, `attempt_options`, `attempt_answers` |
| Review | `behavior_events`, `attempt_features`, `integrity_policies`, `behavioral_assessments`, `ml_model_versions`, `ml_attempt_results`, `manual_reviews`, `review_history` |
| Audit | `audit_logs`, `result_download_audits` |

Exam questions and options preserve a snapshot of the bank content. Attempts keep the shuffled display positions. Grading resolves an answer through `chosen_exam_question_option_id`. The saved deadline belongs to the attempt. A later question-bank edit does not rewrite the published exam.
