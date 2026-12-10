"""Guia do Git interno — explicações objetivas e comandos do dia a dia.

Conteúdo offline, pensado para quem não domina git: cada tópico diz o que
fazer, o comando correspondente e, quando faz sentido, **como reverter**.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QSplitter, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core.i18n import lang, translate_tree
from .theme import icon


# ---------------------------------------------------------------- conteúdo
def _topics() -> list[tuple[str, str, str]]:
    """Lista de (chave, título, html) no idioma atual."""
    return _topics_en() if lang() == "en" else _topics_pt()


def _topics_pt() -> list[tuple[str, str, str]]:
    """Lista de (chave, título, html)."""
    return [
        ("conceitos", "Conceitos básicos", """
<h2>Como o git organiza seu trabalho</h2>
<p>Pense em três áreas:</p>
<ul>
<li><b>Diretório de trabalho</b> — seus arquivos como estão agora no disco.</li>
<li><b>Área de preparação (stage/index)</b> — a "sacola" do próximo commit: o
que você marcou para ser salvo.</li>
<li><b>Histórico (commits)</b> — fotos salvas do projeto ao longo do tempo.</li>
</ul>
<p>O fluxo normal é: você edita arquivos → <b>adiciona ao stage</b> o que quer
salvar → <b>faz um commit</b> (tira a foto) → <b>envia (push)</b> para o
servidor (GitHub).</p>
<p>Um <b>branch</b> (ramo) é uma linha de trabalho independente. Você troca de
branch para trabalhar em coisas diferentes sem misturar.</p>
<p>O <b>remoto</b> (normalmente <code>origin</code>) é a cópia no servidor.
<code>push</code> envia para lá; <code>pull</code>/<code>fetch</code> trazem de
lá.</p>
<p class="tip">Dica: neste app, a aba <b>Alterações</b> mostra o stage e o
diretório de trabalho; a aba <b>Histórico</b> mostra os commits.</p>
"""),

        ("dia-a-dia", "Comandos do dia a dia", """
<h2>O essencial</h2>
<p><b>Ver o que mudou:</b></p>
<pre>git status        # resumo do que mudou
git diff          # o que mudou, linha a linha</pre>
<p><b>Salvar um trabalho (commit):</b></p>
<pre>git add arquivo.py      # marca um arquivo para o commit
git add .               # marca tudo que mudou
git commit -m "mensagem clara do que fez"</pre>
<p><b>Enviar e receber do servidor:</b></p>
<pre>git push          # envia seus commits para o GitHub
git fetch         # verifica novidades no servidor (sem mesclar)
git pull          # traz e mescla as novidades</pre>
<p><b>Ver o histórico:</b></p>
<pre>git log --oneline --graph   # lista enxuta dos commits</pre>
<p class="tip">No app você faz tudo isso pelos botões — os comandos aparecem na
aba <b>Registro</b> para você aprender o que foi executado.</p>
"""),

        ("branches", "Branches (ramos)", """
<h2>Trabalhando com branches</h2>
<pre>git branch                 # lista os branches
git switch nome            # troca para um branch existente
git switch -c novo-nome    # cria e já troca para um branch novo
git branch -d nome         # apaga um branch já mesclado</pre>
<p><b>Por que usar:</b> cada tarefa (uma correção, uma funcionalidade) em seu
próprio branch mantém o <code>main</code> estável. Quando termina, você
<b>mescla</b> (merge) de volta.</p>
<pre>git switch main
git merge minha-tarefa     # traz o trabalho de 'minha-tarefa' para 'main'</pre>
<p class="warn">Se a mesma parte de um arquivo mudou nos dois branches, o merge
para com um <b>conflito</b> — veja o tópico "Conflitos de merge".</p>
"""),

        ("desfazer", "Como desfazer coisas", """
