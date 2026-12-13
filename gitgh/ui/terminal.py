r"""Shell interativo embutido, apoiado por um PTY real no Linux.

Mantém um modelo simplificado de tela (trata \r, \b, \t, limpeza de linha e
interpreta cores ANSI/SGR, inclusive 256 cores e truecolor), o que torna a saída
de comandos — inclusive barras de progresso coloridas — legível e com as cores
originais, sem um emulador de terminal completo.
"""
from __future__ import annotations

import os
import shutil
from typing import Optional

import re

from PySide6.QtCore import Qt, QEvent, QSocketNotifier, QTimer, QUrl
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QKeyEvent, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QComboBox, QCompleter, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QTextEdit, QVBoxLayout, QWidget,
)

from ..core.state import AppState
from .theme import mono_font, open_url, status_color

# Sugestões de autocomplete para o campo de comando (comandos completos).
_COMPLETIONS = [
    "git status", "git add .", "git add ", "git commit -m \"\"",
    "git commit --amend", "git push", "git push -u origin ", "git pull",
    "git pull --rebase", "git fetch",
    "git log --oneline --graph --decorate", "git log -p", "git diff",
    "git diff --staged", "git branch", "git branch -a", "git switch ",
    "git switch -c ", "git checkout ", "git merge ", "git rebase ",
    "git rebase -i ", "git stash", "git stash pop", "git stash list",
    "git reset --soft HEAD~1", "git reset --hard HEAD~1", "git restore ",
    "git restore --staged ", "git remote -v", "git tag", "git show ",
    "git revert ", "git cherry-pick ", "git reflog",
    "gh pr create", "gh pr status", "gh pr list", "gh repo view --web",
    "clear", "ls", "cd ",
]

# Só http(s): não transformar em link clicável esquemas como file:// ou ftp://,
# que poderiam abrir um arquivo local a partir da saída de um comando.
_URL_RE = re.compile(r"https?://[^\s'\"<>()\[\]{}]+")

# Fundo e texto padrão do terminal (escuro, para as cores ANSI contrastarem).
_TERM_BG = "#1e1e1e"
_TERM_FG = "#d4d4d4"

# 16 cores ANSI (0-7 normais, 8-15 brilhantes) — tema escuro, estilo VS Code.
_ANSI16 = [
    (0, 0, 0), (205, 49, 49), (13, 188, 121), (229, 229, 16),
    (36, 114, 200), (188, 63, 188), (17, 168, 205), (229, 229, 229),
    (102, 102, 102), (241, 76, 76), (35, 209, 139), (245, 245, 67),
    (59, 142, 234), (214, 112, 214), (41, 184, 219), (255, 255, 255),
]
_CUBE = (0, 95, 135, 175, 215, 255)  # níveis do cubo 6x6x6 (índices 16-231)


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
                open_url(url)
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


# Estilo de um trecho: (fg, bg, bold, italic, underline, inverse, dim).
# fg/bg: None (padrão), int 0-255 (índice ANSI) ou (r, g, b) truecolor.
_DEFAULT_STYLE = (None, None, False, False, False, False, False)

# Um "run" é (texto, estilo); uma linha renderizada é uma lista de runs.
Style = tuple
Run = tuple


