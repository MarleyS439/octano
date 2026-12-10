# Gerenciador Git + GitHub (KDE Plasma / PySide6)

Aplicativo de desktop robusto para gerenciar **git** e o **GitHub CLI (`gh`)**,
construído em PySide6 e integrado ao tema Breeze do KDE Plasma (claro/escuro
automático). Oferece diffs finos (unificado e lado a lado com realce por
palavra), histórico, gerência de ramos, operações de GitHub, um terminal
interativo real e registro completo de todos os comandos executados.

## Destaques

- **Visão geral** — painel com resumo do repositório (branch, upstream,
  ahead/behind, contagem de alterações, remotos, stashes, tags, último fetch,
  commits recentes) e ações rápidas (fetch/pull/push).
- **Alterações** — área de preparo (staging) com seções (conflito, índice,
  modificado, não rastreado), commit (amend, sign-off, sem hooks),
  *Commit & Push* e **stage/unstage/descarte por arquivo e por hunk**.
- **Diff fino e elegante** — modo **unificado** e **lado a lado**, ambos com
  **realce de sintaxe multi-linguagem** (Python, C/C++/Java/JS/TS/Go/Rust, shell,
  SQL, CSS, YAML, JSON…), **numeração de linhas** (colunas antiga/nova no
  unificado) e **realce intra-linha por palavra**; opções de contexto (`-U`),
  ignorar espaços (`-w`), ignorar linhas em branco, diff por palavra e quebra de
  linha.
- **Resolução de conflitos de merge** — diálogo dedicado que lista os arquivos
  em conflito, mostra cada bloco (nossa/deles/base, estilo diff3), permite
  escolher por bloco (ours/theirs/ambos/base) ou pelo arquivo inteiro, edição
  manual do resultado, marcação como resolvido (stage) e *abortar merge*.
- **Configuração de token pela UI** — menu **Conta → Configurar token do
  GitHub**: cola um Personal Access Token (enviado ao `gh` via stdin, sem passar
  por histórico/log), opção de `gh auth setup-git`, ver status e logout; também
  configuração de identidade (nome/e-mail), local ou global.
- **Histórico** — tabela de commits com refs, filtro, detalhes, diff do commit
  e menu de contexto (checkout, branch/tag aqui, cherry-pick, revert,
  reset soft/mixed/hard, copiar hash); **alternância de disposição** (lista
  acima/abaixo ou lado a lado); o diff do commit mostra só as alterações (sem o
  cabeçalho do commit, que já aparece nos detalhes) e um **navegador de
  arquivos** para commits com vários arquivos.
- **Visão geral** com painéis redimensionáveis (resumo ↔ commits recentes).
- **Ramos** — branches locais e remotas, tags e stashes, com checkout, merge,
  rebase, renomear, excluir (local/remoto), push, criar/aplicar/descartar
  stash, criar/excluir/push de tags.
- **GitHub** — pull requests (listar, ver, checkout, criar, merge com método,
  fechar, abrir no navegador), issues (listar, ver, criar, fechar/reabrir),
  execuções de workflow (listar, ver log, reexecutar, cancelar) e informações
  do repositório + autenticação.
- **Terminal interativo** — shell real apoiado por PTY (usa seu `$SHELL`),
  interface minimalista (apenas saída + linha de comando); histórico (↑/↓),
  Ctrl+C / Ctrl+D / Ctrl+L e demais ações no menu de contexto (clique direito);
  tratamento de ANSI e barras de progresso; **banners de inicialização**
  (fastfetch/neofetch no rc) **são limpos automaticamente**; **largura limitada**
  (ajusta o tamanho do PTY à área visível, até 160 colunas); **URLs clicáveis**
  (destaque + Ctrl+clique para abrir no navegador).
- **Registro + rastreamento** — toda execução de git/gh é cronometrada,
  registrada em memória, espelhada em arquivo por sessão
  (`~/.local/share/gitgh-manager/logs/`) e visível no painel *Registro* com
  filtro, detalhes de stdout/stderr e exportação. Os repositórios abertos são
  rastreados em `~/.local/share/gitgh-manager/projects.json` (recentes).
- **Robustez** — todas as operações rodam fora da thread de interface (pool de
  threads), timeouts, tratamento de binário/renomeado/conflito, e falhas
  toleradas com elegância quando `gh` não está instalado ou autenticado.

## Requisitos

- Python ≥ 3.10
- PySide6 ≥ 6.6 (instalado automaticamente pelos passos abaixo)
- `git` no PATH
- `gh` (opcional, para o painel GitHub) — instale de <https://cli.github.com>

O idioma segue o do sistema (**português** ou **inglês**); force com
`GITGH_LANG=pt` ou `GITGH_LANG=en` se quiser.

## Instalação

Instalação completa para o usuário atual (pacote + lançador no menu + ícone),
sem `sudo`, funciona em qualquer distro Linux:

```bash
./install.sh        # usa pipx se disponível, senão pip --user
```

Para remover: `./uninstall.sh`.

### Alternativas

```bash
# Via pip (cria o comando gitgh-manager)
pip install --user .
gitgh-manager

# Ou rodar direto do código-fonte, sem instalar
python3 run.py                 # abre o repositório do diretório atual, se houver
python3 run.py /caminho/repo   # ou abra um repositório específico
python3 -m gitgh               # equivalente
```

> Se instalar com `pip --user`/`pipx`, garanta que `~/.local/bin` esteja no
> `PATH` para usar o comando `gitgh-manager` no terminal.

## Abrir no editor / IDE

A barra de ferramentas tem **Abrir no editor**: detecta automaticamente os
editores instalados (VS Code, Zed, Kate, IntelliJ, PyCharm, Sublime… via PATH
ou Flatpak), lembra o último usado e inclui **Outro aplicativo…** para escolher
qualquer app (comando, executável ou arquivo `.desktop`).

## Atalhos

| Atalho      | Ação                        |
|-------------|-----------------------------|
| `F5`        | Atualizar tudo              |
| `Ctrl+O`    | Abrir repositório           |
| `Ctrl+1..7` | Alternar entre as abas      |
| `Ctrl+Q`    | Sair                        |
| `↑` / `↓`   | Histórico no terminal       |

## Arquitetura

```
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
│   └── state.py        estado global + barramento de sinais
└── ui/
    ├── main_window.py  janela, barra de ferramentas, menus, status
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

Toda operação que modifica o repositório emite `refresh_requested`, de modo que
todos os painéis se mantêm sincronizados automaticamente.

## Observações

- O terminal usa seu shell de login (`$SHELL`). Em um shell recém-instalado e
  sem configuração (ex.: `zsh` sem `~/.zshrc`), o assistente de primeira
  execução do próprio shell pode aparecer — isso é comportamento do shell, não
  do aplicativo.
- O realce de cor dos diffs do git é removido e recolorido pelo aplicativo para
  acompanhar o tema do sistema.

## Licença

Distribuído sob a licença **MIT** — veja o arquivo [LICENSE](LICENSE).
