"""Realce de sintaxe leve e multi-linguagem, sem dependências externas.

Fornece, para uma dada linguagem, uma lista de regras (regex + tipo de token).
A aplicação usa uma máscara de cobertura para que comentários e strings
tenham prioridade sobre palavras-chave e números.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtGui import QColor, QTextCharFormat

from .theme import is_dark

# ----------------------------------------------------------------- linguagens
_C_FAMILY_KW = [
    "auto", "break", "case", "catch", "char", "class", "const", "continue",
    "default", "delete", "do", "double", "else", "enum", "export", "extends",
    "extern", "false", "final", "finally", "float", "for", "function", "goto",
    "if", "implements", "import", "in", "instanceof", "int", "interface", "let",
    "long", "namespace", "new", "null", "operator", "package", "private",
    "protected", "public", "return", "short", "signed", "sizeof", "static",
    "struct", "switch", "template", "this", "throw", "true", "try", "typedef",
    "typeof", "union", "unsigned", "using", "var", "virtual", "void", "volatile",
    "while", "yield", "async", "await", "const", "func", "go", "defer", "map",
    "range", "select", "chan", "fn", "impl", "mut", "pub", "trait", "match",
    "unsafe", "where", "move", "ref", "Self", "self",
]
_PY_KW = [
    "and", "as", "assert", "async", "await", "break", "class", "continue",
    "def", "del", "elif", "else", "except", "finally", "for", "from", "global",
    "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass",
    "raise", "return", "try", "while", "with", "yield", "True", "False", "None",
    "match", "case", "self", "cls",
]
_SHELL_KW = [
    "if", "then", "else", "elif", "fi", "for", "in", "do", "done", "while",
    "until", "case", "esac", "function", "select", "return", "local", "export",
    "declare", "readonly", "set", "unset", "echo", "cd", "source", "alias",
    "trap", "shift", "exit", "break", "continue",
]
_SQL_KW = [
    "select", "from", "where", "insert", "into", "values", "update", "set",
    "delete", "create", "table", "drop", "alter", "add", "column", "join",
    "inner", "left", "right", "outer", "on", "group", "by", "order", "having",
    "limit", "offset", "and", "or", "not", "null", "as", "distinct", "union",
    "index", "primary", "key", "foreign", "references", "default", "unique",
]


@dataclass
class LangRules:
    """Regras de realce de uma linguagem (palavras-chave, comentários, strings)."""

    keywords: list[str]
    line_comments: list[str] = field(default_factory=list)
    block_comment: Optional[tuple[str, str]] = None
    strings: list[str] = field(default_factory=lambda: ['"', "'"])
    decorator: Optional[str] = None


_LANGS: dict[str, LangRules] = {
    "python": LangRules(_PY_KW, ["#"], ('"""', '"""'), ['"', "'"], decorator="@"),
    "c_family": LangRules(_C_FAMILY_KW, ["//"], ("/*", "*/"), ['"', "'", "`"]),
    "shell": LangRules(_SHELL_KW, ["#"], None, ['"', "'"]),
    "sql": LangRules(_SQL_KW, ["--"], ("/*", "*/"), ["'", '"']),
    "css": LangRules(["important", "px", "em", "rem", "rgb", "rgba"], [], ("/*", "*/"), ['"', "'"]),
    "yaml": LangRules(["true", "false", "null", "yes", "no"], ["#"], None, ['"', "'"]),
    "json": LangRules(["true", "false", "null"], [], None, ['"']),
}

_EXT_MAP = {
    ".py": "python", ".pyw": "python", ".pyi": "python",
    ".c": "c_family", ".h": "c_family", ".cpp": "c_family", ".cc": "c_family",
    ".hpp": "c_family", ".cxx": "c_family", ".java": "c_family",
    ".js": "c_family", ".jsx": "c_family", ".ts": "c_family", ".tsx": "c_family",
    ".mjs": "c_family", ".cjs": "c_family", ".go": "c_family", ".rs": "c_family",
    ".cs": "c_family", ".kt": "c_family", ".swift": "c_family", ".php": "c_family",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell", ".fish": "shell",
    ".sql": "sql", ".css": "css", ".scss": "css", ".less": "css",
    ".yml": "yaml", ".yaml": "yaml", ".json": "json",
}

_BASENAME_MAP = {
    "Dockerfile": "shell", "Makefile": "shell", ".bashrc": "shell",
    ".zshrc": "shell", ".profile": "shell", "PKGBUILD": "shell",
}


def lang_for_path(path: Optional[str]) -> Optional[str]:
    """Escolhe a linguagem de realce a partir do nome/extensão do arquivo."""
    if not path:
        return None
    import os
    base = os.path.basename(path)
    if base in _BASENAME_MAP:
        return _BASENAME_MAP[base]
    _, ext = os.path.splitext(base)
    return _EXT_MAP.get(ext.lower())


# -------------------------------------------------------------- compilação
@dataclass
class CompiledRules:
    """Regras de ``LangRules`` já compiladas em expressões regulares."""

    comment_res: list[re.Pattern]
    string_res: list[re.Pattern]
    number_re: re.Pattern
    keyword_re: Optional[re.Pattern]
    decorator_re: Optional[re.Pattern]


_cache: dict[str, CompiledRules] = {}


def compiled_rules(lang: str) -> Optional[CompiledRules]:
    """Devolve as regras compiladas da linguagem, com cache em memória."""
    if lang in _cache:
        return _cache[lang]
    rules = _LANGS.get(lang)
    if rules is None:
        return None
    comment_res = [re.compile(re.escape(c) + r".*$") for c in rules.line_comments]
    string_res = []
    for q in rules.strings:
        if q == "`":
            string_res.append(re.compile(r"`(?:\\.|[^`\\])*`?"))
        else:
            string_res.append(re.compile(rf"{q}(?:\\.|[^{q}\\])*{q}?"))
    number_re = re.compile(r"\b(?:0[xX][0-9a-fA-F]+|\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?)\b")
    keyword_re = None
    if rules.keywords:
        keyword_re = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in rules.keywords) + r")\b")
    decorator_re = re.compile(re.escape(rules.decorator) + r"[\w.]+") if rules.decorator else None
    cr = CompiledRules(comment_res, string_res, number_re, keyword_re, decorator_re)
    _cache[lang] = cr
    return cr


# ------------------------------------------------------------------- cores
@dataclass
class SyntaxColors:
    """Cores de cada tipo de token do realce de sintaxe."""

    keyword: QColor
    string: QColor
    comment: QColor
    number: QColor
    decorator: QColor


def syntax_colors() -> SyntaxColors:
    """Monta a paleta de realce conforme o tema claro ou escuro."""
    if is_dark():
        return SyntaxColors(
            keyword=QColor(197, 134, 192), string=QColor(206, 145, 120),
            comment=QColor(106, 153, 85), number=QColor(181, 206, 168),
            decorator=QColor(220, 220, 170))
    return SyntaxColors(
        keyword=QColor(154, 30, 150), string=QColor(166, 70, 20),
        comment=QColor(70, 130, 70), number=QColor(30, 110, 160),
        decorator=QColor(130, 110, 0))


def make_formats() -> dict[str, QTextCharFormat]:
    """Cria um formato de texto (cor, negrito, itálico) por tipo de token."""
    c = syntax_colors()
    out: dict[str, QTextCharFormat] = {}
    for name, color, bold, italic in [
        ("keyword", c.keyword, True, False),
        ("string", c.string, False, False),
        ("comment", c.comment, False, True),
        ("number", c.number, False, False),
        ("decorator", c.decorator, False, False),
    ]:
        fmt = QTextCharFormat()
        fmt.setForeground(color)
        if bold:
            fmt.setFontWeight(600)
        if italic:
            fmt.setFontItalic(True)
        out[name] = fmt
    return out


def spans(lang: str, text: str) -> list[tuple[int, int, str]]:
    """Devolve [(início, comprimento, tipo)] para ``text`` na linguagem ``lang``.

    Comentários e strings têm prioridade (mascaram o resto da linha/trecho).
    """
    cr = compiled_rules(lang)
    if cr is None or not text:
        return []
    covered = bytearray(len(text))
    result: list[tuple[int, int, str]] = []

    def claim(start: int, end: int, kind: str) -> None:
        for i in range(start, min(end, len(text))):
            covered[i] = 1
        result.append((start, end - start, kind))

    # 1) comentários de linha
    for rex in cr.comment_res:
        for m in rex.finditer(text):
            claim(m.start(), m.end(), "comment")
    # 2) strings (ignora as que já caem em comentário)
    for rex in cr.string_res:
        for m in rex.finditer(text):
            if covered[m.start()]:
                continue
            claim(m.start(), m.end(), "string")
    # 3) decorators
    if cr.decorator_re:
        for m in cr.decorator_re.finditer(text):
            if not covered[m.start()]:
                claim(m.start(), m.end(), "decorator")
    # 4) números e palavras-chave só fora do que já foi coberto
    for kind, rex in (("number", cr.number_re), ("keyword", cr.keyword_re)):
        if rex is None:
            continue
        for m in rex.finditer(text):
            if any(covered[i] for i in range(m.start(), m.end())):
                continue
            result.append((m.start(), m.end() - m.start(), kind))
    return result
