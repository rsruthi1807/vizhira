# VIZHIRA – Stay Safe, Seek Help, Be Strong

Offline-first women-safety PWA: web app + FastAPI backend + database + ML analysis.

```
vizhira/
  frontend/  web app (PWA: manifest, service worker, logo)
  backend/   FastAPI + SQLAlchemy (SQLite default, PostgreSQL optional) + tests
  ml/        starter dataset, evaluation script, notes
  docker-compose.yml, render.yaml, DEPLOY.md
```

## Run in VS Code
```
cd backend
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open http://localhost:8000 (API docs: /docs). Upgrading from an older zip? Delete `backend/vizhira.db` once (new columns/tables).
PostgreSQL: `docker compose up --build`. Free HTTPS hosting: see `DEPLOY.md`.

## What is implemented (by phase)
1. **UI/PWA** – pink theme, logo, illustrations, installable, offline shell, dark mode.
2. **Auth and roles** – register/login/reset, bcrypt, JWT, lockout; roles `user`, `responder`, `ngo`, `admin`.
3. **Database and APIs** – users, trusted_contacts, emergency_incidents, incident_reports, incident_locations, notifications, notification_delivery_logs, ai_predictions, safety_resources, audit_logs, location_shares.
4. **SOS and contacts** – hold-to-activate, countdown, call/SMS buttons, optional server SMS (below).
5. **GPS and reports** – coordinates, incident reports with photo, offline queue, idempotent sync.
6. **AI/ML** – category classifier (TF-IDF + Logistic Regression) with confidence, influencing words, next steps; severity (Random Forest once 30+ reports, otherwise a keyword rule); K-Means hotspots; Isolation Forest unusual days; weekly trend. Shows "Insufficient data for reliable analysis." when data is too thin. Run `python ml/train_eval.py` for evaluation.
7. **Admin dashboard** – real database numbers, charts, users/roles, audit log, resources editor, CSV and PDF reports.
8. **Response console** – responders/NGOs see SOS events and reports, set status, assign team members; users see the status.
9. **Live location sharing** – opt-in, 1/4/8 hours, private link, stop any time. Contacts open the link (no account needed), see the latest position, call the emergency number and tap "I have seen this"; the sender sees the reply.
10. **Tests** – `cd backend && pytest -q` (auth, roles, duplicate sync, privacy between users, sharing/revocation, AI, reports).

## SMS alerts (optional)
Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM` (and `PUBLIC_URL`). Contacts must be saved as `+countrycode...`.
Without these keys no SMS is sent and the app says so. With keys, the status is only ever "accepted by provider" or "failed" – never "delivered".

## Honest limitations
- The starter ML dataset (42 phrases) was written for this project; it is a demo seed, not real incident data (accuracy on it is about 0.5 in cross-validation). Use a properly sourced dataset before trusting results. All AI output is an estimate, not proof of danger or safety.
- Live location updates only while the sender's page stays open (browsers pause background pages). Anyone holding the link can see the location until it is stopped or expires.
- Offline SOS cannot send SMS or calls by itself; the buttons open the phone's own apps. Server alerts happen after sync.
- Hotspot and trend sections need enough records (10+ points, 14+ days, 6+ weeks).
- Password reset uses a security question (no email service). No refresh tokens. Notifications to contacts are SMS or the tracking link only (no push).
- Not done: email verification, native/background shake, map tiles, multi-language UI, load testing.
- Helpline numbers (112, 1091, 181) in the Learn tab are for India; verify for your region.
