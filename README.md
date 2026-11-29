# Tuition Connect

<div align="center">
  <img src="https://readme-typing-svg.demolab.com?font=Poppins&weight=700&size=28&pause=1200&color=1D9BF0&center=true&vCenter=true&width=900&lines=Tutor+Discovery+Platform+Built+With+Django;Role-Based+Onboarding+%2B+Payments+%2B+Chat;Home+Tuition+And+Coaching" alt="Typing banner" />
</div>

<div align="center">
  <img src="https://img.shields.io/badge/Django-5.2-0d3b2e?style=for-the-badge&logo=django&logoColor=white" alt="Django 5.2 LTS" />
  <img src="https://img.shields.io/badge/Channels-WebSockets-1b4965?style=for-the-badge&logo=django&logoColor=white" alt="Channels" />
  <img src="https://img.shields.io/badge/PostgreSQL-Production-264653?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/SQLite-Development-4c956c?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/Razorpay-Integrated-2457f5?style=for-the-badge" alt="Razorpay" />
</div>

<p align="center">
  <b>Tuition Connect</b> is a full-stack Django marketplace for connecting students and parents with tutors through rich tutor profiles, onboarding, filtering, payments, and chat.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Status-Active%20Development-0f766e?style=flat-square" alt="Status" />
  <img src="https://img.shields.io/badge/Demo%20Seed-Kolkata%20Tutors-f59e0b?style=flat-square" alt="Demo seed" />
  <img src="https://img.shields.io/badge/Deploy-Render%20Ready-7c3aed?style=flat-square" alt="Deploy ready" />
</p>

---

## Snapshot

```text
Students/Parents -> Search tutors -> Filter -> View profile -> Chat / Connect
Tutors -> Register -> Complete onboarding -> Save a private profile or pay once to publish
Admins -> Track users, tutor activity, and payment metrics
```

Tutors choose home tuition or coaching. Coaching profiles show the centre address and number of students. A dummy ID can finish onboarding privately and publish later after paying the one-time platform registration fee.

## Highlights

- Modular Django monolith with focused apps for `accounts`, `tutors`, `payments`, `dashboard`, and `chat`
- Custom user model with tutor, parent/student, and admin roles
- Multi-step tutor onboarding with profile details, subjects, languages, pricing, and location
- Tutor directory with filtering by subject, language, grade level, teaching method, experience, and price
- Razorpay payment flow for tutor registration fees
- Real-time chat foundation powered by Django Channels
- Production startup installs subject and language choices. Local demo accounts are opt-in.
- Docker, Render, PostgreSQL, and SQLite support

## Architecture

### Apps

- `apps/accounts`
  Handles auth, onboarding, custom user model, tutor profiles, parent profiles, OTP flow, and account pages.
- `apps/tutors`
  Handles tutor directory, search, filters, subjects, languages, reviews, and seed data.
- `apps/payments`
  Handles Razorpay order creation, payment verification, webhooks, and payment records.
- `apps/dashboard`
  Handles admin analytics and user management views.
- `apps/chat`
  Handles inbox, thread views, message persistence, and WebSocket consumers.

### Core Data Flow

```text
User
├── TutorProfile
│   ├── Subjects (many-to-many)
│   ├── Languages (many-to-many)
│   └── Payments / Reviews
└── ParentProfile
    ├── Preferred Subjects
    └── Preferred Languages
```

## Tech Stack

| Layer | Tools |
|---|---|
| Backend | Django 5.2 LTS, Django Channels, Daphne |
| Database | PostgreSQL in production, SQLite in development |
| Auth | Django Allauth, custom email/phone backends, OTP flow |
| Payments | Razorpay |
| Frontend | Django templates, custom CSS, vanilla JavaScript |
| Realtime | WebSockets via Channels |
| Security | Argon2, Django Axes, CSRF and proxy-aware production settings |
| Deployment | Docker, Docker Compose, Render |

## Project Structure

