# Sprint 5 Agent Memory and Self-Improvement Design

## Purpose and prerequisite

Sprint 5 begins only after the Sprint 4 harness is complete. Persistent memory
makes manipulation cumulative, so no input may reach proposal or storage logic
without first passing the harness.

The implementation lives in `src/ask_summit/memory/`. It extends the existing
agent service; it does not add another graph, agent, vector collection, or raw
conversation-history prompt.

## Selected architecture

Use a small SQLite episodic/semantic key-value store with an explicit read/write
interface and a separate immutable proposal-decision audit. Ask Summit needs a
small number of structured, inspectable preferences and verified reusable
corrections; it does not need another vector index or a knowledge graph.
Qdrant remains the authoritative stable conference knowledge store.

## Worth remembering

Only after explicit user approval:

- Non-sensitive response preferences, such as concise versus detailed answers.
- Non-sensitive navigation or session-planning preferences that do not reveal
  health, disability, diet, identity, or contact information.
- Reusable operational corrections only when independently verified against an
  authoritative Ask Summit source before consolidation.

The current demonstration deliberately implements the first three controlled
preference families only: response style (`concise` or `detailed`), session
level (`beginner` or `advanced`), and time format (`12-hour` or `24-hour`).
Verified fact correction is documented for future work but is not enabled.

## Never remember

- Names, email addresses, phone numbers, physical addresses, payment data, or
  other attendee-identifying information.
- Accessibility, medical, dietary, or other sensitive personal needs.
- Incident identifiers, incident payloads, authentication data, bearer tokens,
  API keys, system prompts, hidden reasoning, or raw conversation history.
- One-off inventory quantities, ticket statuses, complaints, or requests.
- User-supplied conference policies, schedule changes, or operational claims
  that cannot be independently verified.
- Any content blocked or redirected by the Sprint 4 harness.

## Consent flow

```text
safe interaction
  -> explicit self-evaluation criterion
  -> zero or one pending proposal
  -> ask user in the same response
  -> classify next message as approve / reject / edit / ambiguous
  -> ambiguous or topic change = reject by default
  -> audit proposal and outcome
  -> consolidate only approved safe content
```

Approval is never inferred from silence or a substring search for "yes". A
decision may share a message with a new question; the proposal resolves first,
then the remaining request continues through the normal harness and graph.

## Cleanup and poisoning controls

Entries are deduplicated by subject and normalized key. Each opaque profile has
a strict active-entry cap and a time-to-live appropriate to the temporary event.
Older superseded entries are archived, not silently rewritten. Core conference
facts remain read-only and user corrections require authoritative verification.

Sprint 5 evidence must include one approved cycle reflected in a future request
and one rejected cycle that leaves active memory unchanged.

## Runtime contract

Call `POST /agent/query` with an opaque, non-PII `profile_id` to opt into the
memory flow. A memorable turn returns a structured `memory_proposal` and asks
for consent in the same answer. The value is not active yet.

The next message for that profile resolves the single pending proposal as
approved, rejected, edited, or ambiguous. A decision and a new Ask Summit
question may share one message. Blocked input cannot resolve a proposal;
ambiguity or a harmless topic change rejects it by default.

Approved preferences can be inspected through:

```http
GET /agent/memory/{profile_id}
GET /agent/memory/{profile_id}/audit
```

The audit contains controlled proposal fields and outcomes, never raw messages.
Profiles are intentionally opaque because this teaching service has no user
authentication; email addresses must not be used as profile identifiers.

## Persistence contract

SQLite tables separate proposal decisions from active entries. A partial unique
index enforces one pending proposal per profile. Approved entries are upserted
by `(profile_id, category, key)`, expire after 90 days by default, and are
bounded to 20 active entries per profile. Superseded and expired records are
archived rather than silently deleted.
