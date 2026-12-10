"""Modelos de dados imutáveis usados pela camada git/gh."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FileStatus:
    """Estado de um arquivo segundo ``git status --porcelain=v2``."""

    path: str
    x: str = "."          # estado no índice (staged)
    y: str = "."          # estado na árvore de trabalho (unstaged)
    orig_path: Optional[str] = None
    untracked: bool = False
    ignored: bool = False
    submodule: str = "N..."

    @property
    def is_staged(self) -> bool:
        # Arquivo em conflito é uma categoria à parte (não é "preparado").
        if self.is_conflicted:
            return False
        return not self.untracked and not self.ignored and self.x not in (".", " ")

    @property
    def is_unstaged(self) -> bool:
        if self.untracked:
            return True
        # Arquivo em conflito é uma categoria à parte (não é "modificado").
        if self.is_conflicted:
            return False
        return self.y not in (".", " ")

    @property
    def is_renamed(self) -> bool:
        return self.x == "R" or self.y == "R" or self.orig_path is not None

    @property
    def is_conflicted(self) -> bool:
        pair = self.x + self.y
        return pair in ("DD", "AU", "UD", "UA", "DU", "AA", "UU")

    def label(self, staged: bool) -> str:
        code = self.x if staged else self.y
        mapping = {
            "M": "modificado",
            "A": "adicionado",
            "D": "removido",
            "R": "renomeado",
            "C": "copiado",
            "T": "tipo alterado",
            "U": "em conflito",
            "?": "não rastreado",
            "!": "ignorado",
        }
        if self.untracked:
            return "não rastreado"
        if self.is_conflicted:
            return "em conflito"
        return mapping.get(code, "alterado")

    @property
    def status_char(self) -> str:
        if self.untracked:
            return "?"
        if self.is_conflicted:
            return "!"
        return (self.x if self.x not in (".", " ") else self.y)


@dataclass
class BranchInfo:
    name: str
    oid: str = ""
    upstream: Optional[str] = None
    ahead: int = 0
    behind: int = 0
    current: bool = False

    @property
    def tracking(self) -> str:
        if not self.upstream:
            return ""
        bits = []
        if self.ahead:
            bits.append(f"↑{self.ahead}")
        if self.behind:
            bits.append(f"↓{self.behind}")
        return " ".join(bits)


@dataclass
class RepoStatus:
    branch: Optional[str] = None
    upstream: Optional[str] = None
    oid: str = ""
    ahead: int = 0
    behind: int = 0
    detached: bool = False
    initial: bool = False
    files: list[FileStatus] = field(default_factory=list)

    @property
    def staged(self) -> list[FileStatus]:
        return [f for f in self.files if f.is_staged]

    @property
    def unstaged(self) -> list[FileStatus]:
        return [f for f in self.files if f.is_unstaged and not f.untracked]

    @property
    def untracked(self) -> list[FileStatus]:
        return [f for f in self.files if f.untracked]

    @property
    def conflicted(self) -> list[FileStatus]:
        return [f for f in self.files if f.is_conflicted]

    @property
    def is_clean(self) -> bool:
        return not self.files


@dataclass
class Commit:
    sha: str
    short: str
    parents: list[str]
    author: str
    author_email: str
    author_date: str
    committer: str
    commit_date: str
    subject: str
    body: str = ""
    refs: str = ""

    @property
    def ref_list(self) -> list[str]:
        if not self.refs:
            return []
        return [r.strip() for r in self.refs.split(",") if r.strip()]


@dataclass
class Remote:
    name: str
    url: str


@dataclass
class Stash:
    index: int
    name: str
    message: str
    branch: str = ""
