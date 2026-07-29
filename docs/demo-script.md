# Ask Summit RAG — Cursor Live-Build Guide

This is an instructor-led 90–120 minute build. Students observe Cursor implement
the project from the `starter` tag while the instructor explains each
responsibility and verification result.

Before starting:

1. Check out the `starter` tag or begin from its commit.
2. Ask Cursor to read `AGENTS.md`, `context.md`, `specs.md`, and `plan.md`.
3. Have Cursor restate the phase plan without coding.
4. Proceed one phase at a time and commit only after verification.

## 1. Establish the problem

Ask a model with no conference context:

> Where is the Evaluating RAG Systems session?

Explain that Ask Summit is fictional, so a confident answer would be fabricated.

## 2. Show the contract and corpus

Open `AGENTS.md`, `context.md`, and `specs.md` to demonstrate how a coding agent
receives durable constraints before implementation.

Briefly open:

- `01-schedule.md`
- `04-tickets-and-refunds.md`
- `11-day-of-updates.md`

Point out document metadata, semantic headings, a policy exception, and the deliberate schedule conflict.

## 3. Build through the checkpoints

Follow `plan.md` through preflight, chunking, the explicit 4Geeks client,
indexing, retrieval, and generation. At each boundary, show:

- Which file owns the responsibility
- The data entering and leaving the function
- The test or observation that proves the phase works
- The Git checkpoint created after success

During indexing, emphasize that every vector is prepared before Qdrant is
replaced. This keeps an embedding failure from destroying the previous usable
collection.

## 4. Demonstrate retrieval and generation

Ask:

> Where is the Evaluating RAG Systems session now?

In the debug drawer, show that both the original schedule and update may be retrieved, but the update has higher priority and a newer effective date.

Expected answer: Auditorium B on Saturday at 2:00 PM.

## 5. Demonstrate cross-document retrieval

Ask:

> I have a Standard ticket. What do I need to attend the Vector Databases in Practice workshop?

Expected result:

- A separate workshop add-on is required.
- Bring a laptop with Python 3.12+, Git, and Docker Desktop or an equivalent container runtime.
- Complete the environment check before Friday at noon.

## 6. Demonstrate policy reasoning

Ask:

> Can I transfer my student ticket to a coworker on October 13?

Expected result:

- No. Transfers close October 12 at noon Eastern.
- A student-ticket recipient would also have to verify student eligibility.

## 7. Demonstrate abstention

Ask:

> Does the conference provide childcare?

Expected result: the knowledge base does not specify childcare; contact the event team.

## 8. Demonstrate threshold behavior

Temporarily lower the minimum score and show irrelevant retrieval.
Restore the tuned threshold and show cleaner evidence or abstention.

## 9. Close with the engineering lesson

Emphasize:

- The model generates the final prose.
- The knowledge base supplies the facts.
- Metadata resolves freshness conflicts.
- Evaluation determines whether the system is dependable.
