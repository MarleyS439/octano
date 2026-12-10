"""Shell interativo embutido, apoiado por um PTY real no Linux.

Mantém um modelo simplificado de tela (trata \\r, \\b, \\t e remove sequências
de escape ANSI), o que torna a saída de comandos — inclusive barras de
progresso — legível sem um emulador de terminal completo.
"""
from __future__ import annotations

import os
import shutil
from typing import Optional

import re

from PySide6.QtCore import Qt, QEvent, QSocketNotifier, QTimer, QUrl
from PySide6.QtGui import (
    QColor, QDesktopServices, QKeyEvent, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QCompleter, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QTextEdit, QVBoxLayout, QWidget,
)

from ..core.state import AppState
from .theme import mono_font, status_color

# Subcomandos git reconhecidos: digitar só "status" vira "git status".
_GIT_SUBCOMMANDS = {
    "status", "add", "commit", "push", "pull", "fetch", "log", "diff",
    "branch", "switch", "checkout", "merge", "rebase", "stash", "reset",
    "restore", "clone", "remote", "tag", "show", "revert", "cherry-pick",
    "init", "blame", "config", "rm", "mv", "clean", "describe", "reflog",
    "bisect", "worktree", "submodule",
}

# Sugestões de autocomplete para o campo de comando.
_COMPLETIONS = [
    "status", "add .", "add ", "commit -m \"\"", "commit --amend",
    "push", "push -u origin ", "pull", "pull --rebase", "fetch",
    "log --oneline --graph --decorate", "log -p", "diff", "diff --staged",
    "branch", "branch -a", "switch ", "switch -c ", "checkout ",
    "merge ", "rebase ", "rebase -i ", "stash", "stash pop", "stash list",
    "reset --soft HEAD~1", "reset --hard HEAD~1", "restore ", "restore --staged ",
    "remote -v", "tag", "show ", "revert ", "cherry-pick ", "reflog",
    "gh pr create", "gh pr status", "gh pr list", "gh repo view --web",
    "clear", "ls", "cd ",
]

# Só http(s): não transformar em link clicável esquemas como file:// ou ftp://,
# que poderiam abrir um arquivo local a partir da saída de um comando.
_URL_RE = re.compile(r"https?://[^\s'\"<>()\[\]{}]+")