class AnsiScreen:
    """Modelo mínimo de tela que interpreta controles e cores ANSI/SGR.

    Guarda, por caractere da linha atual, o texto e o estilo vigente, para que a
    renderização preserve as cores. Linhas concluídas são agrupadas em "runs"
    (trechos de mesmo estilo) para desenhar rápido.
    """

    def __init__(self, max_lines: int = 5000) -> None:
        self.lines: list[list[Run]] = []
        self.cur_chars: list[str] = []
        self.cur_styles: list[Style] = []
        self.col = 0
        self.style: Style = _DEFAULT_STYLE
        self.max_lines = max_lines
        self._state = "normal"
        self._csi = ""

    def reset(self) -> None:
        """Zera a tela e o estilo corrente."""
        self.lines = []
        self.cur_chars = []
        self.cur_styles = []
        self.col = 0

    def feed(self, text: str) -> None:
        """Alimenta o modelo com um trecho de texto vindo do PTY."""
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
                self.style = _DEFAULT_STYLE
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
            self.lines.append(self._runs(self.cur_chars, self.cur_styles))
            self.cur_chars = []
            self.cur_styles = []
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
        """Despacha um comando CSI já completo (parâmetros + caractere final)."""
        if final == "m":
            self._apply_sgr(self._csi)
        elif final == "J" and self._csi in ("2", "3"):
            self.reset()
        elif final == "K":
            self._erase_line(self._csi or "0")
        elif final == "G":          # posição absoluta de coluna
            self.col = max(0, self._csi_int(self._csi, 1) - 1)
        elif final in ("C", "D"):   # move o cursor na linha (direita/esquerda)
            n = self._csi_int(self._csi, 1)
            self.col = max(0, self.col + (n if final == "C" else -n))

    @staticmethod
    def _csi_int(csi: str, default: int) -> int:
        """Interpreta o parâmetro CSI como inteiro, usando o padrão se falhar."""
        try:
            return int(csi)
        except ValueError:
            return default

    def _erase_line(self, mode: str) -> None:
        """Apaga parte da linha atual conforme o modo CSI (0, 1 ou 2)."""
        if mode in ("", "0"):            # do cursor até o fim
            del self.cur_chars[self.col:]
            del self.cur_styles[self.col:]
        elif mode == "1":                # do início até o cursor
            for i in range(min(self.col + 1, len(self.cur_chars))):
                self.cur_chars[i] = " "
                self.cur_styles[i] = _DEFAULT_STYLE
        elif mode == "2":                # linha inteira
            self.cur_chars = []
            self.cur_styles = []

    def _apply_sgr(self, csi: str) -> None:
        """Aplica um comando SGR (cores/estilos) ao estilo corrente."""
        nums = csi.split(";") if csi else ["0"]
        fg, bg, bold, italic, underline, inverse, dim = self.style
        i = 0
        while i < len(nums):
            tok = nums[i].strip()
            n = int(tok) if tok.isdigit() else 0
            if tok == "" or n == 0:
                fg = bg = None
                bold = italic = underline = inverse = dim = False
            elif n == 1:
                bold = True
            elif n == 2:
                dim = True
            elif n == 3:
                italic = True
            elif n == 4:
                underline = True
            elif n == 7:
                inverse = True
            elif n == 22:
                bold = dim = False
            elif n == 23:
                italic = False
            elif n == 24:
                underline = False
            elif n == 27:
                inverse = False
            elif 30 <= n <= 37:
                fg = n - 30
            elif n == 38:
                fg, i = self._ext_color(nums, i)
            elif n == 39:
                fg = None
            elif 40 <= n <= 47:
                bg = n - 40
            elif n == 48:
                bg, i = self._ext_color(nums, i)
            elif n == 49:
                bg = None
            elif 90 <= n <= 97:
                fg = n - 90 + 8
            elif 100 <= n <= 107:
                bg = n - 100 + 8
            i += 1
        self.style = (fg, bg, bold, italic, underline, inverse, dim)

    @staticmethod
    def _ext_color(nums: list[str], i: int):
        """Interpreta 38/48 estendido: ';5;n' (256 cores) ou ';2;r;g;b' (truecolor)."""
        if i + 1 < len(nums):
            mode = nums[i + 1].strip()
            if mode == "5" and i + 2 < len(nums):
                try:
                    return int(nums[i + 2]), i + 2
                except ValueError:
                    return None, i + 2
            if mode == "2" and i + 4 < len(nums):
                try:
                    return (int(nums[i + 2]), int(nums[i + 3]), int(nums[i + 4])), i + 4
                except ValueError:
                    return None, i + 4
        return None, i

    @staticmethod
    def _runs(chars: list[str], styles: list[Style]) -> list[Run]:
        """Agrupa caracteres de mesmo estilo em trechos consecutivos."""
        runs: list[Run] = []
        buf: list[str] = []
        last: Optional[Style] = None
        for ch, stl in zip(chars, styles):
            if stl != last:
                if buf:
                    runs.append(("".join(buf), last))
                buf = [ch]
                last = stl
            else:
                buf.append(ch)
        if buf:
            runs.append(("".join(buf), last))
        return runs

    def _overwrite(self, s: str) -> None:
        """Escreve texto na posição atual, sobrescrevendo a linha."""
        for ch in s:
            while self.col > len(self.cur_chars):
                self.cur_chars.append(" ")
                self.cur_styles.append(_DEFAULT_STYLE)
            if self.col < len(self.cur_chars):
                self.cur_chars[self.col] = ch
                self.cur_styles[self.col] = self.style
            else:
                self.cur_chars.append(ch)
                self.cur_styles.append(self.style)
            self.col += 1

    def render_runs(self) -> list[list[Run]]:
        """Devolve as linhas concluídas mais a linha em edição."""
        return self.lines + [self._runs(self.cur_chars, self.cur_styles)]

    def text(self) -> str:
        """Devolve o texto da tela sem estilos."""
        lines = ["".join(seg for seg, _ in line) for line in self.lines]
        lines.append("".join(self.cur_chars))
        return "\n".join(lines)