<h2>Errou? Quase tudo tem volta</h2>
<p><b>Descartar mudanças de um arquivo</b> (volta ao último commit):</p>
<pre>git restore arquivo.py</pre>
<p class="warn">Isso apaga as edições não salvas desse arquivo. Não tem como
desfazer depois.</p>

<p><b>Tirar um arquivo do stage</b> (sem perder as edições):</p>
<pre>git restore --staged arquivo.py</pre>

<p><b>Corrigir o último commit</b> (mensagem ou arquivos esquecidos):</p>
<pre>git add arquivo-esquecido
git commit --amend</pre>

<p><b>Desfazer o último commit, mantendo as mudanças</b> no diretório:</p>
<pre>git reset --soft HEAD~1</pre>

<p><b>Desfazer o último commit e as mudanças</b> (apaga de verdade):</p>
<pre>git reset --hard HEAD~1</pre>
<p class="warn">O <code>--hard</code> descarta trabalho não commitado. Use com
cuidado.</p>

<p><b>Reverter um commit já publicado</b> (cria um commit que o anula — seguro
para trabalho compartilhado):</p>
<pre>git revert &lt;hash-do-commit&gt;</pre>

<p><b>Perdeu algo?</b> O git guarda um histórico de onde você esteve:</p>
<pre>git reflog        # ache o hash anterior e volte com git reset/checkout</pre>
<p class="tip">Enquanto não fez <code>push</code>, quase tudo é local e
reversível.</p>
"""),

        ("conflitos", "Conflitos de merge", """
<h2>O que é um conflito</h2>
<p>Acontece quando a <b>mesma parte</b> de um arquivo foi alterada de formas
diferentes nos dois lados que estão sendo juntados. O git não sabe qual manter,
então pede que <b>você</b> decida.</p>
<p>No arquivo, o git marca o trecho assim:</p>
<pre>&lt;&lt;&lt;&lt;&lt;&lt;&lt; HEAD
a sua versão (o que já estava no seu branch)
=======
a versão recebida (o que está entrando)
&gt;&gt;&gt;&gt;&gt;&gt;&gt; outro-branch</pre>

<h2>Resolvendo pelo app (recomendado)</h2>
<ol>
<li>Abra <b>Ações → Resolver conflitos…</b> (ou o botão no aviso).</li>
<li>Para cada trecho, clique em <b>Ficar com a sua</b>, <b>Ficar com a
recebida</b> ou <b>Juntar as duas</b>. O resultado é montado na hora.</li>
<li>Revise o <b>Resultado</b> (dá para editar à mão) e clique em
<b>Salvar e marcar resolvido</b>.</li>
<li>Repita para cada arquivo e depois faça o <b>commit</b> para concluir.</li>
</ol>

<h2>Resolvendo pelo terminal</h2>
<pre>git status                 # veja os arquivos em conflito
# edite cada arquivo, removendo os marcadores &lt;&lt;&lt; === &gt;&gt;&gt;
git add arquivo-resolvido
git commit                 # conclui o merge</pre>

<h2>Quero cancelar tudo</h2>
<pre>git merge --abort</pre>
<p>Devolve os arquivos ao estado de <b>antes</b> do merge. Seus commits
anteriores continuam intactos — só as mudanças que o merge tentou trazer (e que
ainda não viraram commit) são descartadas.</p>
"""),

        ("stash", "Guardar mudanças (stash)", """
<h2>Preciso trocar de tarefa sem commitar agora</h2>
<p>O <b>stash</b> guarda temporariamente suas mudanças e deixa o diretório
limpo:</p>
<pre>git stash            # guarda as mudanças atuais
git stash list       # vê o que está guardado
git stash pop        # devolve as mudanças guardadas (e remove da pilha)
git stash drop       # descarta um stash</pre>
<p class="tip">Útil para dar um <code>pull</code> ou trocar de branch no meio de
um trabalho inacabado.</p>
"""),

        ("remoto", "Remoto e GitHub", """
