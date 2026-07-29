from fastapi import FastAPI, HTTPException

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

    answer = query(question)
    return AskResponse.model_validate(answer)
