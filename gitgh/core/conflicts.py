"""Parsing e reconstrução de arquivos com marcadores de conflito de merge."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Union


@dataclass
class TextSegment:
    """Trecho de texto sem marcadores de conflito."""

    text: str  # pode conter várias linhas (sem o \n final do último bloco)


@dataclass
class ConflictSegment:
    """Bloco delimitado pelos marcadores de conflito de um merge."""

    ours: str
    theirs: str
    base: Optional[str] = None
    ours_label: str = "HEAD"
    theirs_label: str = ""

    def resolve(self, choice: str) -> str:
        """Resolve o bloco segundo ``choice``.

        Os valores aceitos são ``ours``, ``theirs``, ``both``, ``both_rev`` e
        ``base``; qualquer outro devolve string vazia.
        """
        if choice == "ours":
            return self.ours
        if choice == "theirs":
            return self.theirs
        if choice == "base":
            return self.base or ""
        if choice == "both":
            return self._join(self.ours, self.theirs)
        if choice == "both_rev":
            return self._join(self.theirs, self.ours)
        return ""

    @staticmethod
    def _join(a: str, b: str) -> str:
        """Concatena ``b`` depois de ``a``, garantindo uma quebra de linha."""
        if a and not a.endswith("\n"):
            a += "\n"
        return a + b


Segment = Union[TextSegment, ConflictSegment]


def parse_conflicts(content: str) -> list[Segment]:
    """Divide ``content`` em segmentos de texto normal e blocos de conflito."""
    lines = content.splitlines(keepends=True)
    segments: list[Segment] = []
    buf: list[str] = []
    i = 0
    n = len(lines)

    def flush_text() -> None:
        if buf:
            segments.append(TextSegment("".join(buf)))
            buf.clear()

    while i < n:
        line = lines[i]
        if line.startswith("<<<<<<<"):
            flush_text()
            ours_label = line[7:].strip()
            ours: list[str] = []
            base: list[str] = []
            theirs: list[str] = []
            has_base = False
            theirs_label = ""
            i += 1
            # ours até ||||||| ou =======
            while i < n and not lines[i].startswith("|||||||") and not lines[i].startswith("======="):
                ours.append(lines[i])
                i += 1
            if i < n and lines[i].startswith("|||||||"):
                has_base = True
                i += 1
                while i < n and not lines[i].startswith("======="):
                    base.append(lines[i])
                    i += 1
            # pula =======
            if i < n and lines[i].startswith("======="):
                i += 1
            while i < n and not lines[i].startswith(">>>>>>>"):
                theirs.append(lines[i])
                i += 1
            if i < n and lines[i].startswith(">>>>>>>"):
                theirs_label = lines[i][7:].strip()
                i += 1
            segments.append(ConflictSegment(
                ours="".join(ours), theirs="".join(theirs),
                base="".join(base) if has_base else None,
                ours_label=ours_label or "HEAD", theirs_label=theirs_label))
        else:
            buf.append(line)
            i += 1
    flush_text()
    return segments


def count_conflicts(content: str) -> int:
    """Conta os blocos de conflito presentes em ``content``."""
    return sum(1 for s in parse_conflicts(content) if isinstance(s, ConflictSegment))


def rebuild(segments: list[Segment], choices: list[Optional[str]]) -> str:
    """Reconstrói o arquivo; conflitos sem escolha mantêm os marcadores."""
    out: list[str] = []
    ci = 0
    for seg in segments:
        if isinstance(seg, TextSegment):
            out.append(seg.text)
        else:
            choice = choices[ci] if ci < len(choices) else None
            if choice:
                out.append(seg.resolve(choice))
            else:
                out.append(_markers(seg))
            ci += 1
    return "".join(out)


def _markers(seg: ConflictSegment) -> str:
    """Remonta um bloco de conflito com os marcadores originais."""
    parts = [f"<<<<<<< {seg.ours_label}\n", seg.ours]
    if not seg.ours.endswith("\n") and seg.ours:
        parts.append("\n")
    if seg.base is not None:
        parts.append("||||||| base\n")
        parts.append(seg.base)
        if seg.base and not seg.base.endswith("\n"):
            parts.append("\n")
    parts.append("=======\n")
    parts.append(seg.theirs)
    if seg.theirs and not seg.theirs.endswith("\n"):
        parts.append("\n")
    parts.append(f">>>>>>> {seg.theirs_label}\n")
    return "".join(parts)
