"""Policy loader: read the policy .md files, parse the front matter, split into sections.

README sections 7.2 and 7.3. The loader only READS and VALIDATES. Chunking and
chunk IDs are done later by chunker.py.

A policy file looks like this:

    ---
    doc_id: cancellation_policy
    title: Order Cancellation Policy
    version: 1.0
    last_updated: 2026-01-01
    language: en
    ---

    # Order Cancellation Policy
    (preamble, e.g. the "fictional document" line)

    ## Scope
    text...

    ## Cancellation after shipping
    text...

Rules checked here (README section 7.1, "Authoring rules"):
  - the 5 front matter fields exist and are not empty
  - doc_id is the file name without ".md"
  - `##` headings are NOT numbered (the heading slug is the chunk ID)
  - no duplicate `##` heading in one document, no empty section
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# src/assistant/retrieval/loader.py -> project root is 3 levels above the package folder.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_POLICIES_DIR = PROJECT_ROOT / "data" / "policies"

REQUIRED_FIELDS = ("doc_id", "title", "version", "last_updated", "language")

_H2 = re.compile(r"^##\s+(.*\S)\s*$")  # "## Title" (not "###")
_NUMBERED_HEADING = re.compile(r"^\d+[.)]\s")  # "3. Title" or "3) Title"
_DOC_ID = re.compile(r"^[a-z0-9_]+$")


class PolicyLoadError(ValueError):
    """A policy file is missing, malformed or breaks an authoring rule."""


@dataclass(frozen=True)
class PolicySection:
    heading: str  # text of the `##` heading, e.g. "Cancellation after shipping"
    text: str  # body of the section (without the heading line)


@dataclass(frozen=True)
class PolicyDocument:
    doc_id: str
    title: str
    version: str
    last_updated: str
    language: str
    source_path: str
    preamble: str  # text between the front matter and the first `##` heading
    sections: tuple[PolicySection, ...]
    word_count: int  # words after the front matter (README section 7.7 counts the same way)


def _split_front_matter(text: str, source: str) -> tuple[dict[str, str], str]:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise PolicyLoadError(f"{source}: the file must start with a '---' front matter block.")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise PolicyLoadError(f"{source}: the front matter block is not closed by '---'.") from None

    fields: dict[str, str] = {}
    for number, line in enumerate(lines[1:end], start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        if not separator or not key.strip():
            raise PolicyLoadError(f"{source}: invalid front matter line {number}: {line!r}")
        fields[key.strip()] = value.strip().strip("'\"")

    body = "\n".join(lines[end + 1:])
    return fields, body


def _split_sections(body: str, source: str) -> tuple[str, tuple[PolicySection, ...]]:
    preamble_lines: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    in_code_block = False

    for line in body.split("\n"):
        if line.lstrip().startswith("```"):
            in_code_block = not in_code_block
        match = None if in_code_block else _H2.match(line)
        if match:
            sections.append((match.group(1).strip(), []))
        elif sections:
            sections[-1][1].append(line)
        else:
            preamble_lines.append(line)

    seen: set[str] = set()
    result: list[PolicySection] = []
    for heading, lines in sections:
        if _NUMBERED_HEADING.match(heading):
            raise PolicyLoadError(
                f"{source}: heading must not be numbered: '## {heading}' (README section 7.1)."
            )
        if heading.lower() in seen:
            raise PolicyLoadError(f"{source}: duplicate heading: '## {heading}'.")
        seen.add(heading.lower())
        text = "\n".join(lines).strip()
        if not text:
            raise PolicyLoadError(f"{source}: the section '## {heading}' is empty.")
        result.append(PolicySection(heading=heading, text=text))

    if not result:
        raise PolicyLoadError(f"{source}: no '## ' section found.")
    return "\n".join(preamble_lines).strip(), tuple(result)


def parse_policy_text(text: str, source: str = "<text>") -> PolicyDocument:
    """Parse the content of one policy file. `source` is only used in error messages."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")  # BOM + Windows newlines
    fields, body = _split_front_matter(text, source)

    for name in REQUIRED_FIELDS:
        if not fields.get(name):
            raise PolicyLoadError(f"{source}: missing or empty front matter field '{name}'.")
    if not _DOC_ID.match(fields["doc_id"]):
        raise PolicyLoadError(
            f"{source}: doc_id must use only a-z, 0-9 and '_': {fields['doc_id']!r}."
        )

    preamble, sections = _split_sections(body, source)
    return PolicyDocument(
        doc_id=fields["doc_id"],
        title=fields["title"],
        version=fields["version"],
        last_updated=fields["last_updated"],
        language=fields["language"],
        source_path=source,
        preamble=preamble,
        sections=sections,
        word_count=len(body.split()),
    )


def load_policy_file(path: str | Path) -> PolicyDocument:
    """Read and parse one policy file (UTF-8)."""
    path = Path(path)
    if not path.is_file():
        raise PolicyLoadError(f"Policy file not found: {path}")
    document = parse_policy_text(path.read_text(encoding="utf-8"), source=path.name)
    if document.doc_id != path.stem:
        raise PolicyLoadError(
            f"{path.name}: doc_id '{document.doc_id}' must equal the file name '{path.stem}'."
        )
    return PolicyDocument(**{**document.__dict__, "source_path": str(path)})


def load_policies(policies_dir: str | Path = DEFAULT_POLICIES_DIR) -> list[PolicyDocument]:
    """Load every `*.md` file of the folder, sorted by doc_id."""
    folder = Path(policies_dir)
    if not folder.is_dir():
        raise PolicyLoadError(f"Policy folder not found: {folder}")
    files = sorted(folder.glob("*.md"))
    if not files:
        raise PolicyLoadError(f"No .md policy file in: {folder}")
    documents = [load_policy_file(file) for file in files]
    return sorted(documents, key=lambda d: d.doc_id)