class TerminalPanel(QWidget):
    """Painel de terminal com shell real embutido e histórico de comandos."""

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
        self._fmt_cache: dict = {}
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
        self.output.setStyleSheet(
            f"QPlainTextEdit {{ background: {_TERM_BG}; color: {_TERM_FG}; }}")
        self.output.setMaximumBlockCount(6000)
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.output.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.output.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.output.customContextMenuRequested.connect(self._context_menu)
        root.addWidget(self.output, 1)

        in_row = QHBoxLayout()
        in_row.setContentsMargins(6, 2, 6, 4)
        self.prompt_lbl = QLabel("$")
        self.prompt_lbl.setStyleSheet(f"color: {status_color('accent').name()}; font-weight: bold;")
        self.prompt_lbl.setToolTip("Shell interativo. Os comandos rodam como digitados "
                                   "(git, gh, ls, cd…).\n"
                                   "Enter: executar · ↑/↓: histórico · Ctrl+C: interromper · "
                                   "Ctrl+D: EOF · Ctrl+L: limpar · clique direito: mais ações")
        self.input = QLineEdit()
        self.input.setFont(mono_font())
        self.input.setFrame(False)
        self.input.setPlaceholderText("digite um comando (git, gh, ls, cd…)")
        self.input.returnPressed.connect(self._send_line)
        self.input.installEventFilter(self)

        completer = QCompleter(_COMPLETIONS, self.input)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.input.setCompleter(completer)
        in_row.addWidget(self.prompt_lbl)
        in_row.addWidget(self.input, 1)

        self.shell_combo = QComboBox()
        self.shell_combo.setMinimumContentsLength(10)
        self.shell_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.shell_combo.setToolTip("Trocar o shell interativo")
        self._populate_shells()
        self.shell_combo.currentIndexChanged.connect(self._on_shell_selected)
        in_row.addWidget(self.shell_combo)
        root.addLayout(in_row)

        if not _PTY_OK:
            self.output.setPlainText("PTY indisponível nesta plataforma; shell desabilitado.")
            self.input.setEnabled(False)
            self.shell_combo.setEnabled(False)

    def _discover_shells(self) -> list[str]:
        """Lista shells instalados sem duplicar aliases ou caminhos simbólicos."""
        candidates: list[str] = []
        seen_real_paths: set[str] = set()
        administrative = {"rbash", "git-shell", "systemd-home-fallback-shell"}

        def add_shell(shell: str) -> None:
            shell = (shell or "").strip()
            if not shell or not os.path.isfile(shell) or not os.access(shell, os.X_OK):
                return
            if os.path.basename(shell) in administrative:
                return

            real = os.path.realpath(shell)
            if real in seen_real_paths:
                return
            seen_real_paths.add(real)

            # O caminho real de `/bin/bash` já é `/usr/bin/bash`; registrar `real`
            # faz com que aliases e links simbólicos representem uma só opção.
            candidates.append(real)

        try:
            with open("/etc/shells", "r", encoding="utf-8") as file:
                for line in file:
                    shell = line.strip()
                    if shell and not shell.startswith("#"):
                        add_shell(shell)
        except OSError:
            pass

        for name in ("bash", "zsh", "fish", "dash", "ksh", "tcsh", "csh", "sh"):
            add_shell(shutil.which(name) or "")

        current = os.environ.get("SHELL") or ""
        if current and os.path.isfile(current):
            real_current = os.path.realpath(current)
            if real_current not in seen_real_paths:
                add_shell(current)
            else:
                candidates.remove(real_current) if real_current in candidates else None
                candidates.insert(0, real_current)

        # Aplicar novamente o shell atual sem perder o caminho real já listado.
        if current:
            real_current = os.path.realpath(current)
            if real_current in candidates:
                candidates.remove(real_current)
                candidates.insert(0, real_current)

        return candidates

    def _populate_shells(self) -> None:
        """Preenche o seletor sem disparar reinício durante a inicialização."""
        from PySide6.QtCore import QSettings

        shells = self._discover_shells()
        if not shells:
            shells = [shutil.which("bash") or "/bin/sh"]

        settings = QSettings("Octano", "Octano")
        saved = settings.value("terminal/shell", "")
        current = saved if saved in shells else (os.environ.get("SHELL") or "")

        self.shell_combo.blockSignals(True)
        self.shell_combo.clear()
        for shell in shells:
            self.shell_combo.addItem(os.path.basename(shell), shell)
        if current in shells:
            self.shell_combo.setCurrentIndex(shells.index(current))
        self.shell_combo.blockSignals(False)

    def _on_shell_selected(self, index: int) -> None:
        """Persiste o shell escolhido e reinicia o PTY imediatamente."""
        if index < 0:
            return
        from PySide6.QtCore import QSettings

        shell = self.shell_combo.itemData(index)
        if not shell:
            return
        QSettings("Octano", "Octano").setValue("terminal/shell", shell)
        self.start_shell()

    def _selected_shell(self) -> str:
        """Devolve o shell escolhido no combo ou o fallback do ambiente/sistema."""
        index = self.shell_combo.currentIndex()
        selected = self.shell_combo.itemData(index) if index >= 0 else None
        if selected:
            return str(selected)
        return os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"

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
        """Reinicia o shell ao abrir outro repositório."""
        self.start_shell()

    def start_shell(self) -> None:
        """Inicia o shell num PTY, com o diretório do repositório aberto."""
        if not _PTY_OK:
            return
        self._terminate()
        self._screen = AnsiScreen()
        cwd = self.state.repo_root or os.getcwd()
        shell = self._selected_shell()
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
        """Calcula linhas e colunas do terminal a partir do tamanho em pixels."""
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
        """Propaga o tamanho atual da tela para o PTY."""
        if self._master_fd is None or not _PTY_OK:
            return
        rows, cols = self._winsize_values()
        self._set_winsize(self._master_fd, rows, cols)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_winsize()

    @staticmethod
    def _preexec() -> None:  # pragma: no cover - roda no filho
        """Torna o PTY o terminal de controle do processo filho."""
        try:
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        except OSError:
            pass

    @staticmethod
    def _set_winsize(fd: int, rows: int, cols: int) -> None:
        """Ajusta o tamanho do PTY em linhas e colunas."""
        try:
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        except OSError:
            pass

    def _on_readable(self) -> None:
        """Lê a saída disponível do PTY e agenda a renderização."""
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
        """Agenda a renderização, agrupando várias leituras num só desenho."""
        if self._render_pending:
            return
        self._render_pending = True
        QTimer.singleShot(30, self._render)

    def _render(self) -> None:
        """Redesenha a saída a partir do modelo de tela, preservando as cores."""
        self._render_pending = False
        out = self.output
        out.blockSignals(True)
        out.setUpdatesEnabled(False)
        out.clear()
        cursor = out.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        first = True
        for line in self._screen.render_runs():
            if not first:
                cursor.insertText("\n")
            first = False
            for text, style in line:
                cursor.insertText(text, self._format_for(style))
        out.setUpdatesEnabled(True)
        out.blockSignals(False)
        out._rescan_links()
        sb = out.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _format_for(self, style) -> QTextCharFormat:
        """Devolve o formato Qt para o estilo, com cache."""
        fmt = self._fmt_cache.get(style)
        if fmt is not None:
            return fmt
        fg, bg, bold, italic, underline, inverse, dim = style
        fmt = QTextCharFormat()
        fgc = self._ansi_color(fg) if fg is not None else None
        bgc = self._ansi_color(bg) if bg is not None else None
        if inverse:
            fgc, bgc = (bgc or QColor(_TERM_BG)), (fgc or QColor(_TERM_FG))
        if dim and fgc is not None:
            fgc = QColor(int(fgc.red() * 0.6), int(fgc.green() * 0.6),
                         int(fgc.blue() * 0.6))
        if fgc is not None:
            fmt.setForeground(fgc)
        if bgc is not None:
            fmt.setBackground(bgc)
        if bold:
            fmt.setFontWeight(QFont.Weight.Bold)
        if italic:
            fmt.setFontItalic(True)
        if underline:
            fmt.setFontUnderline(True)
        self._fmt_cache[style] = fmt
        return fmt

    @staticmethod
    def _ansi_color(idx) -> QColor:
        """Traduz um índice ANSI (ou uma tupla RGB) em cor."""
        if isinstance(idx, tuple):
            return QColor(*idx)
        if idx < 16:
            return QColor(*_ANSI16[idx])
        if idx < 232:
            c = idx - 16
            return QColor(_CUBE[(c // 36) % 6], _CUBE[(c // 6) % 6], _CUBE[c % 6])
        v = 8 + (idx - 232) * 10
        return QColor(v, v, v)

    def _on_shell_exit(self) -> None:
        """Desativa a leitura e avisa que o shell terminou."""
        if self._notifier:
            self._notifier.setEnabled(False)
        self._screen.feed("\n[shell encerrado — use 'Reiniciar shell']\n")
        self._render()
        self._master_fd = None

    # -------------------------------------------------------------- entrada
    def _send_line(self) -> None:
        """Envia a linha digitada ao shell e registra no histórico."""
        if self._master_fd is None:
            return
        raw = self.input.text()
        if raw.strip():
            self._history.append(raw)
        self._hist_index = len(self._history)
        self._send_raw(raw + "\n")  # roda o comando exatamente como digitado
        self.input.clear()

    def _send_raw(self, data: str) -> None:
        """Escreve dados brutos no PTY."""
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
        comp.setCompletionPrefix(self.input.text())
        if comp.completionCount() == 1:
            self.input.setText(comp.currentCompletion())
            self.input.setCursorPosition(len(self.input.text()))
        elif comp.completionCount() > 1:
            comp.complete()

    def _history_nav(self, delta: int) -> None:
        """Navega pelo histórico de comandos com ↑/↓."""
        if not self._history:
            return
        self._hist_index = max(0, min(len(self._history), self._hist_index + delta))
        if self._hist_index < len(self._history):
            self.input.setText(self._history[self._hist_index])
        else:
            self.input.clear()

    def _clear(self) -> None:
        """Limpa a tela e o modelo."""
        self._screen = AnsiScreen()
        self.output.clear()

    # -------------------------------------------------------------- shutdown
    def _terminate(self) -> None:
        """Encerra o processo do shell e libera o PTY."""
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
        """Encerra o shell ao fechar o painel."""
        self._terminate()
