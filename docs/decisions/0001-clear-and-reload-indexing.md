# ADR 0001: Safe Clear-and-Reload Indexing

## Status

Accepted for the live demonstration.

## Context

The Ask Summit corpus is small, static, and fully controlled. The live build
must be repeatable: running `setup()` several times should never create
duplicates or leave unexplained stale chunks.

Incremental synchronization would require change detection, deletion tracking,
document version migrations, and more complex recovery behavior. Those are
valuable production concerns but distract from the RAG concepts being taught.

## Decision

`setup()` will rebuild the complete `ask-summit-2026` collection.

The rebuild uses a prepare-then-replace sequence:

```text
load documents
      ↓
create semantic chunks
      ↓
embed and validate every chunk in memory
      ↓
delete old collection
      ↓
create collection: size 1024, cosine distance
      ↓
upsert prepared points in batches
      ↓
verify stored count
```

The old collection is not deleted until document parsing, chunking, embedding,
and vector-dimension validation have all succeeded.

## Required Algorithm

1. Validate configuration and Qdrant connectivity.
2. Load all source documents.
3. Create all chunks and payloads.
4. Generate embeddings for every chunk.
5. Confirm every vector:
   - Is a nonempty numeric list.
   - Contains exactly 1024 values.
   - Contains no non-finite values.
6. Only after successful preparation:
   - Delete the existing collection if it exists.
   - Create a new collection using cosine distance.
7. Upsert in bounded batches.
8. Read the collection point count.
9. Fail if the stored count differs from the prepared count.
10. Log only counts, filenames, elapsed time, and safe identifiers.

## Point IDs

Clear-and-reload provides idempotency, so sequential integer point IDs are
acceptable for the demonstration. Each payload must still contain
`source_document`, `section`, and `chunk_index` so points remain traceable.

If stable IDs are desired later, use a deterministic UUID derived from:

```text
source_document + section + chunk_index
```

Stable IDs are not required for the live build.

## Failure Behavior

### Failure before collection deletion

Leave the existing collection untouched and report the preparation error.

### Failure after collection creation

Report that the rebuild is incomplete. Do not present the collection as ready.
The instructor may safely rerun `setup()` because the next run starts from the
entire source corpus.

### Incorrect vector size

Stop before changing Qdrant. Do not truncate or pad a vector.

### Point-count mismatch

Treat setup as failed, display expected and actual counts, and rerun only after
the cause is understood.

## Consequences

### Benefits

- Simple to explain
- Deterministic final state
- No duplicate chunks
- Easy to rerun during development
- Stale source content cannot survive a successful rebuild

### Tradeoffs

- Re-embeds unchanged documents
- Temporarily replaces the collection rather than updating atomically
- Not suitable for a large or continuously updated production corpus

## Production Alternative

For a larger production system, build a versioned temporary collection, verify
it, then atomically switch a Qdrant alias. That strategy preserves service
availability and enables rollback, but is outside this demonstration.
