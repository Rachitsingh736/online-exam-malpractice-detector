# Multi-teacher courses

A student can use one account for several subjects or offerings. A course describes a subject. An offering places that subject in a particular academic context, such as a semester and section.

- Administrators assign teachers to courses and offerings.
- Teachers manage rosters within their scope. An existing matching student can be enrolled without a second account or invitation. Conflicting identifiers may return HTTP 409.
- Enrollments can be deactivated and reactivated. Removing an enrollment keeps the student account and historical submissions.
- An exam can target selected students or all enrolled students. Publication, enrollment, assignment and the availability window affect what a student can start.
- Released results can be downloaded through `GET /api/student/results/{attempt_ref}/download`. Keep exported academic records private.

See the [identity tests](../backend/tests/test_shared_student_identity.py), [offering tests](../backend/tests/test_offering_scope.py) and [visibility tests](../backend/tests/test_student_exam_visibility.py).
