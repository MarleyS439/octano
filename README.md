<div align="center">
  <img src="gitgh/assets/app-icon.svg" width="96" height="96" alt="Octano icon" />
  <h1>Octano</h1>
  <p><strong>Gerenciador completo de Git e GitHub CLI para KDE Plasma</strong></p>
  <p>
    <a href="https://github.com/MarleyS439/octano/actions/workflows/ci.yml"><img src="https://github.com/MarleyS439/octano/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <a href="https://github.com/MarleyS439/octano/releases/latest"><img src="https://img.shields.io/github/v/release/MarleyS439/octano" alt="Latest release" /></a>
    <img src="https://img.shields.io/badge/Desktop-KDE%20Plasma%206-1D99F3.svg" alt="KDE Plasma 6" />
    <img src="https://img.shields.io/badge/PySide6-6.6%2B-41CD52.svg" alt="PySide6 6.6+" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-lightgrey.svg" alt="License: MIT" /></a>
  </p>
  <p>
    <a href="https://marleys439.github.io/octano/"><strong>Website</strong></a> ·
    <a href="https://github.com/MarleyS439/octano/releases/latest"><strong>Download</strong></a> ·
    <a href="https://marleys439.github.io/">Mais apps</a>
  </p>
</div>

---

**Octano** é um aplicativo desktop nativo para **KDE Plasma** (**Python / PySide6 / Qt 6 / Breeze**) que gerencia repositórios **git** e o **GitHub CLI (`gh`)** sem caixa-preta: cada botão executa o comando real do `git` ou `gh` como o seu usuário, com registro completo de saída, código de retorno e duração.

A interface segue o idioma do sistema (**português do Brasil** e **inglês**; force com `GITGH_LANG=pt` ou `GITGH_LANG=en`) e acompanha automaticamente o tema **Breeze Claro/Escuro**.

## Capturas de tela

<p align="center">
  <img src="docs/screenshots/overview.png" width="49%" alt="Visão geral do repositório no Breeze Claro" />
  <img src="docs/screenshots/changes.png" width="49%" alt="Alterações e diffs por palavra no Breeze Claro" />
  <img src="docs/screenshots/history-dark.png" width="49%" alt="Grafo de histórico no Breeze Escuro" />
  <img src="docs/screenshots/terminal-dark.png" width="49%" alt="Terminal integrado no Breeze Escuro" />
</p>

Todas as telas (claro e escuro) estão em [`docs/screenshots/`](docs/screenshots/).

## Recursos

1. **Visão geral e barra de próximo passo**
   * Resumo do repositório (branch, upstream, `ahead/behind`, contagem de alterações, remotos, stashes, tags, último fetch, commits recentes) e ações rápidas (`Fetch`, `Pull`, `Pull --rebase`, `Push`, `Push --force-with-lease`).
   * **Barra única de próximo passo** que acompanha o fluxo recomendado: commitar alterações, atualizar (*pull*), ver e enviar commits pendentes, acompanhar workflows após o push e abrir/visualizar Pull Requests.
   * **Badges de contagem** nas abas e sub-abas e atualização automática quando arquivos ou metadados do `.git` mudam externamente ou ao focar a janela.
2. **Alterações e diffs finos**
   * Área de preparo (*staging*) dividida por estado (conflito, índice, modificado, não rastreado), com **stage/unstage/descarte por arquivo e por trecho (hunk)**, `amend`, `sign-off`, sem hooks e *Commit & Push*.
   * Visualizador de diff **unificado** e **lado a lado**, com **realce de sintaxe multi-linguagem**, numeração de linhas (antiga/nova), **realce intra-linha por palavra** e opções de contexto (`-U`), ignorar espaços (`-w`), linhas em branco e quebra de linha.
3. **Resolução de conflitos em três vias**
   * Diálogo dedicado que percorre cada bloco conflitante (*seu*, *deles* e *base* comum, estilo `diff3`), permite escolher um lado, ambos ou editar manualmente o resultado, marcar como resolvido e continuar ou abortar o merge.
4. **Histórico**
   * Grafo de commits com autores, datas, refs, filtro, alternância de layout (acima/abaixo ou lado a lado), navegador de arquivos do commit e menu de contexto (`checkout`, criar branch/tag, `cherry-pick`, `revert`, `reset` soft/mixed/hard, copiar hash).
5. **Ramos, tags e stashes**
   * Árvore única com branches locais e remotas, tags e stashes, com menus de contexto ricos: criar a partir de qualquer base, renomear, excluir (local/remoto), `merge`, `rebase`, `push`, definir upstream, stash antes do pull, aplicar/pop/descartar stashes e criar/enviar/excluir tags.
