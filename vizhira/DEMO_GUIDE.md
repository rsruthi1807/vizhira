# VIZHIRA – Demo and viva guide

## 10-minute demo script
1. **Landing/Register** – show logo, register `admin@yourmail` (the `ADMIN_EMAIL`). Mention bcrypt + JWT + lockout.
2. **Contacts + profile** – add a contact in `+91...` format; set blood group in Settings.
3. **Online SOS** – hold the red button, show the 5 s cancel countdown, then the event. Point at the honest text:
   "No alert delivered" / "SMS not configured" (or "accepted by provider" if Twilio keys are set).
4. **Offline SOS** (use a real phone, turn on airplane mode) – SOS saves as *Pending Sync*, pill says OFFLINE.
   Turn the network on: pill goes SYNCING → SYNCED. Show server history has it once (idempotency key).
5. **Live location** – start sharing, open the link in another browser, press "I have seen this", show the reply on the sender.
6. **Report + AI check** – type a sentence, show category, confidence, influencing words, next steps and the disclaimer.
   Type nonsense to show "Insufficient data for reliable analysis."
7. **Console** – make a second account a *responder* (Users tab), update a case status, assign it; show the user's History updates.
8. **Dashboard** – numbers come from the database; download the PDF/CSV.

## Prepare before the demo
- Open the deployed link 2 minutes early (free hosts sleep after inactivity).
- Install the PWA on the phone and open it once online.
- Create 12+ SOS events/reports over several days only if you have real test data; otherwise the hotspot/trend cards correctly say "Insufficient data".
- Do not present demo records as real incidents.

## Likely viva questions
- *Why offline-first?* Phones lose signal exactly when help is needed; data is saved locally first and synced with idempotency keys.
- *Can the app send SMS offline?* No. Browsers cannot. The app opens the phone's SMS/dialer; server SMS happens after sync (optional gateway).
- *How is privacy handled?* Location sharing is opt-in, link-based, expires, revocable; contacts see first name only; anonymous reports hide the reporter from staff; CSV/PDF exports have no names and rounded coordinates; users can delete all their data; staff views are audit-logged.
- *How accurate is the AI?* On the 42-phrase demo seed cross-validated accuracy is about 0.5; it learns from stored reports and reports "insufficient data" when unsure. A properly sourced dataset is the next step.
- *What would you add next?* Email/phone verification, push notifications, refresh tokens, larger dataset, native app for background shake/location.
