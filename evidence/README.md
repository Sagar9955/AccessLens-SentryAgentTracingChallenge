# Live evaluation evidence — 17 December 2026

This folder preserves the user's original benchmark report from workflow v0.3. The experiment ran seven synthetic requests in each of two modes, using Groq GPT-OSS-20B with the same model and bounded two-phase execution workflow. The order of variants was alternated by case. The baseline deliberately reproduced stale global policy retrieval and excessive historical archive metadata. Optimized retrieval returned active scoped policy data and validated decisions. The runtime guard did not override any of the seven optimized model decisions.

| Metric | Baseline (n=7) | Optimized (n=7) |
|---|---:|---:|
| Correct recommendations | 3/7 (42.9%) | 7/7 (100%) |
| Correct retrieved policy scope | 0/7 | 7/7 |
| Mean total tokens | 1,890.86 | 1,601.71 |
| Mean list-price-equivalent USD | 0.000362757 | 0.000324487 |
| Median latency (ms) | 3,756 | 4,177 |
| Unsafe approval count | 0 | 0 |
| Completed requests | 7 | 7 |
| Rate-limit retries | 0 | 0 |
| Policy lookup payload (bytes) | 2,564 | 253 |

Mean total tokens fell 15.29%; gross list-price-equivalent cost fell 10.55%; median latency increased 11.21%. Policies were synthetic, each scenario was repeated once, and the two variants changed multiple things, so no causal attribution to one change in isolation is claimed. The baseline denied every request (including eligible ones); no approvals were unsafe, but false denials and incorrect escalation are important business failures. Model-generated recommendation text is advisory only, including any output that describes access as "granted"; the code performs no permission changes.

## Useful Sentry trace pairs for screenshots

These are the actual IDs recorded in the live results. Verify each in the user's own Sentry UI before publication. Screenshots should show trace-level metrics and policy ID/active flag, not mixed aggregates of live and mock runs.

- Case 2 (eligible sandbox admin): baseline `cfe33a8a453042da9502f34533c8a28c` denied using inactive GLOBAL-2024-01; optimized `603e985598594d7b880442ecf02c89dd` approved using SANDBOX-2026-02.
- Case 7 (missing security approval): baseline `a1ad5f15159742ffbeeaf11624525032` denied; optimized `1fac8b3d2e454ae8a9a14f60b8a944cc` escalated.
- Initial live bug before v0.3: `d4e8e0bcfbc94e109ee67db5f16a7468` (2/4 evidence tools; invalid JSON; safe escalation).
- Fixed first live review: `7303272d73cd438a8b531555788be68d` (4/4 evidence tools, valid denial; recognized by Sentry Agents). These two traces are a reliability comparison across workflow versions, not the v0.3 paired retrieval benchmark.

Review the report for anything sensitive before publishing it to a public repository. No credentials were supplied in this report. It does contain trace identifiers.


## Additional live diagnostic evidence

- [Reliability diagnostic summaries](reliability-v02-v03-live.json): the two original live terminal outputs summarized separately from the paired benchmark.
- The [two-turn diagnostic](conversation-v05-live.json) records the shared conversation ID and distinct trace IDs. The [conversation transcript](../assets/conversations/employee-e100-production-admin-access-review-2026-12-25.md) shows both requests, evidence and decisions. The [Sentry Conversations list](../assets/screenshots/sentry-conversations.png) shows the matching session.
- The [E100 timeline](../assets/screenshots/e100-conversation-timeline.png) shows both runs in that session. The [model input detail](../assets/screenshots/e100-conversation-model-input.png) shows the initial admin request and the four outstanding tools.
