from pathlib import Path
import os

import chromadb


def main() -> None:
    # Same defaults used by your FastAPI routers
    persist_directory = Path(
        os.getenv("VECTOR_STORE_DIR", "data/chroma")
    )

    collection_name = "vaultrag_voyage_v1"

    client = chromadb.PersistentClient(
        path=str(persist_directory.resolve())
    )

    try:
        collection = client.get_collection(name=collection_name)
    except Exception as exc:
        print(f"Could not access collection: {exc}")
        return

    total_chunks = collection.count()

    print(f"Collection: {collection_name}")
    print(f"Persist directory: {persist_directory.resolve()}")
    print(f"Chunks found: {total_chunks}")

    if total_chunks == 0:
        print("Collection is already empty.")
        return

    confirmation = input(
        "\nThis will permanently delete ALL indexed chunks. "
        "Type DELETE to continue: "
    )

    if confirmation != "DELETE":
        print("Deletion cancelled.")
        return

    deleted_count = 0

    # Fetch IDs in batches to avoid loading all records at once.
    batch_size = 500

    while True:
        result = collection.get(
            limit=batch_size,
            include=[],
        )

        ids = result["ids"]

        if not ids:
            break

        collection.delete(ids=ids)
        deleted_count += len(ids)

    print(f"\nDeleted chunks: {deleted_count}")
    print(f"Remaining chunks: {collection.count()}")


if __name__ == "__main__":
    main()