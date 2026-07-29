---
name: Ask Summit Chat UI
overview: Add a Next.js (App Router) React TypeScript chat UI in `frontend/` that calls the existing FastAPI `/ask` endpoint through a Next.js proxy, keeps an in-memory message history for the session, and documents how to run it alongside the API.
todos:
  - id: api-debug-retrieval
    content: Avoid double-retrieve in query path; optional retrieval payload when RAG_DEBUG=true
    status: in_progress
  - id: scaffold-next
    content: Scaffold frontend/ Next.js App Router TypeScript app with proxy route and env example
    status: pending
  - id: chat-ui
    content: "Build chat history UI: composer, suggestions, citations, loading/errors, light/dark, retrieval drawer"
    status: pending
  - id: verify-docs
    content: npm run build; update README, insights, progress, project-structure, memory-bank
    status: pending
isProject: false
---

# Ask Summit — Simple Next.js Chat UI

## Approach

Create a separate [`frontend/`](frontend/) Next.js App Router app (React + TypeScript). The browser talks only to Next.js; a Route Handler proxies to FastAPI so CORS stays unnecessary. Chat history lives in React `useState` and resets on reload.

```mermaid
flowchart LR
  ui[Next.js Chat UI] --> proxy["POST /api/ask"]
  proxy --> fastapi["FastAPI POST /ask"]
  fastapi --> rag[query retrieve generate]
```

## Backend tweak (small)

In [`src/ask_summit/api/main.py`](src/ask_summit/api/main.py), enable CORS is **not** required if we proxy. Instead:

1. Add optional debug retrieval on the ask path when `settings.rag_debug` is true:
   - Extend response with optional `retrieval: list[{document, section, score, version, effective_date, text}]` (never raw Qdrant objects).
   - Wire this in `pipeline.rag.query` or the API by calling `retrieve` once and passing context into `generate_answer` (avoid double retrieve).
2. Keep public non-debug responses as today: `answer`, `citations`, `grounded`.

This unlocks the specs’ “Show retrieval” drawer without exposing vectors/prompts/keys.

## Frontend app

Scaffold with `create-next-app` into `frontend/` (TypeScript, App Router, ESLint, no Tailwind-heavy dashboard kit). Styling: CSS modules + CSS variables for **light and dark** themes (system preference + a simple toggle). Visual direction: conference-concierge for Ask Summit (harbor/teal accent, expressive display font)—not purple-gradient / Inter defaults.

### Key files

| Path | Role |
|---|---|
| `frontend/app/page.tsx` | Chat page shell |
| `frontend/app/layout.tsx` | Brand title, theme class |
| `frontend/app/globals.css` | Light/dark tokens, layout |
| `frontend/components/ChatApp.tsx` | History state, submit, suggested questions |
| `frontend/components/MessageList.tsx` | Scrollable user/assistant turns |
| `frontend/components/Composer.tsx` | Input + send; disable while loading |
| `frontend/components/CitationList.tsx` | Expandable citations |
| `frontend/components/RetrievalDrawer.tsx` | Dev-only panel when retrieval payload present |
| `frontend/app/api/ask/route.ts` | Proxy to `ASK_SUMMIT_API_URL` (default `http://127.0.0.1:8000`) |
| `frontend/.env.example` | `ASK_SUMMIT_API_URL=http://127.0.0.1:8000` |
| `frontend/lib/types.ts` | `AskResponse`, message types |

### UX behavior

- **History:** `messages: ChatMessage[]` in component state only (no `localStorage`).
- **Suggested questions:** the five demo questions from the README (buttons fill/send).
- **Loading / error:** pending assistant placeholder; show API error text as an assistant error turn without inventing an answer.
- **Answer:** readable markdown-ish plain text (preserve newlines); show `grounded` badge when false (abstention).
- **Citations:** expandable list under each assistant reply.
- **Retrieval drawer:** collapsed by default; shown only if the response includes `retrieval` (`RAG_DEBUG=true` on the API).

### Chat message shape

```ts
type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: { document: string; section: string }[];
  grounded?: boolean;
  retrieval?: RetrievalHit[];
  error?: boolean;
};
```

## Docs and project hygiene

- Update [`README.md`](README.md) with a **Frontend** section: run API on `:8000`, `cd frontend && npm install && npm run dev` on `:3000`.
- Update [`insights.md`](insights.md), [`progress.md`](progress.md), and [`project-structure.md`](project-structure.md) for the UI phase.
- Store this plan under `memory-bank/documentation/` while in progress; move to `past-implementations/` when done.
- Add `frontend/node_modules` / `.next` to [`.gitignore`](.gitignore) if missing.
- Run `npm run build` in `frontend/` and fix until it passes.

## Out of scope

- Persisted chat, auth, streaming tokens, separate design-system package, changing fictional KB facts.
