from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from ask_summit.agent.graph import get_compiled_graph
from ask_summit.agent.models import (
    AgentQueryRequest,
    AgentQueryResponse,
    AgentTraceResponse,
)
from ask_summit.agent.service import AgentInputError, get_trace_events, run_agent
from ask_summit.clients.four_geeks import ProviderError
from ask_summit.harness.audit import get_guardrail_store
from ask_summit.harness.models import GuardrailSummary
from ask_summit.memory.models import MemoryAuditResponse, MemoryListResponse
from ask_summit.memory.store import get_memory_store
from ask_summit.models import AskRequest, AskResponse
from ask_summit.pipeline.rag import query


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Compile the graph at startup so structural failures surface immediately."""
    get_compiled_graph()
    yield


app = FastAPI(
    title="Ask Summit RAG",
    description="Grounded attendee assistance for the fictional Ask Summit 2026.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question cannot be blank")

    try:
        answer = query(question)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=f"Model provider error: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Retrieval or vector-store error: {type(exc).__name__}",
        ) from exc

    return AskResponse.model_validate(answer.model_dump())


@app.post("/agent/query", response_model=AgentQueryResponse)
def agent_query(request: AgentQueryRequest) -> AgentQueryResponse:
    """Adapt HTTP input/output while the compiled graph owns agent behavior."""
    try:
        agent_options = {"thread_id": request.thread_id}
        if request.profile_id is not None:
            agent_options["profile_id"] = request.profile_id
        result = run_agent(request.question, **agent_options)
    except AgentInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=f"Model provider error: {exc}") from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Agent graph error: {type(exc).__name__}",
        ) from exc

    return AgentQueryResponse(
        **result.answer.model_dump(),
        run_id=result.run_id,
        thread_id=result.thread_id,
        profile_id=result.profile_id,
        memory_proposal=result.memory_proposal,
        memory_used=result.memory_used,
    )


@app.get("/agent/traces/{run_id}", response_model=AgentTraceResponse)
def agent_trace(run_id: str) -> AgentTraceResponse:
    """Expose safe trace summaries for live inspection and evaluation."""
    events = get_trace_events(run_id)
    if not events:
        raise HTTPException(status_code=404, detail="Agent trace not found")
    return AgentTraceResponse(run_id=run_id, events=events)


@app.get("/agent/guardrails/summary", response_model=GuardrailSummary)
def guardrail_summary() -> GuardrailSummary:
    """Expose aggregate guardrail counts without prompts or sensitive content."""
    return get_guardrail_store().summary()


@app.get("/agent/memory/{profile_id}", response_model=MemoryListResponse)
def agent_memory(profile_id: str) -> MemoryListResponse:
    """List active approved preferences for an opaque demo profile."""
    return MemoryListResponse(
        profile_id=profile_id,
        memories=get_memory_store().list_active(profile_id),
    )


@app.get("/agent/memory/{profile_id}/audit", response_model=MemoryAuditResponse)
def agent_memory_audit(profile_id: str) -> MemoryAuditResponse:
    """Show proposal outcomes without storing or exposing raw chat history."""
    return MemoryAuditResponse(
        profile_id=profile_id,
        proposals=get_memory_store().list_proposals(profile_id),
    )