class TerminalOutput(QPlainTextEdit):
    """Saída do terminal com realce de URLs (hover + Ctrl+clique para abrir)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._spans: list[tuple[int, int, str]] = []
        self.setMouseTracking(True)
        self.textChanged.connect(self._rescan_links)

    def _rescan_links(self) -> None:
        text = self.toPlainText()
        self._spans = []
        selections = []
        fmt = QTextCharFormat()
        fmt.setForeground(status_color("accent"))
        fmt.setFontUnderline(True)
        doc = self.document()
        for m in _URL_RE.finditer(text):
            url = m.group(0).rstrip(".,;:)")
            start, end = m.start(), m.start() + len(url)
            self._spans.append((start, end, url))
            sel = QTextEdit.ExtraSelection()
            cur = QTextCursor(doc)
            cur.setPosition(start)
            cur.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            sel.cursor = cur
            sel.format = fmt
            selections.append(sel)
        self.setExtraSelections(selections)

    def _url_at(self, pos) -> str:
        cursor = self.cursorForPosition(pos)
        idx = cursor.position()
        for start, end, url in self._spans:
            if start <= idx < end:
                return url
        return ""

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        url = self._url_at(event.position().toPoint())
        if url:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(f"Ctrl+clique para abrir:\n{url}")
        else:
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
            self.setToolTip("")
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            url = self._url_at(event.position().toPoint())
            if url:
                QDesktopServices.openUrl(QUrl(url))
                return
        super().mousePressEvent(event)

try:
    import fcntl
    import pty
    import signal
    import struct
    import termios
    _PTY_OK = True
except ImportError:  # pragma: no cover - não-Linux
    _PTY_OK = False


class AnsiScreen:
    """Modelo mínimo de tela que interpreta controles e descarta escapes ANSI."""

    def __init__(self, max_lines: int = 5000) -> None:
        self.lines: list[str] = []
        self.cur = ""
        self.col = 0
        self.max_lines = max_lines
        self._state = "normal"
        self._csi = ""

    def reset(self) -> None:
        self.lines = []
        self.cur = ""
        self.col = 0

    def feed(self, text: str) -> None:
        for ch in text:
            self._feed_char(ch)
        if len(self.lines) > self.max_lines:
            self.lines = self.lines[-self.max_lines:]

    def _feed_char(self, ch: str) -> None:
        st = self._state
        if st == "esc":
            if ch == "[":
                self._state = "csi"
                self._csi = ""
            elif ch in ("]", "P", "X", "^", "_"):
                # OSC/DCS/SOS/PM/APC: strings terminadas por BEL ou ST (ESC \).
                self._state = "string"
            elif ch == "c":          # RIS — reset total
                self.reset()
                self._state = "normal"
            elif ch in "()*+-./":    # designação de charset: consome 1 caractere
                self._state = "charset"
            else:
                self._state = "normal"
            return
        if st == "charset":
            self._state = "normal"
            return
        if st == "csi":
            if "\x40" <= ch <= "\x7e":
                self._handle_csi(ch)
                self._state = "normal"
            else:
                self._csi += ch
            return
        if st == "string":
            if ch == "\x07":
                self._state = "normal"
            elif ch == "\x1b":
                self._state = "string_esc"
            # demais caracteres: descartados (payload da string)
            return
        if st == "string_esc":
            if ch == "\\":
                self._state = "normal"      # ST completo (ESC \)
            else:
                # ST malformado: a string terminou e inicia nova sequência ESC.
                self._state = "esc"
                self._feed_char(ch)
            return

        o = ord(ch)
        if ch == "\x1b":
            self._state = "esc"
        elif ch == "\n":
            self.lines.append(self.cur)
            self.cur = ""
            self.col = 0
        elif ch == "\r":
            self.col = 0
        elif ch == "\b":
            self.col = max(0, self.col - 1)
        elif ch == "\t":
            target = (self.col // 8 + 1) * 8
            self._overwrite(" " * (target - self.col))
        elif o < 32:
            pass  # outros caracteres de controle ignorados
        else:
            self._overwrite(ch)

    def _handle_csi(self, final: str) -> None:
        # Só interpretamos a limpeza de tela; o resto é descartado.
        if final == "J" and self._csi in ("2", "3"):
            self.reset()

    def _overwrite(self, s: str) -> None:
        for ch in s:
            if self.col < len(self.cur):
                self.cur = self.cur[:self.col] + ch + self.cur[self.col + 1:]
            else:
                self.cur += ch
            self.col += 1

    def text(self) -> str:
        return "\n".join(self.lines + [self.cur])


class TerminalPanel(QWidget):
    def __init__(self, state: AppState, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.state = state
        self._master_fd: Optional[int] = None
        self._proc = None
        self._notifier: Optional[QSocketNotifier] = None
        self._screen = AnsiScreen()
        self._history: list[str] = []
        self._hist_index = 0
        self._render_pending = False
        self._clear_on_start = True
        self._build()
        self.state.repo_opened.connect(self._on_repo)
        QTimer.singleShot(0, self.start_shell)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Apenas o shell: saída + linha de entrada. As ações ficam no menu de
        # contexto (clique direito) e em atalhos de teclado.
        self.output = TerminalOutput()
        self.output.setReadOnly(True)
        self.output.setFont(mono_font())
        self.output.setMaximumBlockCount(6000)
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.output.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.output.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.output.customContextMenuRequested.connect(self._context_menu)
        root.addWidget(self.output, 1)

        in_row = QHBoxLayout()
        in_row.setContentsMargins(6, 2, 6, 4)
        self.prompt_lbl = QLabel("git ❯")
        self.prompt_lbl.setStyleSheet(f"color: {status_color('accent').name()}; font-weight: bold;")
        self.prompt_lbl.setToolTip("Shell com atalho para git: digitar “status” executa "
                                   "“git status”. Outros comandos (ls, cd, gh…) rodam normalmente.\n"
                                   "Enter: executar · ↑/↓: histórico · Ctrl+C: interromper · "
                                   "Ctrl+D: EOF · Ctrl+L: limpar · clique direito: mais ações")
        self.input = QLineEdit()
        self.input.setFont(mono_font())
        self.input.setFrame(False)
        self.input.setPlaceholderText("ex.: status  (vira “git status”) — ou qualquer comando do shell")
        self.input.returnPressed.connect(self._send_line)
        self.input.installEventFilter(self)

        completer = QCompleter(_COMPLETIONS, self.input)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.input.setCompleter(completer)
        in_row.addWidget(self.prompt_lbl)
        in_row.addWidget(self.input, 1)
        root.addLayout(in_row)

        if not _PTY_OK:
            self.output.setPlainText("PTY indisponível nesta plataforma; shell desabilitado.")
            self.input.setEnabled(False)

    def _context_menu(self, pos) -> None:
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        a_copy = QAction("Copiar", self)
        a_copy.triggered.connect(self.output.copy)
        a_int = QAction("Interromper (Ctrl+C)", self)
        a_int.triggered.connect(lambda: self._send_raw("\x03"))
        a_eof = QAction("Enviar EOF (Ctrl+D)", self)
        a_eof.triggered.connect(lambda: self._send_raw("\x04"))
        a_clear = QAction("Limpar (Ctrl+L)", self)
        a_clear.triggered.connect(self._clear)
        a_restart = QAction("Reiniciar shell", self)
        a_restart.triggered.connect(self.start_shell)
        menu.addAction(a_copy)
        menu.addSeparator()
        menu.addActions([a_int, a_eof, a_clear])
        menu.addSeparator()
        menu.addAction(a_restart)
        menu.exec(self.output.viewport().mapToGlobal(pos))

    # -------------------------------------------------------------- ciclo
    def _on_repo(self, _path: str) -> None:
        self.start_shell()

    def start_shell(self) -> None:
        if not _PTY_OK:
            return
        self._terminate()
        self._screen = AnsiScreen()
        cwd = self.state.repo_root or os.getcwd()
        shell = os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"
        try:
            master, slave = pty.openpty()
            rows, cols = self._winsize_values()
            self._set_winsize(master, rows, cols)
            env = dict(os.environ)
            env["TERM"] = "xterm-256color"
            env["GIT_PAGER"] = "cat"
            env["PAGER"] = "cat"
            env["COLUMNS"] = str(cols)
            env["LINES"] = str(rows)
            import subprocess
            self._proc = subprocess.Popen(
                [shell, "-i"], stdin=slave, stdout=slave, stderr=slave,
                cwd=cwd if os.path.isdir(cwd) else None, env=env,
                start_new_session=True, preexec_fn=self._preexec, close_fds=True)
            os.close(slave)
            flags = fcntl.fcntl(master, fcntl.F_GETFL)
            fcntl.fcntl(master, fcntl.F_SETFL, flags | os.O_NONBLOCK)
            self._master_fd = master
            self._notifier = QSocketNotifier(master, QSocketNotifier.Type.Read, self)
            self._notifier.activated.connect(self._on_readable)
            self.input.setFocus()
            # Limpa banners de inicialização (ex.: fastfetch/neofetch no rc):
            # o 'clear' é executado após o rc e remove a saída inicial.
            if self._clear_on_start:
                self._send_raw("clear\n")
        except OSError as exc:
            self.output.appendPlainText(f"[erro ao iniciar shell: {exc}]")

    _MAX_COLS = 160  # limite de largura do terminal

    def _winsize_values(self) -> tuple[int, int]:
        fm = self.output.fontMetrics()
        char_w = max(1, fm.horizontalAdvance("M"))
        line_h = max(1, fm.height())
        vp = self.output.viewport()
        w = vp.width() or self.output.width() or 900
        h = vp.height() or self.output.height() or 500
        cols = max(20, min(self._MAX_COLS, w // char_w))
        rows = max(5, min(400, h // line_h))
        return rows, cols

    def _update_winsize(self) -> None:
        if self._master_fd is None or not _PTY_OK:
            return
        rows, cols = self._winsize_values()
        self._set_winsize(self._master_fd, rows, cols)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_winsize()

    @staticmethod
    def _preexec() -> None:  # pragma: no cover - roda no filho
        try:
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        except OSError:
            pass

    @staticmethod
    def _set_winsize(fd: int, rows: int, cols: int) -> None:
        try:
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except OSError:
            pass

    def _on_readable(self) -> None:
        if self._master_fd is None:
            return
        try:
            chunks = []
            while True:
                try:
                    data = os.read(self._master_fd, 65536)
                except BlockingIOError:
                    break
                if not data:
                    break
                chunks.append(data)
                if len(data) < 65536:
                    break
            if chunks:
                self._screen.feed(b"".join(chunks).decode("utf-8", "replace"))
                self._schedule_render()
        except OSError:
            # EIO: o shell terminou.
            self._on_shell_exit()

    def _schedule_render(self) -> None:
        if self._render_pending:
            return
        self._render_pending = True
        QTimer.singleShot(30, self._render)

    def _render(self) -> None:
        self._render_pending = False
        self.output.setPlainText(self._screen.text())
        sb = self.output.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _on_shell_exit(self) -> None:
        if self._notifier:
            self._notifier.setEnabled(False)
        self._screen.feed("\n[shell encerrado — use 'Reiniciar shell']\n")
        self._render()
        self._master_fd = None

    # -------------------------------------------------------------- entrada
    @staticmethod
    def _with_git_prefix(raw: str) -> str:
        """“status …” vira “git status …”; demais comandos passam intactos."""
        s = raw.strip()
        if not s:
            return raw
        first = s.split()[0]
        if first in _GIT_SUBCOMMANDS:
            return "git " + s
        return raw

    def _send_line(self) -> None:
        if self._master_fd is None:
            return
        raw = self.input.text()
        if raw.strip():
            self._history.append(raw)
        self._hist_index = len(self._history)
        self._send_raw(self._with_git_prefix(raw) + "\n")
        self.input.clear()

    def _send_raw(self, data: str) -> None:
        if self._master_fd is None:
            return
        try:
            os.write(self._master_fd, data.encode("utf-8"))
        except OSError as exc:
            self.output.appendPlainText(f"[erro de escrita: {exc}]")

    def eventFilter(self, obj, event):  # noqa: N802 - API Qt
        if obj is self.input and isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            # Com o popup do autocomplete aberto, ↑/↓ navegam nele, não no histórico.
            comp = self.input.completer()
            popup = comp.popup() if comp else None
            popup_open = bool(popup and popup.isVisible())
            if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and comp:
                self._complete(comp, popup, popup_open)
                return True
            if key == Qt.Key.Key_Up and not popup_open:
                self._history_nav(-1)
                return True
            if key == Qt.Key.Key_Down and not popup_open:
                self._history_nav(1)
                return True
            ctrl = event.modifiers() & Qt.KeyboardModifier.ControlModifier
            if key == Qt.Key.Key_C and ctrl:
                self._send_raw("\x03")
                return True
            if key == Qt.Key.Key_D and ctrl:
                self._send_raw("\x04")
                return True
            if key == Qt.Key.Key_L and ctrl:
                self._clear()
                return True
        return super().eventFilter(obj, event)

    def _complete(self, comp, popup, popup_open: bool) -> None:
        """Tab: aceita a sugestão em destaque ou abre/avança o popup."""
        if popup_open and popup is not None:
            idx = popup.currentIndex()
            text = idx.data() if idx.isValid() else comp.currentCompletion()
            if text:
                self.input.setText(text)
                self.input.setCursorPosition(len(text))
            popup.hide()
            return
        # popup fechado: dispara a completação com o texto atual
        comp.setCompletionPrefix(self.input.text())
        if comp.completionCount() == 1:
            self.input.setText(comp.currentCompletion())
            self.input.setCursorPosition(len(self.input.text()))
        elif comp.completionCount() > 1:
            comp.complete()

    def _history_nav(self, delta: int) -> None:
        if not self._history:
            return
        self._hist_index = max(0, min(len(self._history), self._hist_index + delta))
        if self._hist_index < len(self._history):
            self.input.setText(self._history[self._hist_index])
        else:
            self.input.clear()

    def _clear(self) -> None:
        self._screen = AnsiScreen()
        self.output.clear()

    # -------------------------------------------------------------- shutdown
    def _terminate(self) -> None:
        if self._notifier:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._notifier = None
        if self._master_fd is not None:
            try:
                os.close(self._master_fd)
            except OSError:
                pass
            self._master_fd = None
        if self._proc is not None:
            try:
                if _PTY_OK:
                    os.killpg(os.getpgid(self._proc.pid), signal.SIGTERM)
                else:
                    self._proc.terminate()
            except (OSError, ProcessLookupError):
                pass
            self._proc = None

    def shutdown(self) -> None:
        self._terminate()