<h2>Conectar com o GitHub</h2>
<pre>git clone &lt;url&gt;                 # baixa um repositório existente
git remote -v                     # mostra os remotos configurados
git push -u origin meu-branch     # publica um branch novo pela 1ª vez</pre>
<p><b>Com o GitHub CLI (<code>gh</code>), já integrado neste app:</b></p>
<pre>gh auth login                     # autentica (ou use "Configurar token" no app)
gh pr create                      # abre um Pull Request
gh pr status                      # vê o andamento dos seus PRs</pre>
<p class="tip">Em <b>Conta → Configurar token do GitHub…</b> você conecta sua
conta sem usar o terminal.</p>
"""),

        ("glossario", "Glossário", """
<h2>Termos que aparecem o tempo todo</h2>
<ul>
<li><b>commit</b> — uma "foto" salva do projeto, com mensagem.</li>
<li><b>branch</b> — uma linha de trabalho paralela.</li>
<li><b>HEAD</b> — onde você está agora (normalmente o último commit do branch
atual).</li>
<li><b>stage / index</b> — o que está marcado para o próximo commit.</li>
<li><b>remoto / origin</b> — a cópia no servidor (GitHub).</li>
<li><b>merge</b> — juntar o trabalho de um branch em outro.</li>
<li><b>rebase</b> — reaplicar seus commits sobre outra base (histórico mais
linear).</li>
<li><b>pull</b> — <code>fetch</code> + <code>merge</code>: trazer e juntar.</li>
<li><b>conflito</b> — quando o git precisa que você escolha entre duas versões
da mesma parte do arquivo.</li>
<li><b>stash</b> — gaveta temporária para mudanças não commitadas.</li>
</ul>
"""),
    ]


def _topics_en() -> list[tuple[str, str, str]]:
    """List of (key, title, html) in English."""
    return [
        ("conceitos", "Basic concepts", """
<h2>How git organizes your work</h2>
<p>Think of three areas:</p>
<ul>
<li><b>Working directory</b> — your files as they are right now on disk.</li>
<li><b>Staging area (stage/index)</b> — the "bag" for the next commit: what you
marked to be saved.</li>
<li><b>History (commits)</b> — saved snapshots of the project over time.</li>
</ul>
<p>The normal flow is: you edit files → <b>add to the stage</b> what you want to
save → <b>make a commit</b> (take the snapshot) → <b>push</b> it to the server
(GitHub).</p>
<p>A <b>branch</b> is an independent line of work. You switch branches to work on
different things without mixing them.</p>
<p>The <b>remote</b> (usually <code>origin</code>) is the copy on the server.
<code>push</code> sends to it; <code>pull</code>/<code>fetch</code> bring from
it.</p>
<p class="tip">Tip: in this app, the <b>Changes</b> tab shows the stage and the
working directory; the <b>History</b> tab shows the commits.</p>
"""),

        ("dia-a-dia", "Everyday commands", """
<h2>The essentials</h2>
<p><b>See what changed:</b></p>
<pre>git status        # summary of what changed
git diff          # what changed, line by line</pre>
<p><b>Save your work (commit):</b></p>
<pre>git add file.py         # marks a file for the commit
git add .               # marks everything that changed
git commit -m "clear message about what you did"</pre>
<p><b>Send and receive from the server:</b></p>
<pre>git push          # sends your commits to GitHub
git fetch         # checks for news on the server (without merging)
git pull          # brings and merges the news</pre>
<p><b>See the history:</b></p>
<pre>git log --oneline --graph   # compact list of commits</pre>
<p class="tip">In the app you do all this with buttons — the commands show up in
the <b>Log</b> tab so you learn what was run.</p>
"""),

        ("branches", "Branches", """
