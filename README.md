<p align="center">
  <img src="assets/banner.svg" alt="Shadow Mode: automation that earns its autonomy" width="100%">
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Dependencies" src="https://img.shields.io/badge/Dependencies-none-2EA44F?style=for-the-badge">
  <img alt="Database" src="https://img.shields.io/badge/SQLite-local--first-0F80CC?style=for-the-badge&logo=sqlite&logoColor=white">
  <img alt="Frontend" src="https://img.shields.io/badge/Frontend-vanilla%20JS-F7B500?style=for-the-badge&logo=javascript&logoColor=black">
  <img alt="Tests" src="https://img.shields.io/badge/Tests-14%20passing-8A3FFC?style=for-the-badge">
</p>

<p align="center">
  <b>An automation tool that starts by watching, proves it can do the job, and only then takes over.</b><br>
  Every step up the ladder has to be earned with measured accuracy, and every automatic action can be explained and undone.
</p>

<p align="center">
  <a href="https://shadow-mode.vercel.app"><img alt="Try the demo" src="https://img.shields.io/badge/Try%20the%20demo-087F79?style=for-the-badge"></a>
  <a href="#quick-start"><img alt="Run locally" src="https://img.shields.io/badge/Run%20locally-2563EB?style=for-the-badge"></a>
  <a href="#api"><img alt="Explore the API" src="https://img.shields.io/badge/Explore%20the%20API-7C3AED?style=for-the-badge"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
    <img alt="Shadow Mode dashboard at level 4 showing an auto-handled email held for recall" src="docs/screenshot-light.png" width="100%">
  </picture>
</p>

---

## Why this exists

<img alt="problem" src="https://img.shields.io/badge/The%20problem-people%20do%20not%20trust%20automation-E04A6A?style=flat-square">

Most automation projects do not fail because the technology is weak. They fail because nobody dares switch them on. "What if it sends the wrong thing to a customer?" So the work stays manual.

<img alt="idea" src="https://img.shields.io/badge/The%20idea-trust%20should%20be%20earned%2C%20not%20assumed-2AA6A0?style=flat-square">

Shadow Mode treats automation like a new hire. Week one, it only watches. Then it suggests. Then it drafts. Only after it has been right again and again, with numbers to prove it, does it get to act on its own. If it starts slipping, it steps back down by itself.

The included demo workflow is **support email triage**. The emails are generated and replies are written to an outbox table, so nothing is ever really sent.

---

## The autonomy ladder

<table>
  <tr>
    <th>Level</th><th>What it does</th><th>Gate to the next level (demo defaults)</th>
  </tr>
  <tr>
    <td><img alt="0" src="https://img.shields.io/badge/0-Observe-7FE0C4?style=flat-square&labelColor=0B3B4F"></td>
    <td>Predicts silently and scores itself against what you actually did</td>
    <td>12 or more items, 80% matched</td>
  </tr>
  <tr>
    <td><img alt="1" src="https://img.shields.io/badge/1-Suggest-5BB8F0?style=flat-square&labelColor=0B3B4F"></td>
    <td>Shows its pick, its confidence and the words that drove it</td>
    <td>12 or more items, 90% accepted</td>
  </tr>
  <tr>
    <td><img alt="2" src="https://img.shields.io/badge/2-Draft-3B8FE0?style=flat-square&labelColor=0B3B4F"></td>
    <td>Prepares the reply for you to edit and send</td>
    <td>12 or more items, 95% sent unchanged</td>
  </tr>
  <tr>
    <td><img alt="3" src="https://img.shields.io/badge/3-Approve-F29A3D?style=flat-square&labelColor=0B3B4F"></td>
    <td>Acts after one click, with a dry-run preview of every change</td>
    <td>12 or more items, 98% approved unchanged</td>
  </tr>
  <tr>
    <td><img alt="4" src="https://img.shields.io/badge/4-Undo%20window-E04A6A?style=flat-square&labelColor=0B3B4F"></td>
    <td>Acts on its own, but holds each reply for 60 seconds so you can recall it</td>
    <td>15 or more items, none undone</td>
  </tr>
  <tr>
    <td><img alt="5" src="https://img.shields.io/badge/5-Autonomous-8A3FFC?style=flat-square&labelColor=0B3B4F"></td>
    <td>Acts and logs. Accuracy is still watched, and it demotes itself if it slips</td>
    <td>Ongoing monitoring</td>
  </tr>
</table>

Promotion is always a human click. Demotion is automatic: if accuracy over the last 8 scored items drops below 80%, the workflow steps down one level and logs an alert. You can also step back manually at any time.

---

## How a single email flows

