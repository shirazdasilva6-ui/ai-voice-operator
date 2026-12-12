# AI Voice Operator

[![ci](https://github.com/shirazdasilva6-ui/ai-voice-operator/actions/workflows/ci.yml/badge.svg)](https://github.com/shirazdasilva6-ui/ai-voice-operator/actions/workflows/ci.yml)

**An AI receptionist that answers phone calls and WhatsApp messages, qualifies leads, books meetings in Calendly and logs everything in HubSpot, at a fraction of the cost of a human SDR.**

> 🔴 **Live demo:** `https://<your-app>.vercel.app` · **Call it:** `+1 (XXX) XXX-XXXX` · **WhatsApp:** `+1 (XXX) XXX-XXXX`
> 🎥 **3-min walkthrough:** `https://loom.com/share/<id>`

![dashboard](docs/dashboard.png)

---

## Results

Every number below comes from `GET /metrics`, which reads the `calls` and `tool_events` tables. Make real calls and run the load test, then paste in what the endpoint returns. **Never hand-edit these numbers.**

| Metric | Live (real phones) | Load test (`api/scripts/simulate_calls.py`) |
|---|---|---|
| Conversations handled | `__` | `__` |
| Avg cost per call (Vapi-reported `cost`) | `$__` | n/a (no real billing) |
| Human SDR cost per call (assumption below) | $7.00 | $7.00 |
| Cost reduction | `__%` | n/a |
| Tool round-trip latency p50 / p95 | `__ms / __ms` | `__ms / __ms` |
| Voice turn latency p50 (Vapi call analytics) | `__s` | n/a |
| Lead → booked meeting rate | `__%` | `__%` |

**How the human baseline is calculated:** a $28/hr loaded SDR cost × 15 min per inbound lead (talk time + CRM entry + scheduling) = $7.00. You can change it with `HUMAN_COST_PER_CALL`.

---

## What it does

1. **Answers.** An inbound call hits a Twilio number routed through Vapi (STT → LLM → TTS). A WhatsApp message hits the Twilio WhatsApp webhook.
2. **Qualifies.** The LLM pulls out BANT signals (budget, authority, need, timeline) and calls `qualify_lead`. **The LLM extracts and deterministic code decides:** [`qualify.py`](api/app/agent/qualify.py) scores the lead 0–100 and is unit-tested.
3. **Books.** Qualified leads get real open slots from the Calendly API. A single-use booking link goes out by SMS for voice callers or in the chat for WhatsApp.
4. **Logs.** Every lead is upserted into HubSpot (search by phone, then create or patch) with `hs_lead_status` mapped from the pipeline state.
5. **Bills and onboards.** The business owner pays through Stripe Checkout. Once the payment has **cleared**, the client is set up with no manual steps: the API creates their Vapi assistant, buys a local Twilio number in their country, connects the two and emails onboarding instructions via Resend ([`provisioning.py`](api/app/provisioning.py)).
6. **Reports.** A Next.js 16 dashboard shows volume, cost per call, latency, booking rate and recent calls (phone numbers masked).

## Haygon & Co. concierge + client ledger

A second agent for luxury houses (yacht charter, private aviation, villas, fine property, motor cars). It answers guests on the website or WhatsApp, learns what they want, hands serious requests to a broker and keeps a private record of every guest.

| Piece | Where |
|---|---|
| Enquiry rules (destination, dates, party, budget; deterministic, unit-tested) | [`concierge/enquiry.py`](api/app/concierge/enquiry.py) |
| House voice, AI disclosure, guardrails | [`concierge/prompts.py`](api/app/concierge/prompts.py) |
| Tools: `record_enquiry`, `save_guest_details`, `save_preference`, `hand_to_broker` | [`concierge/tools.py`](api/app/concierge/tools.py) |
| Ledger data layer | [`ledger.py`](api/app/ledger.py), [`003_client_ledger.sql`](supabase/migrations/003_client_ledger.sql) |
| Public chat API: `POST /concierge/session`, `POST /concierge/chat` | [`routes/concierge.py`](api/app/routes/concierge.py) |
| Staff API (dashboard token): `GET /ledger/clients`, `GET/POST /ledger/clients/{id}`, `POST /ledger/clients/{id}/preferences` | [`routes/ledger.py`](api/app/routes/ledger.py) |
| Web: `/concierge` (guest chat), `/ledger`, `/ledger/[id]` | [`web/app`](web/app) |

**How it decides.** As with Ava, the model extracts and code decides: below `CONCIERGE_MIN_BUDGET_EUR` (default €20,000 a week) the guest is thanked courteously; once destination, dates, party size and budget are known the request is `qualified`; `hand_to_broker` only works after that, and a hand-over is never pulled back by a later detail.

**What the model may write.** Guest details it is told (name, email, phone, home city, languages, travelling party), preferences and the request. It cannot set a guest's standing (new, returning, private) or read or write staff notes; those are for the house alone and are never put in the prompt.

**Public endpoint safety.** Session ids are server-issued UUIDs; messages are capped at 2,000 characters; each session gets `CONCIERGE_RATE_PER_MINUTE` messages a minute (each address three times that). The limiter is in memory, so run one API instance or move it to a shared store before scaling out. Behind a proxy, start uvicorn with `--proxy-headers` so the limiter sees guests' real addresses. Set `CONCIERGE_PUBLIC=false` to switch the public chat off.

**WhatsApp.** `WHATSAPP_AGENT=concierge` sends WhatsApp to the concierge instead of Ava. Each agent keeps its own conversation history.

**The web ledger has no login of its own,** the same as the existing dashboard: it reads the API with the server-side `DASHBOARD_TOKEN`. Put the web app behind access control (for example Vercel password protection or Cloudflare Access) before it holds real guests. Set `NEXT_PUBLIC_API_URL` at build time to the public API address so the guest chat can reach it, and set `WEB_ORIGIN` on the API to the site's origin.

**Privacy.** The ledger holds personal data. Before going live, publish a privacy notice covering it, agree a retention period, honour deletion requests (deleting a row in `clients` removes its preferences and request; also delete that guest's rows in `messages`, keyed by `guest_key`) and keep the AI disclosure shown under the chat.

## Architecture

```mermaid
flowchart LR
  Caller((Caller)) -->|PSTN| Twilio
  Twilio --> Vapi[Vapi: STT → LLM → TTS]
  Vapi -->|tool-calls / end-of-call-report| API
  WA((WhatsApp user)) --> TwilioWA[Twilio WhatsApp] -->|signed webhook| API
  API[FastAPI] --> Agent[Claude tool-use loop]
  Agent --> Q[qualify.py<br/>deterministic BANT score]
  API --> Cal[Calendly API]
  API --> HS[HubSpot CRM]
  API --> SMS[Twilio SMS]
  API --> DB[(Postgres / Supabase)]
  Stripe -->|signed webhook| API
  Web[Next.js 16 dashboard] -->|/metrics /calls| API
```

```
ai-voice-operator/
├── docker-compose.yml
├── supabase/migrations/      001_init.sql · 002_provisioning.sql
├── api/                      FastAPI
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py · db.py · security.py
│   │   ├── provisioning.py   paid checkout → assistant + number + onboarding email
│   │   ├── agent/            prompts · tools (shared registry) · chat (WhatsApp loop) · qualify (scoring)
│   │   ├── integrations/     calendly · hubspot · twilio_client
│   │   └── routes/           vapi · whatsapp · metrics · billing
│   ├── scripts/              simulate_calls.py · provision.py
│   └── tests/                qualify · security · provisioning · provisioning_db (real Postgres)
├── web/                      Next.js 16 dashboard
└── .github/                  CI workflow · Dependabot
```

### Design decisions

| Decision | Why |
|---|---|
| LLM extracts signals and code scores them | Qualification is auditable and testable, and a prompt change can't change who gets booked. |
| One tool registry for voice and WhatsApp | Same business logic on both channels. `GET /vapi/assistant-config` generates the Vapi config from it. |
| Booking link by **SMS** for voice callers | WhatsApp only allows business-initiated messages outside the 24h window through approved templates. SMS has no such limit. |
| Idempotent `end-of-call-report` (`on conflict (external_id) do nothing`) | Vapi retries webhooks, so a retry can't create a duplicate call. |
| Twilio signature validation, Vapi shared secret, Stripe signature check | All webhooks are public URLs, so unsigned requests are rejected. |
| Tool errors are returned to the model, not raised | A failed HubSpot call doesn't hang up on a customer. |
| Load-test calls are prefixed `sim-` and skip HubSpot and SMS | They never pollute the CRM, text fake numbers or mix with live metrics. |
| Every integration runs in demo mode without keys | `docker-compose up` works with no accounts. |
| Provisioning starts only when `payment_status` is `paid` | Bank debits complete checkout *before* the money arrives; numbers cost real money, so we wait for `async_payment_succeeded`. |
| Each provisioning step is saved before the next, and a run older than 15 min can be reclaimed | A crash or restart resumes where it stopped instead of stranding a paying client. |
| Purchased numbers are tagged `vo-<customer id>` in Twilio | A retry after a crash reuses the number instead of buying a second one. |
| Release the number only on `customer.subscription.deleted` | A churned client's number would otherwise bill every month. `subscription.updated` (including a pending cancel) leaves them live until their paid period actually ends. |
| `/ready` checks the database, `/health` doesn't | Monitors watch `/ready`, so a dead database pages you. `/health` stays a cheap "process is up" check. |

## Run it

```bash
cp .env.example .env            # optional; runs in demo mode with no keys
docker-compose up --build
# dashboard → http://localhost:3000    API docs → http://localhost:8000/docs

docker-compose exec api python -m scripts.simulate_calls --n 800
docker-compose exec api pytest -q
```

**Database already exists?** Postgres only runs migrations when its volume is first created. After pulling a new migration, apply it yourself (each one is safe to re-run):

```bash
docker-compose exec db psql -U postgres operator -f /docker-entrypoint-initdb.d/002_provisioning.sql
```

> ⚠️ **Before deploying, run `supabase/migrations/002_provisioning.sql` on your Supabase database.** Without it, the first paid checkout fails.

### Try it by hand (be Vapi yourself)

Send the same webhook Vapi sends during a call. Use a call id starting with `sim-`, otherwise your test counts as a live call (and with real keys it would create a HubSpot contact).

```bash
curl -s -X POST localhost:8000/vapi/webhook -H 'Content-Type: application/json' -d '{
  "message": {"type": "tool-calls",
    "call": {"id": "sim-manual-1", "customer": {"number": "+15559990001"}},
    "toolCallList": [{"id": "t1", "function": {"name": "qualify_lead",
      "arguments": {"budget_usd": 8000, "is_decision_maker": true,
                    "need": "We miss calls after hours", "timeline_days": 14}}}]}}'
```

PowerShell (`curl` there is an alias for something else):

```powershell
$body = @{ message = @{ type = "tool-calls"
  call = @{ id = "sim-manual-1"; customer = @{ number = "+15559990001" } }
  toolCallList = @(@{ id = "t1"; function = @{ name = "qualify_lead"; arguments = @{ budget_usd = 500 } } }) } } | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Post -Uri http://localhost:8000/vapi/webhook -ContentType 'application/json' -Body $body
```

| You send | `result` you get back | Why |
|---|---|---|
| `budget_usd: 500` | `"status": "disqualified"` | Below the $1,000 floor in `qualify.py`, so no need to ask more |
| `budget_usd: 8000` only | `"status": "needs_info"` + the 3 missing fields | The model is told which questions to ask next |
| All four fields, strong values | `"status": "qualified", "score": 100` | Next the agent offers slots and calls `book_meeting` |
| `book_meeting` before qualifying | `"error": "Lead is not qualified. Do not book."` | Code, not the model, decides who gets booked |
| Any request with a wrong `x-vapi-secret` (when `VAPI_SECRET` is set) | HTTP 401 | Webhook authentication |

### Connect real phone and WhatsApp

1. `ngrok http 8000`, then set `PUBLIC_BASE_URL` to the ngrok URL.
2. **Vapi:** import your Twilio number and create the assistant from `curl -H "Authorization: Bearer $DASHBOARD_TOKEN" localhost:8000/vapi/assistant-config` (the config contains your system prompt, so it's private). Set the server secret to `VAPI_SECRET`.
3. **Twilio WhatsApp sandbox:** set "When a message comes in" to `<PUBLIC_BASE_URL>/whatsapp/webhook`.
4. **Calendly:** personal access token plus `CALENDLY_EVENT_TYPE_URI`.
5. **HubSpot:** private app with `crm.objects.contacts.read/write` scopes.
6. **Stripe:** `stripe listen --forward-to localhost:8000/billing/webhook`.

### Turn on automatic client setup

Paid checkout → Vapi assistant + local Twilio number + onboarding email. Set these in `.env` (names match `.env.example`):

| Variable | What it's for |
|---|---|
| `STRIPE_PRICE_IDS`, `STRIPE_SETUP_PRICE_IDS` | Monthly and one-off prices per country, as JSON: `{"US": "price_...", "GB": "price_..."}` |
| `VAPI_API_KEY` | Creates each client's assistant and attaches their number |
| `TWILIO_BUNDLE_SIDS`, `TWILIO_ADDRESS_SIDS` | Needed before Twilio will sell **GB/AU** numbers (regulatory approval) |
| `RESEND_API_KEY`, `RESEND_FROM` | Onboarding emails (logged instead of sent when unset) |
| `OPS_EMAIL` | Where "manual number needed" and failure alerts go |

Supported countries: **US, GB, AU, AE.** AE local numbers usually can't be bought through the API, so those clients land in `needs_manual_number` and you get an email. Once you've attached a number by hand, finish their setup with:

```bash
docker-compose exec api python -m scripts.provision <customer_id>
```

> Each run buys a real phone number. Set a **billing limit in Twilio** before testing.

**When things don't go to plan:**

- **No email on the checkout:** the client still goes live, and the onboarding email goes to `OPS_EMAIL` to forward by hand.
- **Subscription ends:** the client's Vapi number and assistant are deleted and the Twilio number is released (`provisioning_status = cancelled`). If that fails, the row keeps its status, `provisioning_error` says why, and ops is emailed.
- **Monitoring:** point uptime checks at `GET /ready`, which returns 503 when the database is unreachable. `/health` only proves the process is up.

## Stack

Next.js 16 · FastAPI · Postgres (Supabase in prod) · Twilio Voice / SMS / WhatsApp · Vapi · Claude tool use · Calendly API · HubSpot CRM API · Stripe Billing · Docker

## Roadmap

- [ ] Stripe metered billing per voice minute (Billing Meter events)
- [ ] Warm transfer to a human when the score is 80+ and it's business hours
- [x] One assistant and number per customer, provisioned on checkout and released on cancellation
- [ ] Multi-tenant data: split calls, Calendly and HubSpot per customer (the webhook URL already carries `?customer=`), with row-level security
- [ ] Async WhatsApp replies via the REST API (Twilio's webhook timeout is 15s)
