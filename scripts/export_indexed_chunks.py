
import json
import os
from pathlib import Path

from app.vectorstore.chroma_store import ChromaVectorStore


def main() -> None:
    persist_directory = Path(
        os.getenv("VECTOR_STORE_DIR", "data/chroma")
    )

    store = ChromaVectorStore(
        persist_directory=persist_directory,
        collection_name="vaultrag_voyage_v1",
    )

    collection = store.collection
    total_chunks = collection.count()

    print(f"Collection: {collection.name}")
    print(f"Total indexed chunks: {total_chunks}")

    chunks = []
    batch_size = 500

    for offset in range(0, total_chunks, batch_size):
        result = collection.get(
            limit=batch_size,
            offset=offset,
            include=["documents", "metadatas"],
        )

        for page_content, metadata in zip(
            result["documents"],
            result["metadatas"],
        ):
            if not metadata:
                continue

            chunks.append({
                "source": metadata.get("source"),
                "document_id": metadata.get("document_id"),
                "chunk_id": metadata.get("chunk_id"),
                "chunk_count": metadata.get("chunk_count"),
                "access_level": metadata.get("access_level"),
                "page_content": page_content,
            })

    chunks.sort(
        key=lambda item: (
            item["source"] or "",
            item["chunk_id"] if item["chunk_id"] is not None else -1,
        )
    )

    output_path = Path("data/evaluation/indexed_chunks.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(chunks, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    unique_sources = {
        chunk["source"]
        for chunk in chunks
        if chunk["source"]
    }

    print(f"\nExported chunks: {len(chunks)}")
    print(f"Unique documents: {len(unique_sources)}")
    print(f"Output: {output_path}")

    print("\nDocuments:")
    for source in sorted(unique_sources):
        count = sum(
            chunk["source"] == source
            for chunk in chunks
        )
        print(f"  {source}: {count} chunks")


if __name__ == "__main__":
    main()