<h2>Working with branches</h2>
<pre>git branch                 # lists branches
git switch name            # switches to an existing branch
git switch -c new-name     # creates and switches to a new branch
git branch -d name         # deletes a branch already merged</pre>
<p><b>Why use them:</b> keeping each task (a fix, a feature) on its own branch
keeps <code>main</code> stable. When you finish, you <b>merge</b> it back.</p>
<pre>git switch main
git merge my-task          # brings the work of 'my-task' into 'main'</pre>
<p class="warn">If the same part of a file changed on both branches, the merge
stops with a <b>conflict</b> — see the "Merge conflicts" topic.</p>
"""),

        ("desfazer", "How to undo things", """
<h2>Made a mistake? Almost everything can be undone</h2>
<p><b>Discard a file's changes</b> (back to the last commit):</p>
<pre>git restore file.py</pre>
<p class="warn">This erases unsaved edits to that file. There is no undo
afterwards.</p>

<p><b>Take a file off the stage</b> (without losing the edits):</p>
<pre>git restore --staged file.py</pre>

<p><b>Fix the last commit</b> (message or forgotten files):</p>
<pre>git add forgotten-file
git commit --amend</pre>

<p><b>Undo the last commit, keeping the changes</b> in the directory:</p>
<pre>git reset --soft HEAD~1</pre>

<p><b>Undo the last commit and the changes</b> (really deletes them):</p>
<pre>git reset --hard HEAD~1</pre>
<p class="warn"><code>--hard</code> discards uncommitted work. Use with
care.</p>

<p><b>Revert an already published commit</b> (creates a commit that cancels it —
safe for shared work):</p>
<pre>git revert &lt;commit-hash&gt;</pre>

<p><b>Lost something?</b> git keeps a history of where you have been:</p>
<pre>git reflog        # find the previous hash and go back with git reset/checkout</pre>
<p class="tip">As long as you have not done a <code>push</code>, almost everything
is local and reversible.</p>
"""),

        ("conflitos", "Merge conflicts", """
<h2>What a conflict is</h2>
<p>It happens when the <b>same part</b> of a file was changed in different ways
on the two sides being joined. git does not know which to keep, so it asks
<b>you</b> to decide.</p>
<p>In the file, git marks the section like this:</p>
<pre>&lt;&lt;&lt;&lt;&lt;&lt;&lt; HEAD
your version (what was already on your branch)
=======
the incoming version (what is coming in)
&gt;&gt;&gt;&gt;&gt;&gt;&gt; other-branch</pre>

<h2>Resolving in the app (recommended)</h2>
<ol>
<li>Open <b>Actions → Resolve conflicts…</b> (or the button on the warning).</li>
<li>For each section, click <b>Keep mine</b>, <b>Keep incoming</b> or <b>Merge
both</b>. The result is assembled right away.</li>
<li>Review the <b>Result</b> (you can edit it by hand) and click <b>Save and
mark resolved</b>.</li>
<li>Repeat for each file and then make the <b>commit</b> to finish.</li>
</ol>

<h2>Resolving in the terminal</h2>
<pre>git status                 # see the files in conflict
# edit each file, removing the markers &lt;&lt;&lt; === &gt;&gt;&gt;
git add resolved-file
git commit                 # finishes the merge</pre>

<h2>I want to cancel everything</h2>
<pre>git merge --abort</pre>
<p>Returns the files to the state <b>before</b> the merge. Your earlier commits
stay intact — only the changes the merge tried to bring in (and not yet
committed) are discarded.</p>
"""),

        ("stash", "Shelve changes (stash)", """
<h2>I need to switch tasks without committing now</h2>
<p>The <b>stash</b> temporarily shelves your changes and leaves the directory
clean:</p>
<pre>git stash            # shelves the current changes
git stash list       # shows what is shelved
git stash pop        # brings back the shelved changes (and removes from the stack)
git stash drop       # discards a stash</pre>
<p class="tip">Useful for doing a <code>pull</code> or switching branches in the
middle of unfinished work.</p>
"""),

        ("remoto", "Remote and GitHub", """
