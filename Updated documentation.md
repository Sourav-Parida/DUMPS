# Shero Support Bot: Architecture & API Routes

**Repository:** `zyr-ux/Shero-Support-Bot` (`https://github.com/zyr-ux/Shero-Support-Bot`).

**Verification status:** The repository contents could not be accessed for inspection. The following is a **proposed folder structure and route design**, not a description of existing GitHub files or implemented endpoints. Preserve existing code and reconcile these suggestions with the repository before merging.

## 1. Project overview

The system provides a customer chatbot for FAQ answers and order status, with fallback retrieval and human escalation. A separate reviewer workspace processes tickets. The customer and admin can track ticket progress on a dedicated **Track Ticket** page. **Reviewer replies are not inserted into the chatbot conversation.**

**Technology:** Python 3.11+, Streamlit (customer/admin UI), FastAPI (backend), SQLite (persistent data), synthetic CSVs for initial data, and optional external FAQ provider configured through `.env`.

## 2. End-to-end architecture

1. **Authentication:** Sign in and identify `customer` or `reviewer/admin` role. Redirect to the corresponding workspace.
2. **Customer chat:** A message reaches the chatbot orchestration service. Intent routing selects greeting, FAQ, order lookup, or escalation.
3. **FAQ:** Search approved FAQs first. If unavailable or low-confidence, run local keyword matching. If that also fails, optionally query an alternate FAQ provider configured on the server. Do not fabricate an answer. Offer escalation when unresolved.
4. **Order tracking:** Read the order data imported from `orders.csv` into SQLite, after verifying that the authenticated customer owns the order.
5. **Ticket creation agent:** On escalation, collect the customer ID, authorized order details, complete relevant conversation history, issue category, and attempted tools. Produce a short structured summary, create a ticket, and enqueue it for review. Return a ticket ID to the chatbot immediately.
6. **Human review:** A reviewer opens the queue, inspects the full case, selects an outcome (refund, return, replacement, or out of policy), sets status, and writes a customer-facing reply. Any actual refund/return/replacement must be authorized and executed through a separately validated business workflow; a reviewer decision alone does not move money or stock.
7. **Tracking:** The customer and admin view ticket status and the published reviewer reply on the Track Ticket page. Internal notes remain admin-only.

### Logical flow

```text
Login
  |-- Customer Page --> Chatbot --> FAQ Retrieval --> Keyword Fallback --> Alternate FAQ Source
  |                            |-- Order Lookup (orders.csv imported to SQLite)
  |                            |-- Answer in Chat
  |                            `-- Escalate --> Ticket Creation Agent
  |                                               |-- Customer details
  |                                               |-- Order details
  |                                               `-- Conversation history
  |                                               --> Summary + Ticket + Review Queue
  |                                               --> Chatbot confirms Ticket ID
  |-- Admin Page --> Review Queue --> Inspect Case --> Decide Outcome --> Set Status + Reply
  `-- Customer/Admin --> Track Ticket Page <-- Published Status + Reply
