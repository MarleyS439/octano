"""Internacionalização leve (pt-BR ⇄ en) baseada no idioma do sistema.

O código-fonte está em português; quando o sistema está em inglês, traduzimos:
* a árvore de widgets (menus, botões, rótulos, abas, cabeçalhos…) de uma vez;
* e os textos dinâmicos, via :func:`t`.

Para quem usa o sistema em português nada muda (`t` devolve a própria string).
Defina `GITGH_LANG=en` ou `pt` para forçar um idioma (útil em testes).
"""
from __future__ import annotations

import os

from PySide6.QtCore import QLocale

_LANG: str | None = None


def lang() -> str:
    """Devolve o idioma ativo (`pt` ou `en`), detectado uma única vez."""
    global _LANG
    if _LANG is None:
        forced = os.environ.get("GITGH_LANG", "").strip().lower()
        if forced in ("pt", "en"):
            _LANG = forced
        else:
            name = QLocale.system().name()  # ex.: "pt_BR", "en_US"
            _LANG = "pt" if name.lower().startswith("pt") else "en"
    return _LANG


def t(text: str) -> str:
    """Traduz `text` (fonte em pt) para o idioma atual."""
    if lang() == "pt" or not text:
        return text
    return _EN.get(text, text)


# ---------------------------------------------------------------- catálogo
_EN: dict[str, str] = {
    # app / janela
    "Nenhum repositório aberto": "No repository open",
    # abas
    "Visão geral": "Overview", "Alterações": "Changes", "Histórico": "History",
    "Ramos": "Branches", "Terminal": "Terminal", "Registro": "Log",
    # menus
    "&Repositório": "&Repository", "Abrir…": "Open…", "Abrir": "Open",
    "Clonar…": "Clone…", "Inicializar aqui…": "Initialize here…",
    "Meus repositórios (GitHub)…": "My repositories (GitHub)…",
    "Meus repositórios": "My repositories",
    "Ver todos os seus repositórios do GitHub e clonar (Ctrl+Shift+R)":
        "See all your GitHub repositories and clone (Ctrl+Shift+R)",
    "Recentes": "Recent", "  Recentes: ": "  Recent: ", "Sair": "Quit",
    "&Ações": "&Actions", "Resolver conflitos…": "Resolve conflicts…",
    "&Conta": "&Account", "Configurar token do GitHub…": "Configure GitHub token…",
    "Configurar identidade (nome/e-mail)…": "Configure identity (name/email)…",
    "&Ver": "&View", "&Notificações": "&Notifications",
    "Ativar notificações": "Enable notifications",
    "Avisar sobre pushes nos meus repositórios": "Notify about pushes to my repositories",
    "Avisar sobre workflows (repositório atual)": "Notify about workflows (current repository)",
    "Verificar agora": "Check now", "A&juda": "&Help", "Guia do Git…": "Git guide…",
    "Sobre": "About", "(vazio)": "(empty)", "(empty)": "(empty)",
    "Versão": "Version", "Desenvolvedor": "Developer",
    "Repositório": "Repository", "Licença": "License",
    # toolbar
    "Abrir repositório (Ctrl+O)": "Open repository (Ctrl+O)",
    "Buscar do remoto — git fetch (Ctrl+Shift+F)": "Fetch from remote — git fetch (Ctrl+Shift+F)",
    "Atualizar — git pull (Ctrl+Shift+L)": "Update — git pull (Ctrl+Shift+L)",
    "Enviar — git push (Ctrl+Shift+P)": "Send — git push (Ctrl+Shift+P)",
    "Atualizar": "Refresh", "Atualizar tudo (F5)": "Refresh everything (F5)",
    "Ajuda": "Help",
    # banner de conflito
    "Resolver conflitos": "Resolve conflicts", "Abortar merge": "Abort merge",
    "Dispensar": "Dismiss", "Continuar resolvendo": "Keep resolving",
    # clonar / identidade
    "Clonar repositório": "Clone repository", "Escolher pasta…": "Choose folder…",
    "URL:": "URL:", "Destino (pasta pai):": "Destination (parent folder):",
    "Pasta de destino": "Destination folder",
    "https://github.com/usuario/repo.git  ou  gh:usuario/repo":
        "https://github.com/user/repo.git  or  gh:user/repo",
    "Configurar identidade": "Configure identity",
    # status panel
    "Commit": "Commit", "Preparar": "Stage", "Preparar tudo": "Stage all",
    "Remover do índice": "Unstage", "Remover tudo": "Unstage all",
    "Descartar": "Discard", "Mensagem de commit:": "Commit message:",
    "Resumo na primeira linha; corpo opcional após uma linha em branco.":
        "Summary on the first line; optional body after a blank line.",
    "Emendar (--amend)": "Amend (--amend)", "Sign-off": "Sign-off",
    "Sem hooks": "No hooks", "⚠ Resolver conflitos…": "⚠ Resolve conflicts…",
    # diff view
    "Arquivo:": "File:", "Hunk:": "Hunk:", "Contexto:": "Context:",
    "Aplicar ao índice": "Apply to index",
    "Linhas de contexto ao redor de cada mudança (-U)":
        "Context lines around each change (-U)",
    "Ignorar espaços": "Ignore whitespace",
    "Ignorar linhas em branco": "Ignore blank lines",
    "Diff por palavra": "Word diff", "Quebrar linha": "Wrap lines",
    "Unificado": "Unified", "<i>arquivo binário</i>": "<i>binary file</i>",
    # menus (dica automática sem o &)
    "Repositório": "Repository", "Ações": "Actions",
    "Notificações": "Notifications", "Conta": "Account", "Ver": "View",
    # terminal
    "ex.: status  (vira “git status”) — ou qualquer comando do shell":
        "e.g.: status  (becomes “git status”) — or any shell command",
    # history panel
    "Empilhar": "Stack", "Lado a lado": "Side by side",
    "Alternar disposição: lista acima/abaixo ou lado a lado":
        "Toggle layout: list above/below or side by side",
    "Filtrar por mensagem, autor ou hash…": "Filter by message, author or hash…",
    "Todas as branches": "All branches",
    "Hash": "Hash", "Mensagem": "Message", "Autor": "Author", "Data": "Date",
    # branch panel
    "Ações rápidas": "Quick actions", "Nova branch…": "New branch…",
    "Novo stash…": "New stash…", "Checkout": "Checkout", "Merge…": "Merge…",
    "Fechar": "Close", "Abrir no navegador": "Open in browser", "Estado:": "State:",
    # gh panel
    "Novo PR…": "New PR…", "Nova issue…": "New issue…",
    "Fechar/Reabrir": "Close/Reopen", "Ver log": "View log",
    "Ver falha": "View failure",
    "Mostra o log apenas dos passos que falharam":
        "Shows the log of failed steps only",
    "Reexecutar": "Re-run", "Cancelar execução": "Cancel run",
    # Barra de "próximo passo" (fluxo de desenvolvimento)
    "Sugerir próximos passos": "Suggest next steps",
    "Fluxo de desenvolvimento…": "Development flow…",
    "Entender o fluxo recomendado": "Understand the recommended flow",
    "Dispensar sugestão": "Dismiss suggestion",
    "arquivo(s) com alterações.": "file(s) with changes.",
    "Revisar e commitar": "Review and commit",
    "commit(s) ainda não enviados.": "commit(s) not pushed yet.",
    # Visão "O que será enviado"
    "Ver e enviar": "Review and push",
    "O que será enviado": "What will be pushed",
    "Enviar agora (push)": "Push now",
    "Nada a enviar: tudo já está no remoto.":
        "Nothing to push: everything is already on the remote.",
    "commit(s) serão enviados": "commit(s) will be pushed",
    "Selecione um commit para ver as alterações.":
        "Select a commit to see the changes.",
    "execução(ões) ativa(s)": "active run(s)",
    # Bandeja do sistema
    "Minimizar para a bandeja ao fechar": "Minimize to tray on close",
    "Octano continua na bandeja": "Octano is still in the tray",
    "A janela foi fechada, mas o Octano segue rodando aqui "
    "para as notificações. Use o ícone da bandeja para abrir "
    "ou sair.":
        "The window was closed, but Octano keeps running here for "
        "notifications. Use the tray icon to open it or quit.",
    # Sincronização multi-repo (sync sob demanda)
    "Atualizar repositórios": "Update repositories",
    "Atualizar repositórios agora": "Update repositories now",
    "Faz fetch nos repositórios monitorados e resume o que há de novo para trazer.":
        "Fetches the watched repositories and summarizes what's new to pull.",
    "Repositórios monitorados…": "Watched repositories…",
    "Repositórios monitorados": "Watched repositories",
    "Escolha quais repositórios o Octano acompanha para avisar sobre novidades para trazer (fetch).":
        "Choose which repositories Octano tracks to notify about updates to pull (fetch).",
    "Sincronizar repositórios": "Sync repositories",
    "Nenhum repositório monitorado. Marque em Notificações › "
    "Repositórios monitorados…":
        "No repository is being watched. Set them in Notifications › "
        "Watched repositories…",
    "Sincronizando repositórios monitorados…": "Syncing watched repositories…",
    "Repositórios sincronizados": "Repositories synced",
    "Tudo atualizado — nada novo para trazer.":
        "All up to date — nothing new to pull.",
    "Novidades para trazer": "Updates to pull",
    "repo(s) com novidades:": "repo(s) with updates:",
    "Marque os repositórios cujas atualizações o Octano deve acompanhar. "
    "Em 'Atualizar' na bandeja, ele faz fetch nos marcados e resume o que "
    "há de novo para trazer.":
        "Check the repositories whose updates Octano should track. On 'Update' "
        "in the tray, it fetches the checked ones and summarizes what's new to "
        "pull.",
    "Nenhum repositório conhecido ainda. Abra um repositório para ele "
    "aparecer aqui.":
        "No known repository yet. Open a repository for it to show up here.",
    "Pasta não encontrada no disco.": "Folder not found on disk.",
    "Já existe um PR aberto para esta branch.":
        "There is already an open PR for this branch.",
    "Ver PR": "View PR",
    # Sync periódico
    "Sincronizar repositórios automaticamente":
        "Sync repositories automatically",
    "Intervalo do sync": "Sync interval",
    "Sincronização automática ativada (a cada {n} min).":
        "Automatic sync enabled (every {n} min).",
    "Sincronização automática desativada.": "Automatic sync disabled.",
    "Intervalo do sync: {n} min.": "Sync interval: {n} min.",
    # Logout / limpeza de credenciais
    "Sair / limpar credenciais…": "Sign out / clear credentials…",
    "Sair / limpar credenciais": "Sign out / clear credentials",
    "Escolha o que remover. Isso não apaga seus repositórios — "
    "apenas desconecta do GitHub e/ou limpa a identidade do git.":
        "Choose what to remove. This does not delete your repositories — it "
        "only signs out of GitHub and/or clears the git identity.",
    "Sair do GitHub (gh auth logout)": "Sign out of GitHub (gh auth logout)",
    "Limpar identidade global (nome e e-mail)":
        "Clear global identity (name and email)",
    "Limpar identidade deste repositório": "Clear this repository's identity",
    "Credenciais/identidade removidas.": "Credentials/identity removed.",
    "Saindo e limpando…": "Signing out and clearing…",
    "Enviar (push)": "Push",
    "commit(s) novo(s) no remoto.": "new commit(s) on the remote.",
    "Atualizar (pull)": "Update (pull)",
    # Pull com oferta de stash
    "Verificando alterações…": "Checking changes…",
    "Atualizar com alterações locais": "Update with local changes",
    "Você tem alterações não salvas.": "You have unsaved changes.",
    "Um pull pode falhar ou gerar conflitos. Deseja guardar suas "
    "alterações no stash antes e restaurá-las logo depois?":
        "A pull may fail or cause conflicts. Do you want to stash your "
        "changes first and restore them right after?",
    "Guardar no stash e atualizar": "Stash and update",
    "Atualizar assim mesmo": "Update anyway",
    "Cancelar": "Cancel",
    "Atualizado e alterações restauradas do stash.":
        "Updated and changes restored from the stash.",
    "Stash reaplicado com conflitos": "Stash reapplied with conflicts",
    "O pull foi concluído, mas ao restaurar o stash houve "
    "conflitos. Resolva-os na aba Alterações; o stash foi "
    "mantido por segurança.":
        "The pull completed, but restoring the stash caused conflicts. "
        "Resolve them in the Changes tab; the stash was kept for safety.",
    "Esta branch ainda não foi publicada.": "This branch hasn't been published yet.",
    "Publicar (push -u)": "Publish (push -u)",
    "Push enviado. Um workflow pode ter sido disparado.":
        "Push sent. A workflow may have been triggered.",
    "Ver Workflows": "View Workflows",
    "Branch publicada. Abrir um Pull Request?":
        "Branch published. Open a Pull Request?",
    "Abrir PR": "Open PR",
    "Status de autenticação atual:": "Current authentication status:",
    "Autenticar": "Authenticate", "Sair (logout)": "Sign out (logout)",
    "Atualizar status": "Refresh status", "Novo Pull Request": "New Pull Request",
    "Nova Issue": "New Issue", "Commits:": "Commits:",
    "rótulos separados por vírgula (opcional)": "comma-separated labels (optional)",
    # log panel
    "Filtrar por comando…": "Filter by command…", "Apenas falhas": "Only failures",
    "Exportar…": "Export…", "Abrir log da sessão": "Open session log",
    "Limpar": "Clear", "Hora": "Time", "Saída": "Exit", "Comando": "Command",
    "Diretório": "Directory",
    # token dialog
    "Configurar token do GitHub": "Configure GitHub token", "Host:": "Host:",
    "Token:": "Token:", "ghp_… ou github_pat_…": "ghp_… or github_pat_…",
    "Mostrar": "Show",
    "O GitHub CLI (gh) não está instalado.\n"
    "Instale a partir de https://cli.github.com":
        "The GitHub CLI (gh) is not installed.\n"
        "Install it from https://cli.github.com",
    "Cole um <b>Personal Access Token</b> do GitHub. Ele é enviado ao "
    "<code>gh</code> pela entrada padrão (não aparece em histórico/log).<br>"
    "Crie um em <a href='https://github.com/settings/tokens'>"
    "github.com/settings/tokens</a> "
    "(escopos recomendados: <code>repo</code>, <code>read:org</code>, "
    "<code>workflow</code>, <code>gist</code>).":
        "Paste a GitHub <b>Personal Access Token</b>. It is sent to "
        "<code>gh</code> through standard input (it does not appear in history/log).<br>"
        "Create one at <a href='https://github.com/settings/tokens'>"
        "github.com/settings/tokens</a> "
        "(recommended scopes: <code>repo</code>, <code>read:org</code>, "
        "<code>workflow</code>, <code>gist</code>).",
    "Configurar o git para usar o gh como credential helper (setup-git)":
        "Configure git to use gh as the credential helper (setup-git)",
    "Consultando…": "Querying…", "Token": "Token",
    "Informe o token.": "Enter the token.",
    "Autenticado no GitHub com sucesso.": "Successfully authenticated on GitHub.",
    "Falha na autenticação": "Authentication failed",
    "Autenticando no GitHub…": "Authenticating on GitHub…",
    "Logout": "Logout",
    "Encerrar a sessão do gh em": "End the gh session on",
    # repo browser
    "Meus repositórios (GitHub)": "My repositories (GitHub)",
    "Repositórios da sua conta do GitHub.": "Repositories in your GitHub account.",
    "Filtrar por nome ou descrição…": "Filter by name or description…",
    "Recarregar": "Reload", "Repositório": "Repository", "Visibilidade": "Visibility",
    "Linguagem": "Language", "Último push": "Last push", "Clonar…": "Clone…",
    "O GitHub CLI (gh) não está instalado.": "The GitHub CLI (gh) is not installed.",
    "Carregando repositórios…": "Loading repositories…",
    "Listando repositórios…": "Listing repositories…",
    "Nenhum repositório encontrado (verifique a autenticação "
    "em Conta → Configurar token do GitHub…).":
        "No repositories found (check authentication "
        "in Account → Configure GitHub token…).",
    "repositório(s) na sua conta. Dê um duplo clique ou use “Clonar…”.":
        "repository(ies) in your account. Double-click or use “Clone…”.",
    "privado": "private", "público": "public", "fork": "fork",
    "(sem descrição)": "(no description)",
    "Escolha a pasta onde clonar": "Choose the folder to clone into",
    "Clonar": "Clone", "Falha ao clonar": "Failed to clone",
    "A pasta de destino já existe:": "The destination folder already exists:",
    "Clonado em": "Cloned into", "Clonando": "Cloning",
    # conflito — estáticos
    "Resolver conflitos de merge": "Resolve merge conflicts",
    " Como resolver": " How to resolve",
    "Abrir o Guia do Git no tópico de conflitos": "Open the Git guide at the conflicts topic",
    " Anterior": " Previous", " Próximo": " Next",
    "Ir para o conflito anterior": "Go to the previous conflict",
    "Ir para o próximo conflito": "Go to the next conflict",
    " Modo foco": " Focus mode",
    "Mostrar um conflito por vez, grande, navegando com ◀ ▶":
        "Show one conflict at a time, large, navigating with ◀ ▶",
    "Em todos os trechos:": "In all sections:",
    "Ficar com a minha": "Keep mine", "Ficar com a recebida": "Keep incoming",
    "Usar a sua versão (a que já estava no branch) em todos os trechos":
        "Use your version (the one already on the branch) in all sections",
    "Usar a versão recebida (a que está entrando) em todos os trechos":
        "Use the incoming version (the one coming in) in all sections",
    "Arquivos em conflito:": "Conflicting files:",
    "Blocos de conflito — escolha uma versão em cada um:":
        "Conflict blocks — choose a version in each:",
    "📄 Prévia do resultado — é assim que o arquivo vai ficar "
    "(pode editar para o ajuste final):":
        "📄 Result preview — this is how the file will look "
        "(editable for the final touch):",
    "Salvar e marcar resolvido": "Save and mark resolved",
    "Juntar as duas": "Merge both",
    "Juntar (recebida primeiro)": "Merge (incoming first)",
    "Usar a original": "Use the original",
    "Mantém a sua versão deste trecho.": "Keeps your version of this section.",
    "Mantém a versão que está entrando.": "Keeps the incoming version.",
    "Mantém as duas, a sua primeiro e a recebida em seguida.":
        "Keeps both, yours first then the incoming one.",
    "Mantém as duas, a recebida primeiro e a sua em seguida.":
        "Keeps both, the incoming one first then yours.",
    "Descarta as duas mudanças e volta ao texto original.":
        "Discards both changes and returns to the original text.",
    "A sua versão": "Your version", "A versão recebida": "The incoming version",
    "Versão original": "Original version",
    "o que já estava no seu branch": "what was already on your branch",
    "o que está sendo trazido pelo merge": "what the merge is bringing in",
    "como era antes das duas mudanças": "how it was before both changes",
    "entrando": "incoming", "pendente": "pending", "resolvido": "resolved",
    "a sua": "yours", "a recebida": "incoming", "as duas": "both",
    "a original": "the original",
    # conflito — dinâmicos
    "Conflito": "Conflict",
    "Nenhum conflito pendente.": "No pending conflicts.",
    "Você pode concluir o merge com um commit.": "You can finish the merge with a commit.",
    "arquivo(s) em conflito.": "file(s) in conflict.",
    "Selecione um arquivo e resolva cada bloco.": "Select a file and resolve each block.",
    "Sem blocos de conflito": "No conflict blocks",
    "resolvidos": "resolved", "pendente(s)": "pending", "resolvido:": "resolved:",
    "resolvido e preparado.": "resolved and staged.",
    "Marcadores restantes": "Remaining markers",
    "O resultado ainda contém marcadores de conflito (<<<<<<< / >>>>>>>).\n"
    "Isso normalmente significa que há blocos sem escolha. Salvar mesmo assim?":
        "The result still contains conflict markers (<<<<<<< / >>>>>>>).\n"
        "That usually means some blocks have no choice. Save anyway?",
    "Sem marcadores de conflito neste arquivo "
    "(talvez já resolvido manualmente). Você pode salvar assim mesmo.":
        "No conflict markers in this file "
        "(perhaps already resolved manually). You can save it anyway.",
    "Cancelar este merge e voltar ao estado anterior?":
        "Cancel this merge and return to the previous state?",
    "O que acontece:\n"
    "• Os arquivos voltam exatamente como estavam ANTES de iniciar o merge.\n"
    "• Seus commits e seu histórico são preservados — nada deles é perdido.\n"
    "• Apenas as mudanças que este merge tentava trazer (e que ainda não "
    "viraram commit) são descartadas.\n\n"
    "Depois, se quiser, você pode tentar o merge de novo.":
        "What happens:\n"
        "• Files go back exactly as they were BEFORE the merge started.\n"
        "• Your commits and history are preserved — none of them is lost.\n"
        "• Only the changes this merge was trying to bring in (and not yet "
        "committed) are discarded.\n\n"
        "Afterwards, if you want, you can try the merge again.",
    "Procurando conflitos…": "Looking for conflicts…",
    "Lendo arquivo…": "Reading file…", "Salvando resolução…": "Saving resolution…",
    "Abortando merge…": "Aborting merge…", "Merge abortado.": "Merge aborted.",
    "Abortar": "Abort",
    # guia — chrome
    "Guia do Git": "Git guide",
    "Guia rápido e objetivo. Procure por um assunto ou escolha um tópico à esquerda.":
        "Quick, to-the-point guide. Search for a topic or pick one on the left.",
    "Buscar no guia…": "Search the guide…",
    # notificações (dinâmicas, via t)
    "Novo push": "New push", "Workflow iniciado": "Workflow started",
    "recebeu um push.": "received a push.", "concluído": "completed",
    "Novos commits": "New commits", "Abrir janela": "Open window",
    "Trocar de branch": "Switch branch",
    "(sem ramos locais)": "(no local branches)",
    "Gerenciar ramos…": "Manage branches…",
    "Trocando de branch…": "Switching branch…",
    "Avisar sobre novos commits (repositórios recentes)":
        "Notify about new commits (recent repositories)",
    "Notificações desativadas.": "Notifications disabled.",
    "Notificações ativadas: avisaremos sobre pushes nos seus "
    "repositórios e execuções de workflow (verificação a cada {n} min).":
        "Notifications on: we'll warn you about pushes to your "
        "repositories and workflow runs (checking every {n} min).",
    # janela principal — dinâmicos
    "Clone concluído.": "Clone finished.",
    "Pasta para inicializar": "Folder to initialize",
    "Inicializando repositório…": "Initializing repository…",
    "Inicializando…": "Initializing…",
    "Não é um repositório": "Not a repository",
    "não é um repositório git.": "is not a git repository.",
    "Deseja inicializar um aqui?": "Do you want to initialize one here?",
    "alteração(ões)": "change(s)",
    "Merge com conflitos:": "Merge with conflicts:",
    "arquivo(s) a resolver antes de concluir.": "file(s) to resolve before finishing.",
    "conflito(s) a resolver": "conflict(s) to resolve",
    "Abortar o merge e voltar ao estado anterior? As alterações do merge "
    "serão perdidas.":
        "Abort the merge and return to the previous state? The merge changes "
        "will be lost.",
    "Sem repositório": "No repository",
    "Abra um repositório primeiro.": "Open a repository first.",
    "Fetch concluído.": "Fetch finished.", "Buscando…": "Fetching…",
    "Pull concluído.": "Pull finished.", "Atualizando…": "Updating…",
    "Pull --rebase concluído.": "Pull --rebase finished.",
    "Push enviado.": "Push sent.", "Enviando…": "Sending…",
    "Aplicar globalmente (todos os repositórios)": "Apply globally (all repositories)",
    "Nome:": "Name:", "E-mail:": "E-mail:",
    "Identidade atualizada.": "Identity updated.",
    "Salvando identidade…": "Saving identity…",
    "Lendo configuração…": "Reading configuration…",
    "Ajuda sobre:": "Help about:", "— selecionar —": "— select —",
    "Abrir no editor": "Open in editor",
    "Abrir o repositório atual em um editor de código":
        "Open the current repository in a code editor",
    "Nenhum editor de código foi encontrado no sistema":
        "No code editor was found on the system",
    "Nenhum editor encontrado": "No editor found",
    "Abrindo no": "Opening in",
    "Não foi possível abrir o editor": "Could not open the editor",
    "Outro aplicativo…": "Other application…",
    "Escolher aplicativo": "Choose application",
    "ex.: code, subl, /usr/bin/gedit ou um arquivo .desktop":
        "e.g.: code, subl, /usr/bin/gedit or a .desktop file",
    "Procurar…": "Browse…",
    "Comando, executável ou .desktop:": "Command, executable or .desktop:",
    "Adicionar ao menu (lembrar deste aplicativo)":
        "Add to the menu (remember this application)",
    "Selecionar aplicativo": "Select application",
    "Aplicativos (*.desktop);;Todos os arquivos (*)":
        "Applications (*.desktop);;All files (*)",
    "Aplicativo inválido ou não encontrado.": "Invalid or not found application.",
    "<h3>Octano</h3>"
    "<p>Aplicativo PySide6 para KDE Plasma: gerenciamento completo de "
    "git e GitHub CLI, com diffs finos, histórico, ramos, terminal "
    "interativo e registro de comandos.</p>":
        "<h3>Octano</h3>"
        "<p>PySide6 application for KDE Plasma: full management of "
        "git and the GitHub CLI, with fine-grained diffs, history, branches, "
        "an interactive terminal and a command log.</p>",
}


