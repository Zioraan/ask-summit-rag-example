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
        result = run_agent(request.question, thread_id=request.thread_id)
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
