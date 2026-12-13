"""Camada de abstração sobre o binário `git`.

Todos os métodos chamam o :class:`CommandRunner` de forma síncrona e, portanto,
devem ser invocados dentro de uma worker thread (ver :mod:`gitgh.core.tasks`).
Métodos de consulta devolvem modelos; métodos de mutação devolvem
:class:`CommandResult` ou lançam :class:`CommandError`.
"""
from __future__ import annotations

import os
import re
from typing import Optional, Sequence

from .models import BranchInfo, Commit, FileStatus, Remote, RepoStatus, Stash
from .runner import CommandError, CommandResult, CommandRunner


# Esquemas de clone permitidos: redes conhecidas ou forma scp ([user@]host:caminho).
# Rejeita de propósito transportes perigosos como `ext::`/`fd::` (que executam
# comandos) e caminhos locais ambíguos.
_CLONE_URL_RE = re.compile(
    r"^(?:https?|ssh|git|ftps?)://"        # esquemas de rede permitidos
    r"|^[\w.+-]+@[\w.-]+:",                 # scp-like: user@host:caminho
    re.IGNORECASE,
)


def _reject_dash(value: str, what: str = "nome") -> None:
    """Impede que um valor comece com '-' e vire uma flag do git."""
    if value.startswith("-"):
        raise ValueError(f"{what} inválido: não pode começar com '-'.")

# Formato estável para parsing de log (separadores de unidade/registro ASCII).
_US = "\x1f"  # separa campos
_RS = "\x1e"  # separa commits
_LOG_FORMAT = _US.join(["%H", "%h", "%P", "%an", "%ae", "%ad", "%cn", "%cd", "%D", "%s", "%b"]) + _RS


