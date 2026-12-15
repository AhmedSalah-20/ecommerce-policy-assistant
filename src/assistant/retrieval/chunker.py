"""Build stable, section-based chunks from loaded policy documents."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from assistant.retrieval.loader import PolicyDocument, PolicySection

_NON_SLUG_CHARACTERS = re.compile(r"[^a-z0-9]+")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class PolicyChunk:
    chunk_id: str
    doc_id: str
    title: str
    section_heading: str
    version: str
    source_path: str
    text: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> PolicyChunk:
        expected = {
            "chunk_id",
            "doc_id",
            "title",
            "section_heading",
            "version",
            "source_path",
            "text",
        }
        if set(value) != expected or any(not isinstance(value[key], str) for key in expected):
            raise ValueError("Policy chunk record has missing, extra, or non-string fields.")

        def field(name: str) -> str:
            item = value[name]
            if not isinstance(item, str):
                raise ValueError("Policy chunk record has missing, extra, or non-string fields.")
            return item

        return cls(
            chunk_id=field("chunk_id"),
            doc_id=field("doc_id"),
            title=field("title"),
            section_heading=field("section_heading"),
            version=field("version"),
            source_path=field("source_path"),
            text=field("text"),
        )


def _slugify(heading: str) -> str:
    slug = _NON_SLUG_CHARACTERS.sub("-", heading.lower()).strip("-")
    if not slug:
        raise ValueError(f"Section heading does not produce a valid slug: {heading!r}")
    return slug


def _split_long_paragraph(paragraph: str, max_words: int) -> list[str]:
    """Split an oversized paragraph at sentence boundaries, then at word boundaries."""
    sentences = _SENTENCE_BOUNDARY.split(paragraph)
    if all(len(sentence.split()) <= max_words for sentence in sentences):
        parts: list[str] = []
        current: list[str] = []
        for sentence in sentences:
            if current and len(" ".join(current + [sentence]).split()) > max_words:
                parts.append(" ".join(current))
                current = []
            current.append(sentence)
        if current:
            parts.append(" ".join(current))
        return parts

    words = paragraph.split()
    return [" ".join(words[start:start + max_words]) for start in range(0, len(words), max_words)]


def _section_parts(section: PolicySection, max_words: int) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", section.text) if part.strip()]
    parts: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph.split()) > max_words:
            parts.extend(_split_long_paragraph(paragraph, max_words))
        else:
            parts.append(paragraph)
    return parts


def _last_sentence(text: str) -> str:
    sentences = _SENTENCE_BOUNDARY.split(text.strip())
    return sentences[-1] if sentences else text.strip()


def _chunk_bodies(section: PolicySection, max_words: int) -> list[str]:
    parts = _section_parts(section, max_words)
    bodies: list[str] = []
    current: list[str] = []

    for part in parts:
        candidate = "\n\n".join(current + [part])
        if current and len(candidate.split()) > max_words:
            bodies.append("\n\n".join(current))
            overlap = _last_sentence(current[-1])
            current = [overlap, part]
        else:
            current.append(part)

    if current:
        bodies.append("\n\n".join(current))
    return bodies


def chunk_policies(
    documents: list[PolicyDocument],
    max_words: int = 250,
) -> list[PolicyChunk]:
    """Create stable chunks, retaining the original section ID for its first chunk."""
    if max_words < 1:
        raise ValueError("max_words must be at least 1.")

    chunks: list[PolicyChunk] = []
    for document in documents:
        for section in document.sections:
            section_slug = _slugify(section.heading)
            for index, body in enumerate(_chunk_bodies(section, max_words), start=1):
                chunk_id = f"{document.doc_id}#{section_slug}"
                if index > 1:
                    chunk_id += f"-{index}"
                contextual_text = f"{document.title} — {section.heading}\n\n{body}"
                chunks.append(
                    PolicyChunk(
                        chunk_id=chunk_id,
                        doc_id=document.doc_id,
                        title=document.title,
                        section_heading=section.heading,
                        version=document.version,
                        source_path=document.source_path,
                        text=contextual_text,
                    )
                )
    return chunks
