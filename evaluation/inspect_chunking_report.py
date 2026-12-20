
import json
from pathlib import Path
from collections import Counter
from statistics import mean, median

report_dir = Path("evaluation/chunking_reports")
reports = sorted(
    report_dir.glob("*.json"),
    key=lambda path: path.stat().st_mtime,
)

if not reports:
    raise FileNotFoundError("No chunking JSON reports found.")

report = json.loads(reports[-1].read_text())

print(f"Report: {reports[-1].name}")

for strategy, details in report["strategies"].items():
    stats = details["chunk_statistics"]

    print(f"\n{'=' * 55}")
    print(f"STRATEGY: {strategy}")
    print(f"{'=' * 55}")

    print("Chunk count:", stats["chunk_count"])
    print("Average characters:", round(
        stats["average_chunk_characters"], 2
    ))
    print("Total characters:", stats["total_chunk_characters"])
    print("Approximate tokens:", stats["approximate_token_count"])
    print("Payload bytes:", stats["serialized_index_payload_bytes"])

    print("Chunking time:", round(
        details["chunking_time_ms"], 2
    ), "ms")

    print("Index build time:", round(
        details["index_build_time_ms"], 2
    ), "ms")

    if strategy == "parent_child":
        print("Parent count:", stats["parent_count"])