```

## 3. Recommended FastAPI routes

### Authentication and account

| Method | Route | Purpose | Access |
|---|---|---|---|
| `POST` | `/auth/login` | Authenticate and establish session/token | Public |
| `POST` | `/auth/logout` | End current session | Signed-in |
| `GET` | `/auth/me` | Get current user ID and role for UI redirect | Signed-in |

**Note:** Use password hashing and secure sessions/tokens. Never accept a client-supplied role as proof of authorization.

### Customer chatbot and orders

| Method | Route | Purpose | Access |
|---|---|---|---|
| `GET` | `/health` | Backend health check | Public or internal |
| `POST` | `/chat` | Route message to chatbot and selected tools; save conversation | Customer |
| `GET` | `/conversations` | List own conversations | Customer |
| `GET` | `/conversations/{conversation_id}/messages` | Read own conversation history | Customer |
| `GET` | `/orders/{order_id}` | Retrieve owned order status/details | Customer |

**Example `POST /chat` request:**

```json
{
  "conversation_id": "conv_001",
  "message": "Where is my order ORD-1001?"
}
```

**Example response:**

```json
{
  "conversation_id": "conv_001",
  "intent": "order_tracking",
  "reply": "Your order is being processed.",
  "source": "order_lookup",
  "ticket_id": null
}
```

For a successful escalation, return a customer-facing message such as `Ticket TKT-1001 has been created for human review`, along with `ticket_id`. Do not include the eventual reviewer reply in chat messages.

### Customer ticket creation and tracking

| Method | Route | Purpose | Access |
|---|---|---|---|
| `POST` | `/tickets` | Create an escalation ticket through the ticket agent | Customer |
| `GET` | `/tickets` | List tickets belonging to current customer | Customer |
| `GET` | `/tickets/{ticket_id}` | Show ticket status, decision, and **published** reviewer reply | Ticket owner |

**Example `POST /tickets`:**

```json
{
  "conversation_id": "conv_001",
  "order_id": "ORD-1001",
  "reason": "Package not received"
}
```

The backend obtains customer identity from authentication, validates ownership of the conversation/order, retrieves history, and generates the summary. Do **not** trust customer details, full conversation history, or the reviewer role if submitted by the browser.

**Example ticket creation response:**

```json
{
  "ticket_id": "TKT-1001",
  "status": "queued",
  "message": "Ticket created and escalated for human review."
}
```

### Admin / human reviewer

| Method | Route | Purpose | Access |
|---|---|---|---|
| `GET` | `/admin/tickets` | List/filter review queue by status, date, or assignment | Reviewer/admin |
| `GET` | `/admin/tickets/{ticket_id}` | Open full ticket, summary, customer and authorized order details | Reviewer/admin |
| `GET` | `/admin/conversations/{conversation_id}/messages` | Inspect case conversation history | Reviewer/admin |
| `PATCH` | `/admin/tickets/{ticket_id}/assign` | Assign ticket to reviewer | Reviewer/admin |
| `PATCH` | `/admin/tickets/{ticket_id}` | Update status, decision, public reply, and optional internal note | Assigned reviewer/admin |
| `GET` | `/admin/tickets/{ticket_id}/audit` | See ticket changes and reviewer actions | Admin/authorized reviewer |

**Example review update:**

```json
{
  "status": "resolved",
  "decision": "replacement",
  "public_reply": "We have approved a replacement. Please check this ticket for updates.",
  "internal_note": "Verified order details and replacement eligibility."
}
```

A decision of `refund`, `return`, or `replacement` is an **approval or case outcome**, not proof that the corresponding fulfillment action has completed. Track operational execution separately if implemented.

### UI pages (Streamlit, not FastAPI routes)

- **Login page:** authenticate and redirect by role.
- **Customer page:** chatbot, own orders, ticket creation, and **Track Ticket**.
- **Admin page:** ticket queue, assigned cases, full review, outcome/status/reply, and ticket tracking.

## 4. Ticket state and decisions

Suggested statuses:

- `queued`: ticket created and waiting for reviewer.
- `in_review`: reviewer is investigating.
- `pending_customer`: additional customer information needed.
- `pending_action`: approved outcome awaiting execution (optional).
- `resolved`: review and any required action completed.
- `rejected`: request denied, for example out of policy.

Suggested decisions: `refund`, `return`, `replacement`, `out_of_policy`, `more_information_needed`.

Keep **status** and **decision** as separate fields. A refund can be approved while its status remains `pending_action`.

## 5. FAQ fallback behavior

1. Search approved FAQ knowledge using semantic/BM25 retrieval (planned advanced component).
2. If no sufficiently relevant answer or retrieval errors, use basic keyword search over approved `faq.csv` content.
3. If still unresolved, optionally call the alternate FAQ source configured in `.env`, with a timeout and safe error handling.
4. If no trusted answer is found, ask whether the customer wants human escalation.
5. On acceptance, create a ticket and return the ticket ID.

Use an answer confidence/relevance threshold tuned on synthetic test messages rather than a hard-coded universal value. Log which retrieval source produced each answer. Never disclose API keys to Streamlit clients.

Example `.env` names (no real secrets in Git):

```dotenv
DATABASE_URL=sqlite:///./data/support.db
ALT_FAQ_API_URL=
ALT_FAQ_API_KEY=
ALT_FAQ_TIMEOUT_SECONDS=5
```

## 6. Data model

Suggested SQLite tables:

| Table | Core fields |
|---|---|
| `users` | `id`, `name`, `email`, `password_hash`, `role` |
| `faqs` | `id`, `question`, `answer`, `category`, `active` |
| `orders` | `order_id`, `customer_id`, `status`, `item`, `created_at` |
| `conversations` | `id`, `customer_id`, `created_at` |
| `messages` | `id`, `conversation_id`, `sender`, `content`, `created_at` |
| `tickets` | `id`, `customer_id`, `order_id`, `conversation_id`, `summary`, `status`, `decision`, `assignee_id`, `public_reply`, `internal_note`, `created_at`, `updated_at` |
| `ticket_audit` | `id`, `ticket_id`, `actor_id`, `action`, `created_at` |

Use synthetic `faq.csv` (30–50 records), `orders.csv` (100–300 fictional orders), and `conversations.csv` for Day 1. Validate column names, unique IDs, missing values, date formats, and order-to-customer references before importing to SQLite.

## 7. Suggested project structure

```text
Shero-Support-Bot/
├── ui/
│   ├── login.py
│   ├── customer.py
│   ├── admin.py
│   └── track_ticket.py
├── api/
│   ├── main.py
│   └── routes/
│       ├── auth.py
│       ├── chat.py
│       ├── orders.py
│       ├── tickets.py
│       └── admin.py
├── services/
│   ├── intent_router.py
│   ├── faq_retrieval.py
│   ├── keyword_fallback.py
│   ├── alternate_faq.py
│   ├── order_lookup.py
│   ├── ticket_agent.py
│   └── data_loader.py
├── data/
│   ├── faq.csv
│   ├── orders.csv
│   └── conversations.csv
├── tests/
├── reports/
├── .env.example
├── .gitignore
├── requirements.txt
└── documentation.md
```

## 8. Security and review safeguards

- Authenticate users and enforce role-based access on **every** protected backend route.
- Restrict customer orders, conversations, and tickets to their owner; prevent insecure direct object references.
- Show only `public_reply` on Track Ticket; never expose `internal_note` to customers.
- Validate ticket state transitions, reviewer assignment, and any refund/return/replacement authorization.
- Keep provider credentials in server-side environment variables; commit `.env.example`, not `.env`.
- Record reviewer changes in an audit log and avoid exposing unnecessary customer information.
- Use fictional data during development and testing.

## 9. Day 1 versus later work

**Day 1 baseline:** project folders, Git, Python/FastAPI/Streamlit/SQLite setup, synthetic CSV preparation, validation, Streamlit chatbot shell, `GET /health`, basic `POST /chat`, and frontend-backend communication.

**Later phases:** robust authentication, intent classification, semantic FAQ retrieval, fallback chain, order ownership checks, ticket creation agent, reviewer queue, decisions, ticket tracking, audit logging, and business action execution.

## 10. Suggested test cases

1. Valid login routes customer and reviewer to the correct page.
2. Unauthorized customer cannot open another customer's order or ticket.
3. FAQ match returns approved answer and source.
4. Primary retrieval error triggers keyword fallback, then optional alternate source.
5. All FAQ sources fail: chatbot offers escalation instead of inventing an answer.
6. Escalation creates a queued ticket with summary, authorized order details, and conversation history.
7. Chat displays the ticket ID, not the reviewer's eventual reply.
8. Reviewer sees assigned queue, updates decision/status/public reply, and audit event is recorded.
9. Customer Track Ticket displays only their own published status/reply; admin sees authorized cases.
10. Refund/return/replacement approval does not falsely mark the business action completed.

---

**GitHub alignment note:** Keep the repository name `Shero-Support-Bot`. Do not overwrite existing files without comparing their content. The companion ZIP is an additive proposed scaffold, not an export of the GitHub repository.

**Architecture artifact:** `AI_Customer_Support_Full_Connected_Flow.excalidraw` (editable diagram created in the preceding step).
