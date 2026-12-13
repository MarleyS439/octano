"""Parsing de diffs unificados em uma estrutura rica.

Suporta a construção de visões lado a lado e o realce intra-linha por palavra
(via :mod:`difflib`), além de extrair hunks individuais para stage/unstage
parcial.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Optional

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")


@dataclass
class DiffLine:
    """Uma linha de diff unificado, com o número nas versões antiga e nova."""

    kind: str           # 'context' | 'add' | 'del'
    text: str
    old_no: Optional[int] = None
    new_no: Optional[int] = None


@dataclass
class Hunk:
    """Um trecho contínuo de alterações (hunk) de um diff."""

    header: str
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[DiffLine] = field(default_factory=list)
    raw: str = ""        # texto bruto do hunk, incluindo a linha @@

    @property
    def summary(self) -> str:
        """Devolve o cabeçalho do hunk ou um intervalo equivalente."""
        return self.header.strip() or f"@@ -{self.old_start} +{self.new_start} @@"


@dataclass
class DiffFile:
    """Um arquivo alterado, com metadados e a lista de hunks."""

    old_path: str = ""
    new_path: str = ""
    header: list[str] = field(default_factory=list)
    hunks: list[Hunk] = field(default_factory=list)
    is_binary: bool = False
    is_new: bool = False
    is_deleted: bool = False
    is_rename: bool = False
    mode_change: str = ""

    @property
    def path(self) -> str:
        """Caminho do arquivo, com preferência pelo lado novo."""
        return self.new_path or self.old_path

    @property
    def added(self) -> int:
        """Número de linhas adicionadas no arquivo."""
        return sum(1 for h in self.hunks for l in h.lines if l.kind == "add")

    @property
    def removed(self) -> int:
        """Número de linhas removidas no arquivo."""
        return sum(1 for h in self.hunks for l in h.lines if l.kind == "del")

    def patch_for_hunk(self, hunk: Hunk) -> str:
        """Reconstrói um patch mínimo aplicável contendo apenas ``hunk``."""
        head = [f"diff --git a/{self.old_path or self.new_path} b/{self.new_path or self.old_path}"]
        head.append(f"--- {'a/' + self.old_path if self.old_path else '/dev/null'}")
        head.append(f"+++ {'b/' + self.new_path if self.new_path else '/dev/null'}")
        return "\n".join(head) + "\n" + hunk.raw.rstrip("\n") + "\n"


def parse_diff(text: str) -> list[DiffFile]:
    """Transforma a saída de ``git diff`` em uma lista de :class:`DiffFile`."""
    files: list[DiffFile] = []
    if not text:
        return files
    lines = text.split("\n")
    cur: Optional[DiffFile] = None
    cur_hunk: Optional[Hunk] = None
    old_no = new_no = 0
    hunk_raw: list[str] = []

    def close_hunk() -> None:
        nonlocal cur_hunk, hunk_raw
        if cur_hunk is not None:
            cur_hunk.raw = "\n".join(hunk_raw)
            hunk_raw = []
            cur_hunk = None

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if line.startswith("diff --git"):
            close_hunk()
            cur = DiffFile(header=[line])
            files.append(cur)
            m = re.match(r"diff --git a/(.*) b/(.*)$", line)
            if m:
                cur.old_path = m.group(1)
                cur.new_path = m.group(2)
        elif cur is not None and line.startswith("--- "):
            cur.header.append(line)
            p = line[4:]
            if p == "/dev/null":
                cur.is_new = True
            elif p.startswith("a/"):
                cur.old_path = p[2:]
        elif cur is not None and line.startswith("+++ "):
            cur.header.append(line)
            p = line[4:]
            if p == "/dev/null":
                cur.is_deleted = True
            elif p.startswith("b/"):
                cur.new_path = p[2:]
        elif cur is not None and line.startswith("@@"):
            close_hunk()
            m = _HUNK_RE.match(line)
            if m:
                old_start = int(m.group(1))
                old_count = int(m.group(2) or 1)
                new_start = int(m.group(3))
                new_count = int(m.group(4) or 1)
                cur_hunk = Hunk(header=m.group(5), old_start=old_start, old_count=old_count,
                                new_start=new_start, new_count=new_count)
                cur.hunks.append(cur_hunk)
                hunk_raw = [line]
                old_no = old_start
                new_no = new_start
        elif cur_hunk is not None and cur is not None:
            hunk_raw.append(line)
            if line.startswith("+"):
                cur_hunk.lines.append(DiffLine("add", line[1:], None, new_no))
                new_no += 1
            elif line.startswith("-"):
                cur_hunk.lines.append(DiffLine("del", line[1:], old_no, None))
                old_no += 1
            elif line.startswith("\\"):
                # "\ No newline at end of file" — anexa ao bruto mas não conta.
                pass
            elif line.startswith(" ") or line == "":
                cur_hunk.lines.append(DiffLine("context", line[1:] if line else "", old_no, new_no))
                old_no += 1
                new_no += 1
        elif cur is not None:
            low = line.lower()
            cur.header.append(line)
            if "binary files" in low or line.startswith("Binary files"):
                cur.is_binary = True
            elif line.startswith("rename "):
                cur.is_rename = True
            elif line.startswith("new file mode"):
                cur.is_new = True
            elif line.startswith("deleted file mode"):
                cur.is_deleted = True
            elif line.startswith("old mode") or line.startswith("new mode"):
                cur.mode_change = line
        i += 1
    close_hunk()
    return files


# --------------------------------------------------------------- lado a lado
@dataclass
class SideRow:
    """Uma linha da visão lado a lado de um diff."""

    kind: str  # 'context' | 'add' | 'del' | 'mod' | 'hunk'
    left_no: Optional[int] = None
    left_text: str = ""
    right_no: Optional[int] = None
    right_text: str = ""
    left_segments: Optional[list[tuple[str, bool]]] = None
    right_segments: Optional[list[tuple[str, bool]]] = None


def _word_segments(a: str, b: str) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
    """Segmenta duas linhas em (texto, mudou?) a nível de palavra/token."""
    token_re = re.compile(r"\w+|\s+|[^\w\s]")
    at = token_re.findall(a)
    bt = token_re.findall(b)
    sm = difflib.SequenceMatcher(a=at, b=bt, autojunk=False)
    left: list[tuple[str, bool]] = []
    right: list[tuple[str, bool]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        lt = "".join(at[i1:i2])
        rt = "".join(bt[j1:j2])
        if tag == "equal":
            if lt:
                left.append((lt, False))
            if rt:
                right.append((rt, False))
        else:
            if lt:
                left.append((lt, True))
            if rt:
                right.append((rt, True))
    return left, right


def build_side_by_side(dfile: DiffFile, word_level: bool = True) -> list[SideRow]:
    """Transforma os hunks de um arquivo em linhas pareadas esquerda/direita."""
    rows: list[SideRow] = []
    for hunk in dfile.hunks:
        rows.append(SideRow(kind="hunk", left_text=hunk.summary))
        pending_del: list[DiffLine] = []
        pending_add: list[DiffLine] = []

        def flush() -> None:
            nonlocal pending_del, pending_add
            pairs = min(len(pending_del), len(pending_add))
            for k in range(pairs):
                d = pending_del[k]
                a = pending_add[k]
                ls = rs = None
                if word_level:
                    ls, rs = _word_segments(d.text, a.text)
                rows.append(SideRow(kind="mod", left_no=d.old_no, left_text=d.text,
                                    right_no=a.new_no, right_text=a.text,
                                    left_segments=ls, right_segments=rs))
            for d in pending_del[pairs:]:
                rows.append(SideRow(kind="del", left_no=d.old_no, left_text=d.text))
            for a in pending_add[pairs:]:
                rows.append(SideRow(kind="add", right_no=a.new_no, right_text=a.text))
            pending_del = []
            pending_add = []

        for ln in hunk.lines:
            if ln.kind == "del":
                pending_del.append(ln)
            elif ln.kind == "add":
                pending_add.append(ln)
            else:
                flush()
                rows.append(SideRow(kind="context", left_no=ln.old_no, left_text=ln.text,
                                    right_no=ln.new_no, right_text=ln.text))
        flush()
    return rows
