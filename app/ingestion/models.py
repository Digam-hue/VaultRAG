
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ExtractedSection(BaseModel):
    """A text section extracted from an original document."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Document(BaseModel):
    """A searchable chunk with source and access metadata."""

    model_config = ConfigDict(
        validate_assignment=True,
        extra="forbid",
    )

    page_content: str = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
