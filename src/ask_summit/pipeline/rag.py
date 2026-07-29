from ask_summit.models import Answer, RetrievedChunk


def retrieve(
    question: str,
    *,
    k: int = 5,
    min_score: float = 0.55,
) -> list[RetrievedChunk]:
    """Retrieve relevant chunks and resolve conflicts using source precedence."""
    raise NotImplementedError("Implement Qdrant retrieval and score filtering")


def generate_answer(question: str, context: list[RetrievedChunk]) -> Answer:
    """Generate a grounded, cited answer from retrieved conference context."""
    raise NotImplementedError("Implement prompt assembly and generation")


def query(question: str) -> Answer:
    """Public RAG entry point: retrieve evidence, then generate an answer."""
    context = retrieve(question)
    return generate_answer(question, context)