6. **GitHub via `gh`**
   * Pull requests (listar, ver, checkout, criar com seletores de Base/Head, merge com método, fechar, abrir no navegador), issues (listar, ver, criar, fechar/reabrir), workflows (execuções em andamento fixadas no topo, ver log, reexecutar, cancelar), botão **Meus repositórios** para listar e clonar direto do GitHub, além de configuração de token via `stdin` e logout.
7. **Terminal integrado e registro de comandos**
   * Shell interativo real via PTY (`$SHELL`) com suporte completo a **cores ANSI/SGR**, histórico (`↑`/`↓`), ajuste de largura e URLs clicáveis (`Ctrl+clique`).
   * Painel **Registro** com histórico completo de cada comando `git`/`gh` executado (stdout, stderr, código de saída e tempo), salvo em `~/.local/share/octano/logs/`.
8. **Integração com o Plasma e bandeja do sistema**
   * Fechar a janela minimiza para a **bandeja do sistema** (opcional), com **sync multi-repo** sob demanda ou periódico em segundo plano e notificações de novos commits, PRs e workflows.
   * **Instância única por sessão**: abrir o Octano de novo apenas traz a janela existente para frente (e abre o repositório pedido), sem criar outra janela nem outro ícone na bandeja.
   * Botão **Abrir no editor** na barra de ferramentas: detecta editores instalados (VS Code, Zed, Kate, IntelliJ, PyCharm, Sublime… via `PATH` ou Flatpak) e permite escolher qualquer aplicativo.

## Requisitos

- Python ≥ 3.10
- PySide6 ≥ 6.6 (no KDE Plasma, recomenda-se o pacote da distribuição para manter o tema Breeze nativo)
- `git` no `PATH`
- `gh` (opcional, para o painel GitHub) — <https://cli.github.com>

## Instalação

Instalação completa para o usuário atual (pacote + lançador no menu + ícone), sem `sudo`, preservando automaticamente o `PySide6`/tema Breeze do sistema quando disponível:

```bash
git clone https://github.com/MarleyS439/octano.git
cd octano
./install.sh        # usa pipx (--system-site-packages) ou pip --user
```

Para remover: `./uninstall.sh`.

### Alternativas

```bash
# Instalação isolada via pipx mantendo o tema Breeze (quando PySide6 está no sistema)
pipx install --system-site-packages --pip-args="--no-deps" git+https://github.com/MarleyS439/octano.git
octano

# Ou rodar direto do código-fonte, sem instalar
python3 run.py                 # abre o repositório do diretório atual, se houver
python3 run.py /caminho/repo   # ou abra um repositório específico
python3 -m gitgh               # equivalente
```

> Garanta que `~/.local/bin` esteja no `PATH` para usar o comando `octano` no terminal (ou `octano doctor` para diagnosticar `git` e `gh`).

## Atalhos

| Atalho      | Ação                   |
|-------------|------------------------|
| `F5`        | Atualizar tudo         |
| `Ctrl+O`    | Abrir repositório      |
| `Ctrl+1..7` | Alternar entre as abas |
| `Ctrl+Q`    | Sair                   |
| `↑` / `↓`   | Histórico no terminal  |

## Arquitetura

```text
gitgh/
├── app.py              bootstrap da QApplication
├── core/
│   ├── runner.py       execução + captura + log de comandos
│   ├── tasks.py        QRunnable/QThreadPool (execução assíncrona)
│   ├── git.py          wrapper completo do git
│   ├── gh.py           wrapper do GitHub CLI
│   ├── diffparse.py    parser de diff + lado a lado + diff por palavra
│   ├── models.py       modelos de dados
│   ├── logger.py       log de sessão + rastreamento de projetos
│   ├── notifier.py     monitoramento em segundo plano (bandeja)
│   └── state.py        estado global + barramento de sinais
└── ui/
    ├── main_window.py  janela, barra de próximo passo, menus e watcher
    ├── dashboard.py    visão geral
    ├── status_panel.py staging + commit + diff
    ├── diff_view.py    visualizador de diff (unificado / lado a lado)
    ├── history_panel.py histórico de commits
    ├── branch_panel.py  ramos, tags, stashes
    ├── gh_panel.py      PRs, issues, workflows, repo
    ├── terminal.py      shell interativo (PTY)
    ├── log_panel.py     registro de comandos
    ├── highlighter.py   realce de diff
    └── theme.py         cores adaptáveis (Breeze claro/escuro)
```

## Licença

Distribuído sob a licença **MIT** — veja o arquivo [LICENSE](LICENSE).