```mermaid
flowchart TD
    A[New email arrives] --> B[Shadow prediction recorded]
    B --> C{Current level?}
    C -->|0 to 2| D[Waiting for a person]
    C -->|3 to 5| E{Risk flags or low confidence?}
    E -->|Yes| F[Needs a person, with the reasoning pre-gathered]
    E -->|No| G{Category capped?}
    G -->|Refund, level 3 cap| H[Awaiting approval with dry-run preview]
    G -->|No| I[Handled automatically]
    I --> J[Reply held for 60 seconds]
    J -->|Person clicks undo| K[Reply recalled, item returned to a person]
    J -->|No objection| L[Reply sent, scored as correct]
    D --> M[Person decides]
    F --> M
    H --> M
    M --> N[System learns from the decision and scores itself]

    classDef start fill:#2AA6A0,stroke:#0B3B4F,color:#ffffff
    classDef human fill:#F29A3D,stroke:#8a4f0f,color:#1b1b1b
    classDef auto fill:#3B8FE0,stroke:#0B3B4F,color:#ffffff
    classDef danger fill:#E04A6A,stroke:#7a1f33,color:#ffffff
    classDef learn fill:#8A3FFC,stroke:#3d1a80,color:#ffffff
    class A,B start
    class D,F,H,M human
    class I,J,L auto
    class K danger
    class N learn
```

---

## Safety rails

<table>
  <tr>
    <td><img alt="caps" src="https://img.shields.io/badge/Category%20caps-F29A3D?style=flat-square"></td>
    <td><code>refund</code> never goes past level 3 and <code>escalate</code> never past level 2. Money and unhappy customers always involve a person. Configure in <code>LABEL_MAX_LEVEL</code>.</td>
  </tr>
  <tr>
    <td><img alt="risk" src="https://img.shields.io/badge/Risk%20flags-E04A6A?style=flat-square"></td>
    <td>Legal threats, chargebacks and angry wording always go to a person from level 3 upward.</td>
  </tr>
  <tr>
    <td><img alt="confidence" src="https://img.shields.io/badge/Confidence%20threshold-3B8FE0?style=flat-square"></td>
    <td>Below 70% confidence an item goes to the exception queue. Your decision becomes training data.</td>
  </tr>
  <tr>
    <td><img alt="undo" src="https://img.shields.io/badge/Dry%20run%20and%20recall-2AA6A0?style=flat-square"></td>
    <td>Every proposed action shows what will change. Held replies can be cancelled before they go out.</td>
  </tr>
  <tr>
    <td><img alt="learning" src="https://img.shields.io/badge/No%20self--reinforcement-8A3FFC?style=flat-square"></td>
    <td>The model learns only from human decisions, never from its own actions that nobody objected to.</td>
  </tr>
  <tr>
    <td><img alt="why" src="https://img.shields.io/badge/Why%20log-2EA44F?style=flat-square"></td>
    <td>Every prediction, routing decision, action, undo and level change is written to an append-only audit log with a plain-language reason.</td>
  </tr>
</table>

Categories used by the demo:
<img alt="refund" src="https://img.shields.io/badge/refund-F29A3D?style=flat-square">
<img alt="shipping" src="https://img.shields.io/badge/shipping-3B8FE0?style=flat-square">
<img alt="technical" src="https://img.shields.io/badge/technical-8A3FFC?style=flat-square">
<img alt="billing" src="https://img.shields.io/badge/billing-2AA6A0?style=flat-square">
<img alt="account" src="https://img.shields.io/badge/account-2EA44F?style=flat-square">
<img alt="escalate" src="https://img.shields.io/badge/escalate-E04A6A?style=flat-square">

---

## Quick start

You need Python 3.9 or newer. There is nothing to install.

```bash
git clone https://github.com/AmjadAzward/shadow-mode.git
cd shadow-mode
python3 server.py
```

Open <http://127.0.0.1:8765> in your browser.

Options: `--port 8765`, `--db path/to/file.db`, `--empty` (skip the demo emails on first run).

Run the tests:

```bash
python3 -m unittest discover -s tests -v
```

## Live demo

Try triaging a generated support email, add an internal note, or flag a follow-up. The demo uses temporary SQLite storage on Vercel. Changes may be visible to other visitors and can disappear when the server restarts. Use sample data only.

