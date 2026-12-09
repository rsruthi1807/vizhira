# Deploy VIZHIRA with free HTTPS (Render)

Why deploy: phones need HTTPS for install, GPS and login. Render gives HTTPS automatically.

1. Create a GitHub account and a new repository. Upload the whole `vizhira` folder contents
   (`backend/`, `frontend/`, `render.yaml`, ...) to the repo root.
2. Sign up at https://render.com (GitHub login).
3. **New > Blueprint**, pick your repo. Render reads `render.yaml`, creates the web service and a Postgres database.
4. When asked for `ADMIN_EMAIL`, enter the email you will register with (that account becomes admin). Set `PUBLIC_URL` to your final `https://...onrender.com` address (used in SMS tracking links). `EMERGENCY_NUMBER` is the number shown on the contact tracking page (default 112; change it for your region). SMS keys (`TWILIO_*`) are optional.
5. Wait for the deploy. Your app is at `https://vizhira-xxxx.onrender.com`.
6. Open it on your phone in Chrome, register with the admin email, then use **Install app / Add to Home screen**.

## Free-tier facts (checked on render.com/docs/free)
- A free web service sleeps after 15 minutes without traffic. The next visit takes about 1 minute to wake up. Open the link once before your demo.
- Its disk is ephemeral, so SQLite would be erased. That is why this setup uses Postgres.
- Free Render Postgres expires 30 days after creation. For longer use, upgrade it, or make a free Postgres elsewhere
  (for example Neon or Supabase; check their current free limits) and paste its connection string into `DATABASE_URL`.
- Free tiers change. Verify limits on the provider's site.

## Before real use
Add an SMS/notification service, a backup plan for the database, and review privacy rules for storing location data.
