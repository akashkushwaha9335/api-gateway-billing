# Smart API Gateway & Subscription Billing System

A SaaS-style backend built with Django REST Framework. Customers get an API key and call a pincode lookup API through a **gateway** that handles authentication, plan-based rate limiting and usage metering. At the end of each month the system **generates invoices automatically**, and customers pay them online (Cashfree sandbox).

## Features

- **API key authentication**: keys are shown once and only a SHA-256 hash is stored; keys can be revoked.
- **Subscription plans** (Free, Pro) with per-minute and per-day request limits.
- **Rate limiting** with Redis (fixed window, per user, per plan). Blocked requests do not use up the daily quota.
- **Usage metering**: every authenticated request is logged (endpoint, status, response time).
- **Monthly invoicing**: a Celery beat job runs on the 1st of every month and bills the previous month. The command is idempotent (no duplicate invoices).
- **Online payment** with Cashfree (sandbox). Payment status is verified **server-side** by asking Cashfree, never by trusting the browser.
- **Interactive API docs** (Swagger UI and ReDoc) generated with drf-spectacular.
- **51 automated tests** that run without Redis or internet access.

## Architecture

```mermaid
flowchart LR
    Client["Client (X-API-Key header)"] --> Gateway["Django + DRF gateway"]
    Gateway --> Auth{"API key valid?"}
    Auth -- no --> E401["401"]
    Auth -- yes --> Sub{"Active subscription?"}
    Sub -- no --> E403["403"]
    Sub -- yes --> Rate{"Within plan limit? (Redis)"}
    Rate -- no --> E429["429"]
    Rate -- yes --> View["Pincode lookup"]
    View --> Log[("UsageLog")]
```

```mermaid
flowchart LR
    Beat["Celery beat: 1st of month, 02:00 IST"] --> Worker["Celery worker"]
    Worker --> Gen["generate_invoices"]
    Gen --> Inv[("Invoice")]
    Inv --> Pay["Customer pays via Cashfree"]
    Pay --> Verify["Server verifies order status"]
    Verify --> Paid["Invoice marked paid"]
```

## Tech stack

Python, Django, Django REST Framework, Redis, Celery (beat + worker), SQLite (development), Cashfree (sandbox), drf-spectacular.

## API overview

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/pincode/{code}/` | Pincode lookup (needs an active subscription, rate limited) |
| GET | `/api/billing/invoices/` | List my invoices |
| POST | `/api/billing/invoices/{id}/pay/` | Start payment, returns a Cashfree `payment_session_id` |
| POST | `/api/billing/invoices/{id}/verify/` | Verify payment with Cashfree and mark the invoice paid |
| GET | `/api/docs/` | Swagger UI |

All endpoints (except the docs) need the header `X-API-Key: sk_...`.

## Design decisions

- **Hashed API keys**: a leaked database does not leak usable keys.
- **Rate limit per user, not per key**, so creating more keys cannot bypass a plan's quota.
- **Fixed-window counters in Redis** using atomic `INCR`: simple and fast. Known trade-off: bursts around a window boundary.
- **Invoices store a snapshot** of the plan name and price, so old invoices do not change when plans change.
- **Money uses `Decimal`**, never `float`.
- **Billing endpoints are not rate limited or logged** as usage, so unpaid users can still pay and bills do not count themselves.
- **Timezone is Asia/Kolkata** so "previous month" and the beat schedule agree.

## Getting started (Windows)

Requirements: Python 3.11+, Redis (Memurai works on Windows), Git.

```bash
git clone https://github.com/<akashkushwaha9335>/<api-gateway-billing>.git
cd <api-gateway-billing>
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```
CASHFREE_APP_ID=your_sandbox_app_id
CASHFREE_SECRET_KEY=your_sandbox_secret_key
```

Set up the database and sample data:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py load_pincodes data/pincodes.csv
```

In the admin (`/admin/`) create two plans (Free and Pro), a user and a subscription. Create an API key for the user from the Django shell:

```bash
python manage.py shell
>>> from django.contrib.auth.models import User
>>> from accounts.models import APIKey
>>> api_key, raw_key = APIKey.create_for_user(User.objects.get(username="testuser"))
>>> print(raw_key)
```

Run the services (each in its own terminal, Redis must be running):

```bash
python manage.py runserver
celery -A config worker -l info --pool=solo
celery -A config beat -l info
```

`--pool=solo` is needed for Celery on Windows.

Try it:

```bash
curl.exe -H "X-API-Key: sk_your_key" http://127.0.0.1:8000/api/pincode/110001/
```

Open `http://127.0.0.1:8000/api/docs/` for the interactive docs. The page `/pay/` is a small test page for the sandbox payment flow.

## Running the tests

```bash
python manage.py test
```

The tests use an in-memory cache and mocked Cashfree responses, so they need neither Redis nor internet.

## Project structure

```
accounts/   API keys, hashing, API key authentication
billing/    plans, subscriptions, invoices, payment API, Celery task
gateway/    pincode API, rate limiting, usage log middleware
config/     settings, URLs, Celery app, test helpers
data/       sample pincode CSV
```

## Roadmap

- Docker and PostgreSQL setup
- Deployment
- Webhook-based payment confirmation
- Per-key usage dashboard

## Author

<Akash Kushwaha>, <akashkushwaha0219@gmail.com> | [GitHub](https://github.com/<akashkushwaha9335>>)