def translate_tree(root) -> None:
    """Traduz, uma vez, os textos estáticos de `root` e seus filhos."""
    if lang() == "pt":
        return
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (
        QAbstractButton, QGroupBox, QLabel, QLineEdit, QMenu, QTabWidget,
        QTableWidget, QTreeWidget, QWidget,
    )

    def put(getter, setter):
        cur = getter()
        new = t(cur)
        if new != cur:
            setter(new)

    if hasattr(root, "windowTitle"):
        put(root.windowTitle, root.setWindowTitle)

    for w in root.findChildren(QWidget):
        put(w.toolTip, w.setToolTip)
        if isinstance(w, QAbstractButton) or isinstance(w, QLabel):
            put(w.text, w.setText)
        if isinstance(w, QGroupBox):
            put(w.title, w.setTitle)
        if isinstance(w, QLineEdit):
            put(w.placeholderText, w.setPlaceholderText)
        if isinstance(w, QTabWidget):
            for i in range(w.count()):
                nt = t(w.tabText(i))
                if nt != w.tabText(i):
                    w.setTabText(i, nt)
                tt = t(w.tabToolTip(i))
                if tt != w.tabToolTip(i):
                    w.setTabToolTip(i, tt)
        if isinstance(w, (QTableWidget, QTreeWidget)):
            hdr = (w.horizontalHeaderItem if isinstance(w, QTableWidget)
                   else None)
            cols = w.columnCount()
            if isinstance(w, QTableWidget):
                for c in range(cols):
                    it = hdr(c)
                    if it is not None:
                        it.setText(t(it.text()))
            else:
                hi = w.headerItem()
                if hi is not None:
                    for c in range(cols):
                        hi.setText(c, t(hi.text(c)))

    for a in root.findChildren(QAction):
        put(a.text, a.setText)
        put(a.toolTip, a.setToolTip)
    for m in root.findChildren(QMenu):
        put(m.title, m.setTitle)