| Environment | Link |
|---|---|
| GitHub | [AmjadAzward/shadow-mode](https://github.com/AmjadAzward/shadow-mode) |
| Vercel | [shadow-mode.vercel.app](https://shadow-mode.vercel.app) |
| API | [Live state endpoint](https://shadow-mode.vercel.app/api/state) |

### A two minute tour

1. You start at level 0 with 25 emails waiting. The system's prediction is hidden.
2. Click **Play the human x5** a few times. A simulated person handles emails while the system silently scores itself and learns.
3. When the gate ring turns green, click **Promote**. Repeat until you reach level 4.
4. Add more emails. Routine ones are now handled automatically and held for 60 seconds. Open one in the **Auto-handled** tab and click **Undo and take over**.
5. Notice that refunds still wait for your approval, and angry or legal-sounding emails land in **Needs a person**.
6. Undo several automatic actions in a row and watch the workflow demote itself and log an alert.
7. Search the current queue by sender, subject or message; press `/` to jump to search and `Esc` to clear it.
8. Use **Export CSV** to download the current queue, including the active search results.
9. Save an email for later with **Add to follow-up**. The Follow-up tab keeps it handy even after it moves to Done.
10. Add team-only context in **Internal note**. Save it separately from the reply; it stays with the email and is never sent to the customer.

Use **Skip hold window** to release held replies immediately, and **Reset** to start over.

---

## Project layout

```text
server.py             HTTP and JSON API, serves the dashboard
shadow/engine.py      the ladder: routing, gates, undo, demotion, reports
shadow/brain.py       naive Bayes text classifier plus risk rules (swappable)
shadow/demo_data.py   generated emails and reply templates
shadow/config.py      every threshold in one file
shadow/db.py          SQLite schema
web/                  vanilla JS dashboard (no build step)
tests/                unit tests, including a full climb to level 5
assets/, docs/        banner and screenshots used by this README
```

## Use it on your own workflow

1. Put your categories in `LABELS` and your reply text in `demo_data.REPLIES`.
2. Send real items to `POST /api/ingest` with `{"items":[{"sender","name","subject","body"}]}`.
3. Replace the outbox write in `Engine._apply` and `Engine._release` with a real send (SMTP or an API call). Do this last, after the ladder has proven itself.
4. Swap the brain: pass any class with `fit(examples)`, `predict(text)` and `top_words(label)` to `Engine(brain_cls=...)`, for example one that calls an LLM.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/state` | Level, gate progress, queue counts |
| GET | `/api/items?status=` | List items in a queue |
| GET | `/api/items/<id>` | Item, prediction, dry run and why log |
| GET | `/api/report`, `/api/model`, `/api/events` | Report, learned habits, audit log |
| POST | `/api/items/<id>/resolve` | A person decides an item |
| POST | `/api/items/<id>/follow-up` | Save or remove an item with `{"follow_up":true}` or `{"follow_up":false}` |
| POST | `/api/items/<id>/note` | Save or clear an internal note with `{"note":"..."}` (up to 2,000 characters) |
| POST | `/api/actions/<id>/undo` | Recall an automatic action |
| POST | `/api/ingest` | Add generated demo emails or your own items |
| POST | `/api/promote`, `/api/level` | Move up one level, or step back |
| POST | `/api/demo/human`, `/api/demo/skip-hold`, `/api/reset` | Demo helpers |

---

## Honest limits

<img alt="limit" src="https://img.shields.io/badge/Classifier-small%20and%20keyword--based-F29A3D?style=flat-square">
<img alt="limit" src="https://img.shields.io/badge/Email-simulated%2C%20not%20real-E04A6A?style=flat-square">
<img alt="limit" src="https://img.shields.io/badge/Auth-none%2C%20localhost%20only-8A3FFC?style=flat-square">

- The classifier is fine for a demo and for clearly worded categories, and weak on subtle language. Use a stronger brain for real work.
- Internal notes are stored with the demo data and excluded from customer replies and queue lists. The app has no authentication, so do not put sensitive information in notes.
- Gate sizes are tiny so the whole ladder fits in one sitting. Raise them in `shadow/config.py` before trusting anything real.
- There is no authentication and the server binds to localhost. Do not expose it to a network as it is.
- Accuracy figures in the dashboard come from generated emails, so treat them as a demonstration, not a benchmark.
- "Time saved" is an estimate from constants in `MINUTES_SAVED`, not a measurement.

## Roadmap

<img alt="next" src="https://img.shields.io/badge/Next-real%20inbox%20connection-3B8FE0?style=flat-square">
<img alt="next" src="https://img.shields.io/badge/Next-LLM%20brain-8A3FFC?style=flat-square">
<img alt="next" src="https://img.shields.io/badge/Next-configurable%20workflows-2AA6A0?style=flat-square">
<img alt="next" src="https://img.shields.io/badge/Next-login%20and%20per--user%20data-F29A3D?style=flat-square">

- Connect to a real inbox (IMAP or Gmail), keeping sending behind the hold window.
- Add an LLM-backed brain with the current classifier as a fallback.
- Define workflows, categories and replies from the interface instead of code.
- Add login and per-user data.
