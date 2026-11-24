# Production rollout

This release fixes the shared-PIN login weakness, adds Alembic migrations, and
ships matching changes to the web dashboard and the mobile app. The steps must
run **in this order**: the database migration makes every existing user choose
a new PIN, and only the new web and app builds can do that.

## 0. Before you start

- [ ] Admin access to Neon, Render, Vercel and the GitHub repos.
- [ ] A new mobile build (`flutter build apk --release`) from the updated `cellytics_ap`.
- [ ] A way to send each leader their new PIN privately (WhatsApp direct message, not a group).

## 1. Rotate the leaked secrets

The old `.env` (database URL and JWT secret) and a CSV of names, phone numbers
and PINs were committed to GitHub. Treat them as public.

1. **Neon:** reset the database role's password. Copy the new connection string.
2. **JWT secret:** generate a new one:
   ```
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   Changing it signs everyone out, which is intended.

## 2. Configure Render

Set these in the Render service's **Environment** tab (see `.env.example` for all options):

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | new Neon connection string |
| `JWT_SECRET_KEY` | the new secret from step 1 |
| `CORS_ORIGINS` | `https://cellytics-backend.vercel.app` (the dashboard's real URL) |
| `KEEPALIVE_URL` | `https://cellytics-yvet.onrender.com` |
| `APPWRITE_ENDPOINT`, `APPWRITE_PROJECT_ID`, `APPWRITE_API_KEY`, `APPWRITE_BUCKET_ID` | unchanged |
| `REQUIRE_PIN_CHANGE` | `true` (see step 6 for the exception) |

The app now refuses to start without `DATABASE_URL` and a `JWT_SECRET_KEY` of at
least 32 characters, and it verifies Neon's TLS certificate.

With `ENVIRONMENT=production`, `/docs` and `/openapi.json` are switched off.

## 3. Back up, then migrate the database

1. In Neon, create a **branch** of the production database as a backup.
2. From your machine, with `DATABASE_URL` pointing at production:
   ```
   python -m scripts.migrate            # shows current and target revision
   python -m scripts.migrate --apply
   ```
   The production schema predates Alembic. The script detects this, marks it
   as the baseline revision, and then applies `0002_account_security`, which:
   - adds PIN-change, lockout and token-revocation columns to `users`;
   - flags **every** existing user `must_change_pin`;
   - adds indexes used by login and the dashboards.

## 4. Deploy

1. **Backend:** deploy to Render. Check that `GET /health` and `GET /health/ready` both return 200.
2. **Web dashboard:** deploy to Vercel (`NEXT_PUBLIC_API_URL` stays the Render URL).
3. **Mobile:** distribute the new APK to every leader.

## 5. Issue new PINs

Everyone still has the old shared PIN, which is public. Replace it:

```
python -m scripts.issue_pins            # dry run: lists who gets a new PIN
python -m scripts.issue_pins --confirm
```

This writes `outputs/issued_pins_<timestamp>.csv` (git-ignored) with each
person's name, phone, login code and one-time PIN.

1. Send each person **only their own row**, privately.
2. Delete the CSV when done.

At first sign-in, each person is asked to choose their own PIN.

Admins can later issue a single new PIN from **Dashboard → Users → Reset PIN**:

- Zonal admins can reset anyone in their zone.
- Fellowship pastors can reset leaders in their fellowship.

## 6. If some leaders are still on the old app

Old app builds cannot show the change-PIN screen. A leader on an old build who
signs in with a one-time PIN sees "Please choose a new PIN to continue" and
can't proceed.

If you can't get the new APK to everyone at once, temporarily set
`REQUIRE_PIN_CHANGE=false` on Render:

- One-time PINs then work without a forced change.
- The old shared PIN still stops working after step 5.

Set it back to `true` once everyone has updated.

## 7. Clean the git history

Untracking the secrets doesn't remove them from history. After rotating them
(step 1), rewrite the repository history with
[`git filter-repo`](https://github.com/newren/git-filter-repo) to remove `.env`,
`outputs/`, `venv/` and `__pycache__/`, then force-push. This rewrites every
commit hash: coordinate with anyone who has a clone, since they must re-clone.

## What changed for users

- **Leaders and pastors:**
  - Sign in with the same login code. The PIN is now personal.
  - After 5 wrong PINs, the account locks for 15 minutes.
- **New login codes:** codes for new units are short random codes, such as `C7KQ4M`. Existing codes keep working.
- **Duplicate reports:** submitting a report twice for the same week now says "already submitted" instead of failing.
- **Pastor's remarks:** pastors add these from the report page on the web dashboard. Cell leaders can no longer fill them in.
- **Deleting units:**
  - A cell with report history is deactivated instead of deleted.
  - A zone, fellowship or senior cell can only be deleted once it's empty.
