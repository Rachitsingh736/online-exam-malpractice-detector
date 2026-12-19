# Authentication and onboarding

## Sign in

`/login` does not show demo passwords or course chips. After login, each role opens its dashboard.

- `ADMIN` → `/teacher/admin`
- `TEACHER` → `/teacher/dashboard`
- `STUDENT` → `/student/dashboard`

Sessions are HttpOnly cookies with CSRF on authenticated unsafe requests. Invalid credentials return `Invalid email or password`.

## First administrator

Does not run on startup. Use the activated backend terminal.

```bash
cd backend
source .venv/bin/activate
python -m app.scripts.bootstrap_admin
```

The command asks for the name, email, and password. The password is hidden and is not printed back. It must contain at least 8 characters, including a letter and a number. If an administrator already exists, the command stops and does not change that password or create another administrator. `seed_demo` is separate and is not run by this command.

## Teacher invitation

Admin → Invite teacher creates an **inactive** pending account and a single-use activation token (72 hours).

`EMAIL_PROVIDER=azure` sends the invitation through Azure Communication Services. A successful provider response indicates acceptance for delivery. Inbox delivery remains unconfirmed. The raw activation token is not stored in `email_operations`, logs, or the admin teacher list. When `EMAIL_PROVIDER` is `development` or `test`, no inbox message is sent and a local copy link may be shown.

Resend invitation invalidates the previous unused token and is limited to five messages per hour.

The teacher opens `/activate?token=...`, chooses and confirms a password of at least 8 characters with a letter and a number, and the account becomes active. Assigning a course is separate. Until an administrator assigns one, the teacher Courses page says that an administrator must assign a course.

## Password reset

`/forgot` always returns the same message. If the email matches an active user, a 2-hour single-use token is stored as a hash and the reset link is queued through the configured email provider. The response does not say whether the account exists.

`/reset?token=...` sets the new password. The local preview provider sends no real mail. The public forgot-password response never includes a reset link. Use the automated reset tests for this local workflow.

## External configuration

The application checks staging and production settings at startup. Configure secure cookies, explicit HTTPS origins, an HTTPS frontend base URL, a private secret of at least 32 characters and the Azure email settings. The localhost template targets development. Passing configuration checks alone does not establish deployment readiness. Keep administrative previews, links, CSRF values and credentials private.
