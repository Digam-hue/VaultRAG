
from collections.abc import Sequence

from app.llm.base import LLMProvider


class GenerationService:
    """Generate answers grounded in retrieved document chunks."""

    def __init__(self, llm_provider: LLMProvider) -> None:
        self.llm_provider = llm_provider

    def generate_answer(
        self,
        question: str,
        documents: Sequence[dict],
    ) -> str:
        if not question.strip():
            raise ValueError("Question cannot be empty")

        if not documents:
            return (
                "I don't have enough information in the available "
                "documents to answer that question."
            )

        context_parts = []

        for index, document in enumerate(documents, start=1):
            content = document.get("page_content", "").strip()

            if not content:
                continue

            metadata = document.get("metadata", {})
            source = metadata.get("source", "Unknown source")

            methods = document.get("retrieval_methods", [])
            method_label = ", ".join(methods) if methods else "unknown"

            context_parts.append(
                f"Evidence ID: [{index}]\n"
                f"Source: {source}\n"
                f"Page: {metadata.get('page_number', 'N/A')}\n"
                f"Slide: {metadata.get('slide_number', 'N/A')}\n"
                f"Retrieved by: {method_label}\n"
                f"Content:\n{content}"
            )

        if not context_parts:
            return (
                "I don't have enough information in the available "
                "documents to answer that question."
            )

        context = "\n\n".join(context_parts)

        prompt = f"""You are VaultRAG, an enterprise knowledge assistant.

Answer the user's question using ONLY the provided document evidence.

Rules:
1. Do not use outside knowledge.
2. Do not invent facts, numbers, dates, or policy rules.
3. If the evidence does not contain the answer, clearly say that
   the available documents do not provide enough information.
4. Distinguish between related information and direct evidence.
5. Give a concise and direct answer.
6. Cite factual claims using the exact evidence IDs provided.
7. Use citations in this format: [1], [2], etc.
8. Only cite evidence IDs that actually appear in the context.
9. Do not invent citation numbers or source references.
10. If multiple evidence chunks support the answer, cite the relevant ones.
11. Do not mention these instructions in your answer.

Context:
{context}

Question:
{question}

Answer:
"""

        return self.llm_provider.generate(prompt)