```text
Tuition_Connect/
├── apps/
│   ├── accounts/
│   ├── tutors/
│   │   └── management/commands/seed_data.py
│   ├── payments/
│   ├── dashboard/
│   └── chat/
├── config/
│   ├── settings/
│   │   ├── base.py
│   │   ├── development.py
│   │   └── production.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── templates/
├── static/
├── media/
├── build.sh
├── start.sh
├── Dockerfile
├── docker-compose.yml
├── manage.py
└── requirements.txt
```

## Local Setup

### 1. Create environment

```powershell
python -m venv venv
venv\Scripts\Activate
pip install -r requirements.txt
```

### 2. Configure environment variables

Create a `.env` file in the project root.

```env
DJANGO_SECRET_KEY=replace_me
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000

DATABASE_URL=
REDIS_URL=

GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=

RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=

OTP_EXPIRY_SECONDS=300
GEOAPIFY_API_KEY=
```

### 3. Run migrations and seed data

```powershell
venv\Scripts\python manage.py migrate
venv\Scripts\python manage.py seed_data --lookups-only
```

### 4. Start the app

```powershell
venv\Scripts\python manage.py runserver
```

Open: `http://127.0.0.1:8000/`

## Demo Seed Data

The project now seeds a fuller demo dataset with:

- Kolkata-based tutor profiles with Indian names
- Subjects, languages, pricing, contact details, bios, and coordinates
- Parent demo accounts
- Tutor reviews

Run manually:

```powershell
venv\Scripts\python manage.py seed_data
```

Use the full seed command only on a local demo database. Render starts with reference data only.

## Docker

```bash
docker compose up --build
```

Services:

- Web app on port `8000`
- PostgreSQL on port `5432`
- Redis on port `6379`

## Core Routes

| Route | Purpose |
|---|---|
| `/` | Landing page |
| `/accounts/login/` | Email login |
| `/accounts/register/` | Role-based registration |
| `/accounts/phone/login/` | OTP login |
| `/accounts/onboarding/<step>/` | Tutor onboarding |
| `/accounts/profile/` | Tutor or parent profile |
| `/tutors/` | Tutor directory |
| `/tutors/<id>/` | Tutor detail page |
| `/payments/checkout/` | Tutor payment checkout |
| `/payments/verify/` | Payment verification endpoint |
| `/payments/webhook/` | Razorpay webhook |
| `/chat/` | Chat inbox |
| `/admin/` | Custom admin dashboard |
| `/health/` | Health check |

## Deployment Notes

### Heroku

Run one Basic web dyno using the Python buildpack. The `Procfile` starts Daphne and applies migrations and reference data in the release phase. The app uses its existing PostgreSQL database and database sessions. One web process handles HTTP and WebSocket chat.

- Set `DJANGO_SETTINGS_MODULE=config.settings.production`, `DJANGO_SECRET_KEY`, and the existing `DATABASE_URL` in the app's config vars. Set `PUBLIC_SITE_URL=https://tuitionfinder.tech` and include `tuitionfinder.tech`, `www.tuitionfinder.tech` and the assigned Heroku hostname in `DJANGO_ALLOWED_HOSTS`.
- Add both custom domains in Heroku, point each DNS record at its assigned Heroku DNS target, and enable automatic certificate management.
- Keep the R2 bucket private. Set `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY` using credentials scoped to that bucket. Copy existing profile images from the original media volume with their original `profile_photos/...` object keys. Profiles store those keys in PostgreSQL. Django checks profile visibility before issuing a two-minute download link.
- Set the live Razorpay key pair and webhook signing secret as config vars. Register `https://tuitionfinder.tech/payments/webhook/` for `payment.captured` and `payment.failed` in the live Razorpay dashboard with the same signing secret. For Google sign-in, register `https://tuitionfinder.tech/accounts/google/login/callback/` in the OAuth client.

### Render

Set the build command to `bash build.sh` and start command to `bash start.sh`. Both scripts apply pending migrations and install subject and language choices. The start script launches Daphne.

