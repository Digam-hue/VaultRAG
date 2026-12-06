
from pathlib import Path
from collections.abc import Sequence

import chromadb

from app.embeddings.base import EmbeddingVector
from app.ingestion.models import Document
from app.core.document_paths import validate_document_source


class ChromaVectorStore:
    """Persistent vector storage using externally generated embeddings."""

    def __init__(
        self,
        persist_directory: Path,
        collection_name: str = "vaultrag_voyage_v1",
    ) -> None:
        persist_directory.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(persist_directory.resolve())
        )

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def add_documents(
        self,
        documents: Sequence[Document],
        embeddings: Sequence[EmbeddingVector],
    ) -> None:
        if len(documents) != len(embeddings):
            raise ValueError(
                "The number of documents must match the number of embeddings"
            )

        if not documents:
            return

        ids: list[str] = []
        texts: list[str] = []
        metadatas: list[dict] = []
        vectors: list[list[float]] = []

        for document, embedding in zip(documents, embeddings):
            metadata = document.metadata

            if not embedding:
                raise ValueError("Embedding vectors cannot be empty")

            document_id = metadata.get("document_id")
            chunk_id = metadata.get("chunk_id")

            if document_id is None or chunk_id is None:
                raise ValueError(
                    "Each document must have document_id and chunk_id metadata"
                )

            ids.append(f"{document_id}:{chunk_id}")
            texts.append(document.page_content)

            clean_metadata = {}

            for key, value in metadata.items():
                if isinstance(value, (str, int, float, bool)):
                    clean_metadata[key] = value
                elif value is not None:
                    raise ValueError(
                        f"Unsupported metadata value for key: {key}"
                    )

            metadatas.append(clean_metadata)
            vectors.append([float(value) for value in embedding])

        dimensions = {len(vector) for vector in vectors}

        if len(dimensions) != 1:
            raise ValueError(
                "All embeddings must have the same dimensions"
            )

        self.collection.upsert(
            ids=ids,
            documents=texts,
            metadatas=metadatas,
            embeddings=vectors,
        )

    def get_document_id_by_source(
        self,
        source: str,
    ) -> str | None:
        """Resolve an exact relative source path to its internal document ID."""

        source = validate_document_source(source)

        result = self.collection.get(
            where={"source": source},
            include=["metadatas"],
        )

        document_ids = {
            metadata.get("document_id")
            for metadata in result["metadatas"]
            if metadata and metadata.get("document_id")
        }

        if not document_ids:
            return None

        if len(document_ids) > 1:
            raise RuntimeError(
                f"Multiple document IDs found for source: {source}"
            )

        return next(iter(document_ids))

    def delete_document(self, document_id: str) -> int:
        """Delete all chunks belonging to one document."""

        if not document_id:
            raise ValueError("document_id cannot be empty")

        result = self.collection.get(
            where={"document_id": document_id},
            include=["metadatas"],
        )

        ids = result["ids"]

        if not ids:
            return 0

        self.collection.delete(ids=ids)

        return len(ids)

    def list_documents(self) -> list[dict]:
        """Return one summary per indexed document."""

        result = self.collection.get(
            include=["metadatas"]
        )

        documents = {}

        for metadata in result["metadatas"]:
            if not metadata:
                continue

            document_id = metadata.get("document_id")

            if not document_id:
                continue

            if document_id not in documents:
                documents[document_id] = {
                    "document_id": document_id,
                    "source": metadata.get("source"),
                    "access_level": metadata.get("access_level"),
                    "chunks_count": 0,
                    "content_hash": metadata.get("content_hash"),
                }

            documents[document_id]["chunks_count"] += 1

        return list(documents.values())

    def update_document_access_level(
        self,
        document_id: str,
        access_level: str,
    ) -> int:
        """Update access metadata for every chunk of a document."""

        if not document_id:
            raise ValueError("document_id cannot be empty")

        if access_level not in {"public", "hr"}:
            raise ValueError("Invalid access level")

        result = self.collection.get(
            where={"document_id": document_id},
            include=["metadatas"],
        )

        ids = result["ids"]
        metadatas = result["metadatas"]

        if not ids:
            return 0

        updated_metadatas = [
            {
                **metadata,
                "access_level": access_level,
            }
            for metadata in metadatas
        ]

        self.collection.update(
            ids=ids,
            metadatas=updated_metadatas,
        )

        return len(ids)

    def similarity_search(
        self,
        query_embedding: EmbeddingVector,
        top_k: int = 5,
        allowed_access_levels: Sequence[str] | None = None,
    ) -> list[dict]:

        if not query_embedding:
            raise ValueError("Query embedding cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        collection_count = self.collection.count()

        if collection_count == 0:
            return []

        where = None

        if allowed_access_levels is not None:
            if not allowed_access_levels:
                return []

            where = {
                "access_level": {
                    "$in": list(allowed_access_levels)
                }
            }

        result = self.collection.query(
            query_embeddings=[
                [float(value) for value in query_embedding]
            ],
            n_results=min(top_k, collection_count),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        matches = []

        for i, text in enumerate(result["documents"][0]):
            matches.append(
                {
                    "page_content": text,
                    "metadata": result["metadatas"][0][i],
                    "distance": result["distances"][0][i],
                }
            )

        return matches
    def get_documents(
    self,
    allowed_access_levels: Sequence[str] | None = None,
) -> list[dict]:
        """Retrieve indexed chunks, applying access control in Chroma."""

        if allowed_access_levels is not None and not allowed_access_levels:
            return []

        where = None

        if allowed_access_levels is not None:
            where = {
                "access_level": {
                    "$in": list(allowed_access_levels)
                }
            }

        result = self.collection.get(
            where=where,
            include=["documents", "metadatas"],
        )

        documents = []

        for page_content, metadata in zip(
            result["documents"],
            result["metadatas"],
        ):
            documents.append(
                {
                    "page_content": page_content,
                    "metadata": metadata,
                }
            )

        return documents
