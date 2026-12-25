# AccessLens AI

**Evidence-backed access reviews with observable agent execution.**

AccessLens is a synthetic enterprise access-review agent built for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02). It recommends **approve**, **deny**, or **escalate** based on employee role, resource sensitivity, permission duration, active policy and approvals. It never grants access or modifies entitlements.

The project tests how an agent can make business-incorrect decisions even when its tools execute successfully, and uses Sentry traces to identify and correct failures.

## Results: controlled retrieval benchmark

Measured December 17, 2026, on seven labeled synthetic scenarios, one run per scenario and mode. Both variants used GPT-OSS-20B on Groq and the same v0.3 tool-calling workflow.

| Metric | Baseline | Optimized |
|---|---:|---:|
| Correct recommendations | 3/7 (42.9%) | 7/7 (100%) |
| Correct policy scope | 0/7 | 7/7 |
| Mean total tokens | 1,890.86 | 1,601.71 |
| Mean list-price-equivalent | $0.00036276 | $0.00032449 |
| Median latency | 3.756 s | 4.177 s |
| Policy response payload | 2,564 B | 253 B |
| Unsafe approvals | 0 | 0 |

The optimized variant reduced mean token usage by **15.29%** and estimated gross inference cost by **10.55%**. Median latency increased by **11.21%**. Baseline intentionally reproduces stale global policy retrieval and excess archive context; it is a controlled faulty variant, not an incident from a real organization. With one repetition per case, these are observations, not population-level guarantees. List-price-equivalent estimates are not actual free-tier charges.

See [original live benchmark data](evidence/benchmark-v03-live.json) and [methodology and trace references](evidence/README.md).

## Architecture

```mermaid
flowchart TD
    UI[React review dashboard] --> API[FastAPI]
    API --> AG[Bounded tool-calling orchestrator]
    AG --> GROQ[Groq GPT-OSS-20B]
    AG --> EMP[Employee]
    AG --> RES[Resource]
    AG --> POL[Policy]
    AG --> APR[Approvals]
    AG --> VALIDATE[Policy guard / advisory result]
    VALIDATE --> UI
    AG -. agent, model, tool spans .-> SENTRY[Sentry Agent Tracing]
```

### Two-phase workflow

1. The model selects from remaining mandatory tools using required tool calling. The harness validates tool names and arguments and bounds the loop.
2. A separate model call receives all four evidence records and returns a schema-constrained JSON decision.
3. The optimized guard validates policy scope, role, permission duration and approvals. Missing, conflicting or invalid evidence is escalated; no real access changes occur.

Sentry receives nested `gen_ai.invoke_agent`, `gen_ai.chat` and `gen_ai.execute_tool` spans, token usage, model and tool duration, retrieval payload size, policy metadata and validation outcomes. Related independent reviews can also share a conversation ID.

## Screenshots

The two traces below follow the same production admin request for E100. Before the workflow fix, the agent checked the employee and resource, skipped policy and approvals, and escalated. After the fix, it collected all four records and correctly recommended denial. The [live diagnostic](evidence/reliability-v02-v03-live.json) records both decisions and their full trace IDs.

**Before the fix** · Trace `d4e8e0bc` shows three model calls and two tool executions in 2.96 seconds.

![Expanded Sentry trace for the incomplete production admin review](assets/screenshots/Screenshot%202026-12-24%20191414.png)

**After the fix** · Trace `7303272d` completed in 4.12 seconds, including the policy and approval checks.

![Expanded Sentry trace for the corrected production admin review](assets/screenshots/Screenshot%202026-12-24%20191450.png)

<details>
<summary>Agents overview, Trace Explorer and diagnostic screenshots</summary>

The corrected review's row in the Agents overview shows five model calls and four tool calls. The aggregate charts also include earlier offline test traffic.

![Sentry Agents overview with the corrected AccessLens trace](assets/screenshots/sentry-agents-overview.webp)

![Sentry Trace Explorer for the AccessLens project](assets/screenshots/sentry-trace-explorer.webp)

![Span samples for the project on December 17](assets/screenshots/Screenshot%202026-12-24%20184049.png)