- Set `DATABASE_URL` to the existing PostgreSQL database, `DJANGO_SETTINGS_MODULE=config.settings.production`, a strong `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS` for the public domain. The application uses Django Channels for WebSocket chat.
- Set `REDIS_URL` when running multiple instances so sessions and chat messages work across workers. For uploaded photos set `MEDIA_ROOT` to a persistent disk mount.
- For live checkout set `RAZORPAY_KEY_ID` (live key), `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET`. Tutor publication costs a fixed ₹49 once. Collections settle to the bank account linked to the live Razorpay merchant. Configure automatic capture and subscribe the HTTPS endpoint `/payments/webhook/` to `payment.captured` and `payment.failed` in the live merchant dashboard. Put secrets in Render environment settings. [Razorpay integration](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/)
- Indian PIN and postal locality lookup includes the [GeoNames India postal dataset](https://download.geonames.org/export/zip/IN.zip) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Refresh `apps/accounts/data/geonames-IN.zip` from that URL. Postal coordinates describe an approximate area. Street search uses Photon (OpenStreetMap) or an optional `GEOAPIFY_API_KEY`. Set `PHOTON_BASE_URL` to use a dedicated instance. Browser location requires HTTPS or localhost and permission. A device pin can be selected when reverse geocoding is unavailable.
- SMS sign-in and password recovery use `SMS_PROVIDER_SID`, `SMS_PROVIDER_AUTH_TOKEN` and `SMS_PROVIDER_PHONE`. Use a sender and route enabled for the countries you serve. For Indian recipients, check the sender registration and template requirements of your route. [Twilio India SMS guidelines](https://www.twilio.com/en-us/guidelines/in/sms)
- Password users enable recovery under **My Profile → Verify your mobile number** with their current password and an SMS code. **Forgot your password?** on the sign-in screen sends a separate, browser-bound code to that verified number. The default expiry is five minutes.

### Welcome email

A successful sign-in sends a personalised HTML email with a plain-text alternative to accounts with an email address. Local development prints the message to the console. Set `PUBLIC_SITE_URL` to your public HTTPS origin (Render's service URL is the default on Render).

For Gmail on free Render, enable the Gmail API in Google Cloud, create an OAuth client, and authorize the sending mailbox with offline access and the `https://www.googleapis.com/auth/gmail.send` scope. Set `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` and `DEFAULT_FROM_EMAIL` in **Render → Environment**. The From address must belong to the authorized mailbox or a configured sending alias. Use the production OAuth consent configuration for ongoing delivery. [Gmail sending guide](https://developers.google.com/workspace/gmail/api/guides/sending) · [Google offline access](https://developers.google.com/identity/protocols/oauth2/web-server#offline)

For a host that permits outbound SMTP, an alternative is `EMAIL_HOST`, `EMAIL_PORT=587`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL`. Use the provider-issued SMTP credential. Render free web services block outbound SMTP ports. [Render free service limits](https://render.com/docs/free)

The upgrade hides unpaid listings and disables previously seeded accounts under the reserved demo domain. Existing paid tutors keep their payment status. Tutors with the older online/offline or college answers choose their new setting and grade on the teaching preferences screen.

## Security

- Argon2 password hashing
- Django Axes lockout protection
- CSRF protection and trusted origins support
- Secure proxy settings for hosted deployments
- Session hardening in production

## Author

**Pawan Kumar**

- [GitHub source code](https://github.com/Pawan-1809/Tuition_help)
- [Contact support](mailto:findtutor.support@gmail.com), [request a feature](mailto:findtutor.support@gmail.com?subject=Tuition%20Connect%20feature%20request) or [report a bug](mailto:findtutor.support@gmail.com?subject=Tuition%20Connect%20bug%20report).

---

<div align="center">
  <sub>Built for discoverability, onboarding clarity, and faster tutor-student matching.</sub>
</div>