<h2>Connecting with GitHub</h2>
<pre>git clone &lt;url&gt;                 # downloads an existing repository
git remote -v                     # shows the configured remotes
git push -u origin my-branch      # publishes a new branch for the 1st time</pre>
<p><b>With the GitHub CLI (<code>gh</code>), already integrated in this app:</b></p>
<pre>gh auth login                     # authenticates (or use "Configure token" in the app)
gh pr create                      # opens a Pull Request
gh pr status                      # sees the progress of your PRs</pre>
<p class="tip">In <b>Account → Configure GitHub token…</b> you connect your
account without using the terminal.</p>
"""),

        ("glossario", "Glossary", """
<h2>Terms that show up all the time</h2>
<ul>
<li><b>commit</b> — a saved "snapshot" of the project, with a message.</li>
<li><b>branch</b> — a parallel line of work.</li>
<li><b>HEAD</b> — where you are now (usually the last commit of the current
branch).</li>
<li><b>stage / index</b> — what is marked for the next commit.</li>
<li><b>remote / origin</b> — the copy on the server (GitHub).</li>
<li><b>merge</b> — joining the work of one branch into another.</li>
<li><b>rebase</b> — reapplying your commits onto another base (more linear
history).</li>
<li><b>pull</b> — <code>fetch</code> + <code>merge</code>: bring and join.</li>
<li><b>conflict</b> — when git needs you to choose between two versions of the
same part of the file.</li>
<li><b>stash</b> — a temporary drawer for uncommitted changes.</li>
</ul>
"""),
    ]


_CSS = """
h2 { margin-top: 2px; }
pre { background: rgba(127,127,127,0.14); padding: 8px 10px; border-radius: 6px; }
code { background: rgba(127,127,127,0.14); padding: 1px 4px; border-radius: 4px; }
p.tip { border-left: 3px solid #3daee9; padding-left: 8px; }
p.warn { border-left: 3px solid #e6a23c; padding-left: 8px; }
"""


class GitGuideDialog(QDialog):
    def __init__(self, state=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Guia do Git")
        self.resize(900, 640)
        self._all = _topics()
        self._build()
        translate_tree(self)   # traduz o chrome (título, intro, busca)
        self._fill_list()
        if self.topics.count():
            self.topics.setCurrentRow(0)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        intro = QLabel("Guia rápido e objetivo. Procure por um assunto ou "
                       "escolha um tópico à esquerda.")
        intro.setWordWrap(True)
        root.addWidget(intro)

        split = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(split, 1)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar no guia…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._fill_list)
        lv.addWidget(self.search)
        self.topics = QListWidget()
        self.topics.currentItemChanged.connect(self._show)
        lv.addWidget(self.topics, 1)
        left.setMinimumSize(0, 0)
        split.addWidget(left)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.document().setDefaultStyleSheet(_CSS)
        self.view.setMinimumSize(0, 0)
        split.addWidget(self.view)
        split.setChildrenCollapsible(False)
        split.setSizes([250, 650])

    def _fill_list(self, _q: str = "") -> None:
        q = self.search.text().strip().lower()
        self.topics.blockSignals(True)
        self.topics.clear()
        for key, title, html in self._all:
            if q and q not in title.lower() and q not in html.lower():
                continue
            it = QListWidgetItem(icon("text-x-generic", "help-contents"), title)
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.topics.addItem(it)
        self.topics.blockSignals(False)
        if self.topics.count():
            self.topics.setCurrentRow(0)
        else:
            self.view.clear()

    def _show(self, cur: Optional[QListWidgetItem], _prev=None) -> None:
        if cur is None:
            return
        key = cur.data(Qt.ItemDataRole.UserRole)
        for k, _title, html in self._all:
            if k == key:
                self.view.setHtml(html)
                return

    def show_topic(self, key: str) -> None:
        """Seleciona um tópico pela chave (ex.: 'conflitos')."""
        self.search.clear()
        for i in range(self.topics.count()):
            if self.topics.item(i).data(Qt.ItemDataRole.UserRole) == key:
                self.topics.setCurrentRow(i)
                return
