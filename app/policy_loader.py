"""Load policy Markdown files and split them into numbered sections."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app import config

SECTION_RE = re.compile(r"^##\s+(\d+)\.\s+(.+?)\s*$")
TITLE_RE = re.compile(r"^#\s+(.+?)\s*$")
EFFECTIVE_RE = re.compile(r"^Effective date:\s*(\d{4}-\d{2}-\d{2})\s*$")


@dataclass(frozen=True)
class Section:
    """One numbered section of one policy document."""

    doc: str
    title: str
    number: str
    heading: str
    body: str
    effective: str | None = None

    @property
    def key(self) -> str:
        return f"{self.doc}#{self.number}"

    def citation(self) -> dict:
        return {"doc": self.doc, "title": self.title, "section": self.number}


def _parse_file(path: Path) -> list[Section]:
    text = path.read_text(encoding="utf-8")
    title = path.stem.replace("_", " ").title()
    effective = None
    sections: list[Section] = []
    current: tuple[str, str] | None = None
    body: list[str] = []
    for line in text.splitlines():
        m_title = TITLE_RE.match(line)
        if m_title and not line.startswith("##"):
            title = m_title.group(1)
            continue
        m_eff = EFFECTIVE_RE.match(line.strip())
        if m_eff:
            effective = m_eff.group(1)
            continue
        m_sec = SECTION_RE.match(line)
        if m_sec:
            if current is not None:
                sections.append(
                    Section(path.stem, title, current[0], current[1], "\n".join(body).strip(), effective)
                )
            current = (m_sec.group(1), m_sec.group(2))
            body = []
            continue
        if current is not None:
            body.append(line)
    if current is not None:
        sections.append(Section(path.stem, title, current[0], current[1], "\n".join(body).strip(), effective))
    return sections


@lru_cache(maxsize=8)
def _load_cached(directory: str) -> tuple[Section, ...]:
    path = Path(directory)
    result: list[Section] = []
    for md in sorted(path.glob("*.md")):
        result.extend(_parse_file(md))
    return tuple(result)


def load_sections(directory: Path | None = None) -> list[Section]:
    """All sections from all policy files, in file order."""
    return list(_load_cached(str(directory or config.POLICY_DIR)))


def clear_cache() -> None:
    """Forget cached policy files. Used by tests."""
    _load_cached.cache_clear()


def get_section(doc: str, number: str) -> Section:
    """Find one section by document id and section number."""
    for s in load_sections():
        if s.doc == doc and s.number == number:
            return s
    raise KeyError(f"Unknown policy section: {doc} §{number}")


def cite(doc: str, number: str) -> dict:
    """Citation dict for a section. Fails loudly if the section does not exist."""
    return get_section(doc, number).citation()


def format_citation(c: dict) -> str:
    """Short human form, for example 'Refund Policy §2'."""
    return f"{c['title']} §{c['section']}"


def format_citations(citations: list[dict]) -> str:
    """All citations on one line."""
    return "; ".join(format_citation(c) for c in citations)


def dedupe_citations(citations: list[dict]) -> list[dict]:
    """Remove duplicates, keep order."""
    seen: set[str] = set()
    out: list[dict] = []
    for c in citations:
        key = f"{c.get('doc')}#{c.get('section')}"
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def effective_date(doc: str) -> str | None:
    """Effective date of a dated document, or None."""
    for s in load_sections():
        if s.doc == doc:
            return s.effective
    return None