class Git:
    """Executa comandos git de leitura e de mutação sobre `cwd`."""

    def __init__(self, runner: CommandRunner, cwd: str = "") -> None:
        """Inicializa o wrapper do Git.

        Args:
            `runner`: Executor compartilhado usado para registrar os comandos.
            `cwd`: Diretório inicial. Usa o diretório atual quando vazio.
        """
        self.runner = runner
        self.cwd = cwd or os.getcwd()

    # ------------------------------------------------------------------ util
    def _run(self, args: Sequence[str], check: bool = False, **kw) -> CommandResult:
        return self.runner.run(["git", *args], cwd=self.cwd, check=check, **kw)

    def _out(self, args: Sequence[str], **kw) -> str:
        return self._run(args, check=True, **kw).stdout

    # --------------------------------------------------------------- queries
    def is_repo(self) -> bool:
        """Indica se `cwd` está dentro de uma árvore de trabalho git."""
        res = self._run(["rev-parse", "--is-inside-work-tree"])
        return res.ok and res.stdout.strip() == "true"

    def repo_root(self) -> Optional[str]:
        """Devolve a raiz do repositório, ou `None` fora de um repo."""
        res = self._run(["rev-parse", "--show-toplevel"])
        return res.stdout.strip() if res.ok else None

    def current_branch(self) -> str:
        """Rótulo da branch atual, com fallback para HEAD destacado ou ausente."""
        res = self._run(["symbolic-ref", "--quiet", "--short", "HEAD"])
        if res.ok:
            return res.stdout.strip()
        res = self._run(["rev-parse", "--short", "HEAD"])
        return f"(detached {res.stdout.strip()})" if res.ok else "(sem HEAD)"

    def current_branch_name(self) -> str:
        """Nome real da branch atual, ou "" se HEAD destacado/sem HEAD.

        Ao contrário de :meth:`current_branch`, nunca devolve um rótulo de
        exibição — é seguro usar como ref em push/PR.
        """
        res = self._run(["symbolic-ref", "--quiet", "--short", "HEAD"])
        return res.stdout.strip() if res.ok else ""

    def status(self) -> RepoStatus:
        """Lê `git status --porcelain=v2 -z` e monta um :class:`RepoStatus`."""
        # --untracked-files=all lista cada arquivo novo individualmente, em vez
        # de colapsar diretórios inteiros numa só linha (ex.: "gitgh/").
        res = self._run(["status", "--porcelain=v2", "--branch",
                         "--untracked-files=all", "-z"])
        status = RepoStatus()
        if not res.ok:
            return status
        records = res.stdout.split("\x00")
        i = 0
        n = len(records)
        while i < n:
            rec = records[i]
            if not rec:
                i += 1
                continue
            if rec.startswith("# "):
                self._parse_branch_header(rec[2:], status)
            elif rec[0] == "1":
                status.files.append(self._parse_ordinary(rec))
            elif rec[0] == "2":
                fs = self._parse_rename(rec)
                # O caminho original vem no próximo registro.
                if i + 1 < n:
                    fs.orig_path = records[i + 1]
                    i += 1
                status.files.append(fs)
            elif rec[0] == "u":
                status.files.append(self._parse_unmerged(rec))
            elif rec[0] == "?":
                status.files.append(FileStatus(path=rec[2:], x="?", y="?", untracked=True))
            elif rec[0] == "!":
                status.files.append(FileStatus(path=rec[2:], x="!", y="!", ignored=True))
            i += 1
        status.files.sort(key=lambda f: f.path.lower())
        return status

    @staticmethod
    def _parse_branch_header(text: str, status: RepoStatus) -> None:
        """Interpreta uma linha `branch.*` do `--porcelain=v2`."""
        if text.startswith("branch.oid "):
            oid = text[len("branch.oid "):].strip()
            status.oid = oid
            status.initial = oid == "(initial)"
        elif text.startswith("branch.head "):
            head = text[len("branch.head "):].strip()
            if head == "(detached)":
                status.detached = True
            else:
                status.branch = head
        elif text.startswith("branch.upstream "):
            status.upstream = text[len("branch.upstream "):].strip()
        elif text.startswith("branch.ab "):
            for tok in text[len("branch.ab "):].split():
                if tok.startswith("+"):
                    status.ahead = int(tok[1:] or 0)
                elif tok.startswith("-"):
                    status.behind = int(tok[1:] or 0)

    @staticmethod
    def _parse_ordinary(rec: str) -> FileStatus:
        """Monta um :class:`FileStatus` a partir de um registro `1`."""
        # 1 <XY> <sub> <mH> <mI> <mW> <hH> <hI> <path>
        parts = rec.split(" ", 8)
        xy = parts[1]
        return FileStatus(path=parts[8], x=xy[0], y=xy[1], submodule=parts[2])

    @staticmethod
    def _parse_rename(rec: str) -> FileStatus:
        """Monta um :class:`FileStatus` a partir de um registro `2`."""
        # 2 <XY> <sub> <mH> <mI> <mW> <hH> <hI> <X><score> <path>
        parts = rec.split(" ", 9)
        xy = parts[1]
        return FileStatus(path=parts[9], x=xy[0], y=xy[1], submodule=parts[2])

    @staticmethod
    def _parse_unmerged(rec: str) -> FileStatus:
        """Monta um :class:`FileStatus` a partir de um registro `u`."""
        # u <XY> <sub> <m1> <m2> <m3> <mW> <h1> <h2> <h3> <path>
        parts = rec.split(" ", 10)
        xy = parts[1]
        return FileStatus(path=parts[10], x=xy[0], y=xy[1], submodule=parts[2])

    def branches(self) -> tuple[list[BranchInfo], list[BranchInfo]]:
        """Devolve (locais, remotas)."""
        return self._branches_for("refs/heads"), self._branches_for("refs/remotes")

    def _branches_for(self, ref_space: str) -> list[BranchInfo]:
        """Lista as refs de `ref_space` como :class:`BranchInfo`."""
        import re
        fmt = "%(refname:short)\t%(objectname:short)\t%(upstream:short)\t%(upstream:track)\t%(HEAD)"
        res = self._run(["for-each-ref", "--sort=-committerdate", f"--format={fmt}", ref_space])
        out: list[BranchInfo] = []
        if not res.ok:
            return out
        for line in res.stdout.splitlines():
            if not line.strip():
                continue
            cols = line.split("\t")
            while len(cols) < 5:
                cols.append("")
            name, oid, upstream, track, head = cols[:5]
            if name in ("", "HEAD") or name.endswith("/HEAD"):
                continue
            ahead = behind = 0
            if track:
                a = re.search(r"ahead (\d+)", track)
                b = re.search(r"behind (\d+)", track)
                ahead = int(a.group(1)) if a else 0
                behind = int(b.group(1)) if b else 0
            out.append(BranchInfo(name=name, oid=oid, upstream=upstream or None,
                                  ahead=ahead, behind=behind, current=(head == "*")))
        return out

    def log(self, max_count: int = 200, rev: Optional[str] = None,
            all_branches: bool = False, path: Optional[str] = None,
            skip: int = 0) -> list[Commit]:
        """Lista commits recentes, filtrando por revisão, branch ou caminho."""
        args = ["log", f"--max-count={max_count}", f"--skip={skip}",
                f"--pretty=format:{_LOG_FORMAT}", "--date=format:%Y-%m-%d %H:%M"]
        if all_branches:
            args.append("--all")
        if rev:
            args.append(rev)
        if path:
            args += ["--", path]
        res = self._run(args)
        if not res.ok:
            return []
        return self._parse_commits(res.stdout)

    @staticmethod
    def _parse_commits(stdout: str) -> list[Commit]:
        """Transforma a saída formatada de `git log` em :class:`Commit`."""
        commits: list[Commit] = []
        for chunk in stdout.split(_RS):
            chunk = chunk.strip("\n")
            if not chunk:
                continue
            f = chunk.split(_US)
            while len(f) < 11:
                f.append("")
            commits.append(Commit(
                sha=f[0], short=f[1], parents=f[2].split() if f[2] else [],
                author=f[3], author_email=f[4], author_date=f[5],
                committer=f[6], commit_date=f[7], refs=f[8],
                subject=f[9], body=f[10],
            ))
        return commits

    def unpushed(self, ref: str = "HEAD", max_count: int = 500) -> list[Commit]:
        """Lista commits alcançáveis por `ref` e ausentes de todos os remotos.

        É exatamente o que um `push` enviaria. Funciona mesmo sem upstream
        configurado (compara com todas as branches de rastreio remoto).
        """
        res = self._run(["log", f"--max-count={max_count}",
                         f"--pretty=format:{_LOG_FORMAT}",
                         "--date=format:%Y-%m-%d %H:%M",
                         ref, "--not", "--remotes"])
        return self._parse_commits(res.stdout) if res.ok else []

    def unpushed_shas(self, ref: str = "HEAD") -> set[str]:
        """Conjunto de SHAs que ainda não estão em nenhum remoto."""
        res = self._run(["log", "--pretty=format:%H", ref, "--not", "--remotes"])
        return set(res.stdout.split()) if res.ok else set()

    def graph(self, max_count: int = 300, all_branches: bool = True) -> str:
        """Devolve o log em formato de grafo decorado."""
        args = ["log", f"--max-count={max_count}", "--graph", "--decorate",
                "--date=format:%Y-%m-%d %H:%M",
                "--pretty=format:%h %ad %an%d %s"]
        if all_branches:
            args.append("--all")
        return self._run(args).stdout

    def diff(self, path: Optional[str] = None, staged: bool = False,
             ignore_ws: bool = False, ignore_blank: bool = False,
             context: int = 3, word_diff: bool = False,
             rev: Optional[str] = None, extra: Optional[Sequence[str]] = None) -> str:
        """Executa `git diff` com os filtros pedidos e devolve o texto."""
        args = ["diff", f"--unified={max(0, context)}", "--no-color", "--no-ext-diff"]
        if staged:
            args.append("--cached")
        if ignore_ws:
            args.append("-w")
        if ignore_blank:
            args.append("--ignore-blank-lines")
        if word_diff:
            args.append("--word-diff=plain")
        if rev:
            args.append(rev)
        if extra:
            args += list(extra)
        if path is not None:
            args += ["--", path]
        return self._run(args).stdout

    def diff_untracked(self, path: str) -> str:
        """Mostra o conteúdo de um arquivo não rastreado como um diff /dev/null."""
        res = self._run(["diff", "--no-index", "--no-color", "/dev/null", path])
        return res.stdout

    def show(self, rev: str, ignore_ws: bool = False, context: int = 3,
             stat_only: bool = False) -> str:
        """Devolve `git show` para `rev`, opcionalmente apenas o resumo."""
        args = ["show", "--no-color", f"--unified={max(0, context)}",
                "--date=format:%Y-%m-%d %H:%M"]
        if ignore_ws:
            args.append("-w")
        if stat_only:
            args.append("--stat")
        args.append(rev)
        return self._run(args).stdout

    def file_at(self, rev: str, path: str) -> str:
        """Conteúdo de `path` na revisão `rev`."""
        return self._run(["show", f"{rev}:{path}"]).stdout

    def remotes(self) -> list[Remote]:
        """Remotes configurados, com a primeira URL encontrada para cada nome."""
        res = self._run(["remote", "-v"])
        seen: dict[str, str] = {}
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] not in seen:
                seen[parts[0]] = parts[1]
        return [Remote(name=n, url=u) for n, u in seen.items()]

    def overview(self) -> dict:
        """Coleta estatísticas locais gerais do repositório.

        Returns:
            Dicionário com contagens de commits, branches, tags, stashes,
            arquivos rastreados e commits por autor.
        """
        total_res = self._run(["rev-list", "--all", "--count"])
        local_res = self._run(["rev-list", "HEAD", "--count"])
        files_res = self._run(["ls-files"])
        shortlog_res = self._run(["shortlog", "-sne", "--all"])
        branch_res = self._run(["for-each-ref", "--format=%(refname)", "refs/heads"])
        tag_res = self._run(["tag"])

        authors: list[dict] = []
        for line in shortlog_res.stdout.splitlines():
            parts = line.strip().split("\t", 1)
            if len(parts) != 2:
                continue
            try:
                count = int(parts[0].strip())
            except ValueError:
                continue
            identity = parts[1].strip()
            name = identity.rsplit("<", 1)[0].strip()
            email = identity.rsplit("<", 1)[1].rstrip(">").strip() if "<" in identity else ""
            authors.append({"name": name, "email": email, "commits": count})

        def count_lines(result) -> int:
            if not result.ok:
                return 0
            return sum(1 for line in result.stdout.splitlines() if line.strip())

        try:
            total_commits = int(total_res.stdout.strip())
        except ValueError:
            total_commits = 0
        try:
            current_commits = int(local_res.stdout.strip())
        except ValueError:
            current_commits = 0

        return {
            "total_commits": total_commits,
            "current_commits": current_commits,
            "branches": count_lines(branch_res),
            "tags": count_lines(tag_res),
            "stashes": len(self.stashes()),
            "tracked_files": count_lines(files_res),
            "authors": authors,
        }

    def tags(self) -> list[str]:
        """Tags do repositório, da mais recente para a mais antiga."""
        res = self._run(["tag", "--sort=-creatordate"])
        return [t for t in res.stdout.splitlines() if t.strip()]

    def stashes(self) -> list[Stash]:
        """Lista os stashes com índice, nome e mensagem."""
        res = self._run(["stash", "list", "--format=%gd%x1f%gs"])
        out: list[Stash] = []
        for i, line in enumerate(res.stdout.splitlines()):
            if not line.strip():
                continue
            name, _, msg = line.partition(_US)
            out.append(Stash(index=i, name=name, message=msg or name))
        return out

    def config_get(self, key: str, global_scope: bool = False) -> str:
        """Valor de uma chave de configuração git (vazio se ausente)."""
        args = ["config"]
        if global_scope:
            args.append("--global")
        args += ["--get", key]
        return self._run(args).stdout.strip()

    def config_set(self, key: str, value: str, global_scope: bool = False) -> CommandResult:
        """Grava uma chave de configuração git."""
        args = ["config"]
        if global_scope:
            args.append("--global")
        args += [key, value]
        return self._run(args, check=True)

    def config_unset(self, key: str, global_scope: bool = False) -> CommandResult:
        """Remove uma chave de config. Não falha se a chave não existir (code 5)."""
        import dataclasses
        args = ["config"]
        if global_scope:
            args.append("--global")
        args += ["--unset-all", key]
        res = self._run(args)
        # git retorna 5 quando a chave não existe — tratamos como sucesso.
        if not res.ok and res.returncode == 5:
            return dataclasses.replace(res, returncode=0)
        return res

    # ------------------------------------------------------- merge / conflitos
    def merge_in_progress(self) -> bool:
        """Indica se há um merge em andamento."""
        return os.path.exists(os.path.join(self.cwd, ".git", "MERGE_HEAD"))

    def rebase_in_progress(self) -> bool:
        """Indica se há um rebase em andamento."""
        gitdir = os.path.join(self.cwd, ".git")
        return (os.path.isdir(os.path.join(gitdir, "rebase-merge"))
                or os.path.isdir(os.path.join(gitdir, "rebase-apply")))

    def read_worktree_file(self, path: str) -> str:
        """Lê um arquivo da árvore de trabalho (vazio se ilegível)."""
        full = os.path.join(self.cwd, path)
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    def write_worktree_file(self, path: str, content: str) -> None:
        """Grava `content` em um arquivo da árvore de trabalho."""
        full = os.path.join(self.cwd, path)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(content)

    def checkout_ours(self, path: str) -> CommandResult:
        """Restaura `path` com a versão `--ours` do conflito."""
        return self._run(["checkout", "--ours", "--", path], check=True)

    def checkout_theirs(self, path: str) -> CommandResult:
        """Restaura `path` com a versão `--theirs` do conflito."""
        return self._run(["checkout", "--theirs", "--", path], check=True)

    def merge_abort(self) -> CommandResult:
        """Aborta o merge em andamento."""
        return self._run(["merge", "--abort"], check=True, timeout=120)

    def last_fetch_time(self) -> Optional[float]:
        """Mtime do `FETCH_HEAD`, ou `None` se nunca houve fetch."""
        head = os.path.join(self.cwd, ".git", "FETCH_HEAD")
        try:
            return os.path.getmtime(head)
        except OSError:
            return None

    # -------------------------------------------------------------- mutations
    def stage(self, paths: Sequence[str]) -> CommandResult:
        """Adiciona `paths` ao índice."""
        return self._run(["add", "--", *paths], check=True)

    def stage_all(self) -> CommandResult:
        """Adiciona todas as alterações ao índice (`git add -A`)."""
        return self._run(["add", "-A"], check=True)

    def unstage(self, paths: Sequence[str]) -> CommandResult:
        """Remove `paths` do índice, mantendo a árvore de trabalho."""
        return self._run(["restore", "--staged", "--", *paths], check=True)

    def unstage_all(self) -> CommandResult:
        """Esvazia o índice em relação a `HEAD`."""
        return self._run(["reset", "-q", "HEAD", "--"], check=True)

    def discard(self, paths: Sequence[str]) -> CommandResult:
        """Descarta as alterações não preparadas de `paths`."""
        return self._run(["restore", "--worktree", "--", *paths], check=True)

    def delete_untracked(self, paths: Sequence[str]) -> CommandResult:
        """Remove os arquivos não rastreados indicados."""
        return self._run(["clean", "-fd", "--", *paths], check=True)

    def apply_patch(self, patch: str, cached: bool = True, reverse: bool = False) -> CommandResult:
        """Aplica um patch ao índice (`cached`) ou à árvore de trabalho."""
        args = ["apply", "--whitespace=nowarn"]
        if cached:
            args.append("--cached")
        if reverse:
            args.append("--reverse")
        args.append("-")
        return self._run(args, check=True, input_text=patch)

    def commit(self, message: str, amend: bool = False, signoff: bool = False,
               allow_empty: bool = False, no_verify: bool = False) -> CommandResult:
        """Cria um commit com `message` e as opções indicadas."""
        args = ["commit", "-m", message]
        if amend:
            args.append("--amend")
        if signoff:
            args.append("--signoff")
        if allow_empty:
            args.append("--allow-empty")
        if no_verify:
            args.append("--no-verify")
        return self._run(args, check=True, timeout=300)

    def checkout(self, ref: str) -> CommandResult:
        """Troca para `ref`, rejeitando valores que começam com `-`."""
        _reject_dash(ref, "ref")
        return self._run(["checkout", ref], check=True, timeout=300)

    def checkout_paths(self, paths: Sequence[str], rev: str = "HEAD") -> CommandResult:
        """Restaura `paths` a partir de `rev`."""
        return self._run(["checkout", rev, "--", *paths], check=True)

    def create_branch(self, name: str, start: Optional[str] = None,
                      checkout: bool = True) -> CommandResult:
        """Cria uma branch e, por padrão, já faz checkout dela."""
        _reject_dash(name, "nome de branch")
        if checkout:
            args = ["checkout", "-b", name]
        else:
            args = ["branch", name]
        if start:
            args.append(start)
        return self._run(args, check=True)

    def delete_branch(self, name: str, force: bool = False) -> CommandResult:
        """Apaga uma branch local (`-D` força a remoção)."""
        return self._run(["branch", "-D" if force else "-d", name], check=True)

    def rename_branch(self, old: str, new: str) -> CommandResult:
        """Renomeia uma branch local."""
        _reject_dash(new, "nome de branch")
        return self._run(["branch", "-m", old, new], check=True)

    def delete_remote_branch(self, remote: str, name: str) -> CommandResult:
        """Apaga a branch no remoto."""
        return self._run(["push", remote, "--delete", name], check=True, timeout=300)

    def delete_remote_tag(self, remote: str, name: str) -> CommandResult:
        """Apaga a tag no remoto."""
        # refs/tags/… evita ambiguidade quando branch e tag têm o mesmo nome.
        return self._run(["push", remote, "--delete", f"refs/tags/{name}"],
                         check=True, timeout=300)

    def merge(self, ref: str, no_ff: bool = False, squash: bool = False) -> CommandResult:
        """Faz merge de `ref` na branch atual."""
        args = ["merge"]
        if no_ff:
            args.append("--no-ff")
        if squash:
            args.append("--squash")
        args.append(ref)
        return self._run(args, check=True, timeout=300)

    def rebase(self, onto: str, interactive: bool = False) -> CommandResult:
        """Faz rebase da branch atual sobre `onto`."""
        # Rebase interativo não é suportado via GUI; apenas não interativo.
        return self._run(["rebase", onto], check=True, timeout=300)

    def rebase_action(self, action: str) -> CommandResult:
        """Continua ou aborta um rebase (`--continue`/`--abort`)."""
        return self._run(["rebase", f"--{action}"], check=True, timeout=300)

    def cherry_pick(self, rev: str) -> CommandResult:
        """Aplica o commit `rev` na branch atual."""
        return self._run(["cherry-pick", rev], check=True, timeout=300)

    def revert(self, rev: str, no_commit: bool = False) -> CommandResult:
        """Cria um commit que desfaz `rev`."""
        args = ["revert", "--no-edit"]
        if no_commit:
            args.append("--no-commit")
        args.append(rev)
        return self._run(args, check=True, timeout=300)

    def reset(self, rev: str, mode: str = "mixed") -> CommandResult:
        """Move `HEAD` para `rev` no modo indicado (soft/mixed/hard)."""
        return self._run(["reset", f"--{mode}", rev], check=True, timeout=300)

    def tag_create(self, name: str, rev: str = "HEAD", message: Optional[str] = None) -> CommandResult:
        """Cria uma tag leve ou anotada em `rev`."""
        _reject_dash(name, "nome de tag")
        args = ["tag"]
        if message:
            args += ["-a", name, "-m", message]
        else:
            args.append(name)
        args.append(rev)
        return self._run(args, check=True)

    def tag_delete(self, name: str) -> CommandResult:
        """Apaga a tag local."""
        return self._run(["tag", "-d", name], check=True)

    def stash_push(self, message: str = "", include_untracked: bool = True,
                   keep_index: bool = False) -> CommandResult:
        """Guarda as alterações atuais no stash."""
        args = ["stash", "push"]
        if include_untracked:
            args.append("-u")
        if keep_index:
            args.append("--keep-index")
        if message:
            args += ["-m", message]
        return self._run(args, check=True)

    def stash_apply(self, ref: str, pop: bool = False) -> CommandResult:
        """Aplica um stash; `pop` também o remove da lista."""
        return self._run(["stash", "pop" if pop else "apply", ref], check=True)

    def stash_drop(self, ref: str) -> CommandResult:
        """Remove um stash sem aplicá-lo."""
        return self._run(["stash", "drop", ref], check=True)

    def fetch(self, remote: str = "", prune: bool = True) -> CommandResult:
        """Busca refs do remoto (de todos, se `remote` for vazio)."""
        args = ["fetch"]
        if prune:
            args.append("--prune")
        if remote:
            args.append(remote)
        else:
            args.append("--all")
        return self._run(args, check=True, timeout=600)

    def pull(self, rebase: bool = False, ff_only: bool = False) -> CommandResult:
        """Atualiza a branch atual, com rebase ou apenas fast-forward."""
        args = ["pull"]
        if rebase:
            args.append("--rebase")
        if ff_only:
            args.append("--ff-only")
        return self._run(args, check=True, timeout=600)

    def push(self, remote: str = "origin", branch: str = "",
             set_upstream: bool = False, force_lease: bool = False,
             tags: bool = False) -> CommandResult:
        """Envia commits; sem branch explícita, usa o rastreio da branch atual."""
        args = ["push"]
        if set_upstream:
            args.append("-u")
        if force_lease:
            args.append("--force-with-lease")
        if tags:
            args.append("--tags")
        # Sem upstream/branch explícitos, deixa o git usar a configuração de
        # rastreio da branch atual (git push puro).
        if set_upstream or branch:
            args.append(remote)
            if branch:
                args.append(branch)
        return self._run(args, check=True, timeout=600)

    def init(self, path: str) -> CommandResult:
        """Inicializa um repositório em `path`."""
        return self.runner.run(["git", "init", path], cwd=os.path.dirname(path) or ".", check=True)

    def clone(self, url: str, dest: str) -> CommandResult:
        """Clona `url` em `dest`, aceitando apenas esquemas conhecidos."""
        url = (url or "").strip()
        if url.startswith("-") or not _CLONE_URL_RE.match(url):
            raise ValueError(
                "URL de clone inválida ou com esquema não permitido. "
                "Use https://, ssh:// ou git@host:caminho.")
        return self.runner.run(
            ["git", "clone", "--", url, dest], cwd=os.path.dirname(dest) or ".",
            check=True, timeout=1800,
            env={"GIT_ALLOW_PROTOCOL": "https:http:ssh:git:ftp:ftps",
                 "GIT_PROTOCOL_FROM_USER": "0"})