![Span samples filtered to the incomplete review's trace ID](assets/screenshots/Screenshot%202026-12-24%20190022.png)

![Trace Explorer chart showing the matching spans for the incomplete review](assets/screenshots/Screenshot%202026-12-24%20190614.png)

![AccessLens diagnostic for the early review that collected two evidence records](assets/screenshots/01-before-tool-completeness-diagnostic.png)

![AccessLens diagnostic for the corrected review that collected all four evidence records](assets/screenshots/02-after-tool-completeness-diagnostic.png)

</details>

## Run locally

Requirements: Python 3.10+ and a free Groq API key for live requests. A Sentry project DSN is needed to send live traces. The application binds to localhost by default. Node.js is needed only to rebuild the UI.

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` with your own values:

```dotenv
GROQ_API_KEY=your_groq_key
SENTRY_DSN=your_sentry_dsn
```

Keep the other defaults in `.env.example`. The configuration defaults to the Groq-hosted open-weight GPT-OSS-20B model and enables synthetic-content tracing for the built-in data. Do not use real employee data or expose API keys.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe doctor.py --trace
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env before making live calls
.venv/bin/python -m pytest -q
.venv/bin/python doctor.py --trace
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open [http://localhost:8000](http://localhost:8000). API documentation is available at `/docs`.

### Judge testing — no credentials required for offline evidence

- Run the offline tests (no live model calls or Sentry uploads).
- Start FastAPI without configuring credentials and open **Benchmarks → Import benchmark JSON**.
- Select `evidence/benchmark-v03-live.json` to inspect the recorded measurements and 14 individual runs.
- To execute live reviews and receive fresh traces, configure your own free-plan Groq key and Sentry DSN. The dashboard needs no login. Never publish shared API credentials.

## Try the demo

In **Access review**, select **Sandbox admin request** and run the baseline and optimized separately. The baseline uses the inactive global policy; the optimized variant retrieves the scoped sandbox policy. The historically measured baseline denied and the optimized variant approved. Compare actual results and copy the trace IDs.

For the Conversations demonstration, keep a session open:
- E100, production, admin, 30 days: expected **deny**.
- E100, production, read, 30 days: expected **approve**.

The [live diagnostic](evidence/conversation-v05-live.json) records two distinct traces under conversation ID `8c5be610c46c47dc9785a99989b9170c`. Each review retrieved fresh evidence. In the screenshot below, the second row, **Employee E100 Production Admin Access Review**, matches that ID. Sentry lists 10 messages, zero errors and a 1.12-minute timespan. The diagnostic contains the individual decisions and trace IDs.

![Sentry Conversations list with the E100 production access review in the second row](assets/screenshots/sentry-conversations.png)

The two conversation transcripts show how policy evidence shaped the recommendations:

- [E100 revises the request from admin to read-only](assets/conversations/employee-e100-production-admin-access-review-2026-12-25.md). Under `PROD-2026-04`, AccessLens denied the analyst's admin request. It checked all four evidence sources again and approved 30 days of read access with manager approval.

  ![E100 conversation timeline showing two AccessLens runs lasting 4.19 and 4.32 seconds](assets/screenshots/e100-conversation-timeline.png)

  Sentry groups both traces under the same conversation ID and reports 10 model calls and zero errors. The detail view below shows the first call starting with an empty evidence list and all four tools still required.

  ![Selected model call showing E100’s production admin request and the four remaining tools](assets/screenshots/e100-conversation-model-input.png)

- [The same admin request is reviewed under two policies](assets/conversations/employee-admin-permission-request-2026-12-25.md). Both reviews returned **deny**. The first cited the analyst's role under the active production policy. The second cited an inactive global policy. Comparing only the final decisions would hide the retrieval error.

```bash
python doctor.py --conversation
```

The CLI waits 60 seconds between the reviews. Check Sentry **Explore → Agents → Conversations** for the ID. The v0.5 code sets `gen_ai.conversation.id` on each AI span; the SDK remains pinned to 2.61.0, and offline tests verify actual SDK serialization and session isolation.

## Reproduce the benchmark

```bash
python benchmark.py --case 1 --out results-case1.json
python benchmark.py --repeats 1 --out results-all.json
```

The full benchmark performs 14 real agent reviews with a default 60-second pause between runs, roughly 14 minutes total. Check Groq quotas before executing. This command does not automatically enable paid billing; verify account settings independently.

## Frontend development (optional)

```bash
cd frontend
npm ci
npm run build
```

Prebuilt assets are included in `static/`, so Python alone suffices to start the delivered app. To use Vite's development proxy, start FastAPI on port 8000 and run `npm run dev` from `frontend/`.

## Project structure

```text
agent.py       # LLM tool selection, evidence validation, Sentry instrumentation
provider.py    # Groq/OpenAI-compatible HTTP client and bounded retries
policy.py      # Synthetic records, tools, explicit policy guard
main.py        # FastAPI and static dashboard
doctor.py      # Live connectivity and conversation checks
benchmark.py   # Paired evaluation against independent labels
frontend/      # React and Vite source
static/        # Prebuilt frontend
tests/         # Offline regression and SDK serialization tests
evidence/      # Original benchmark and methodology
assets/screenshots/ # Sentry captures and review diagnostics shown above
docs/          # Submission draft, demo plan and screenshot evidence
```

## Notes and credits

- Synthetic fixtures only; a local evaluation lab, not a production authorization service.
- The baseline and optimized variants differ in multiple linked ways; the aggregate improvement should not be assigned to a single change without ablation.
- This is an original challenge project built with AI-assisted development and live testing. References: [Sentry manual Agent Tracing](https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/), [Sentry conventions](https://getsentry.github.io/sentry-conventions/attributes/gen_ai/), [Groq tool calling](https://console.groq.com/docs/tool-use/local-tool-calling), [Groq structured outputs](https://console.groq.com/docs/structured-outputs).
