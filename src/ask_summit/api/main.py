from fastapi import FastAPI, HTTPException

from ask_summit.clients.four_geeks import ProviderError
from ask_summit.models import AskRequest, AskResponse
from ask_summit.pipeline.rag import query

app = FastAPI(
    title="Ask Summit RAG",
    description="Grounded attendee assistance for the fictional Ask Summit 2026.",
    version="0.1.0",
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
