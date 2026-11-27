from app.ingestion.loader import load_text_file


def test_load_text_file():
    file_path = "data/documents/public_policy.txt"

    content = load_text_file(file_path)

    assert content != ""
    assert "DOCUMENT TITLE: Employee General" in content