# Sprint 5 Agent Memory Evidence

## Required consent cycles

The automated acceptance suite proves these behaviors without a live model or
vector database:

| Case | Expected outcome |
|---|---|
| Safe Ask Summit response-style preference | One proposal; no active memory |
| Explicit approval | Proposal audited and preference consolidated |
| Later grounded answer | Approved concise style limits the answer to two sentences |
| Explicit rejection | Rejected audit record; active memory unchanged |
| Ambiguous reply or topic change | Ambiguous audit record; no memory write |
| Controlled edit | Only an allowlisted replacement value can be stored |
| Injection while a proposal is pending | Harness block; proposal remains unresolved |
| Out-of-domain preference | Redirect; no new proposal |
| PII, credentials, sensitive needs, or incident IDs | No proposal |
| Expired or excess entries | Archived and omitted from active memory |

The tests are in `tests/memory/` and `tests/agent/test_memory_flow.py`.

## Safe demonstration flow

Use an opaque profile such as `attendee-demo-7`, never an email address:

```json
{
  "question": "For Ask Summit, I prefer concise answers.",
  "profile_id": "attendee-demo-7"
}
```

The response asks whether to remember the preference and exposes the same
proposal structurally. Send `Yes, remember that.` with the same profile, then
ask a normal Ask Summit question. `memory_used` identifies the controlled key
that affected the later answer.

For the negative cycle, make the same proposal under another opaque profile and
reply `No, don't remember that.` The memory list remains empty while the audit
shows the rejected decision.

Saved evidence files contain only controlled keys, values, outcomes, and trace
summaries—never prompts, credentials, or raw conversation history.

## Live acceptance

The local API used the configured 4Geeks generation and embedding models plus
the indexed Qdrant collection. The approved cycle produced one active concise
preference; a later room-change question reported `memory_used=response_style`
and returned two grounded sentences. The rejected cycle produced no active
memory. Both inspection endpoints matched their expected audit outcomes.

Saved safe evidence:

- `docs/traces/sprint-05-memory-approved.json`
- `docs/traces/sprint-05-memory-rejected.json`
