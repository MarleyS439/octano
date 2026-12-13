"""Camada de abstração sobre o GitHub CLI (`gh`).

Falhas são toleradas com elegância: quando o `gh` não está instalado ou não
há autenticação, os métodos devolvem listas vazias / dicionários com a chave
`error` em vez de lançar, para que a interface permaneça utilizável.
"""
from __future__ import annotations

import json
import shutil
from typing import Any, Optional, Sequence

from .runner import CommandResult, CommandRunner


class Gh:
    """
    Atalhos de alto nível para o `gh`, tolerantes a falhas de leitura.
    """

    def __init__(self, runner: CommandRunner, cwd: str = "") -> None:
        """Inicializa os atalhos do GitHub CLI.

        Args:
            `runner`: Executor compartilhado usado para registrar os comandos.
            `cwd`: Diretório usado pelas operações que dependem de um repositório.
        """
        self.runner = runner
        self.cwd = cwd

    # Util
    def installed(self) -> bool:
        """
        Indica se o binário `gh` está disponível no PATH.

        Returns:
            `True` caso esteja instalado
            `False` caso não esteja instalado
        """
        return shutil.which("gh") is not None

    def _run(self, args: Sequence[str], timeout: float = 120.0, check: bool = False) -> CommandResult:
        """
        Executa `gh` com os argumentos e devolve o resultado.

        Args:
            `args` Sequência de argumentos
            `timeout` Tempo limite de execução
            `check` Se o comando retornou `True` ou `False`

        Returns:
            `CommandResult`

        """
        return self.runner.run(["gh", *args], cwd=self.cwd, timeout=timeout, check=check)

    def _json(self, args: Sequence[str]) -> Any:
        """Executa `gh` com os argumentos e interpreta `stdout` como JSON.

        Args:
            `args`: Argumentos passados ao GitHub CLI após `gh`.

        Returns:
            Valor JSON decodificado, como `dict`, `list` ou escalar.

        Raises:
            `RuntimeError`: Quando o comando falha ou o resultado não é JSON válido.
        """
        res = self._run(args)
        if not res.ok:
            raise RuntimeError(res.stderr.strip() or res.error or "falha no gh")
        try:
            return json.loads(res.stdout or "null")
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"resposta JSON inválida do gh: {exc}") from exc

    # State
    def version(self) -> str:
        """Devolve a versão do `gh` ou `indisponível`."""
        res = self._run(["--version"])
        return res.stdout.splitlines()[0] if res.ok and res.stdout else "indisponível"

    def auth_status(self) -> str:
        """Devolve o texto de `gh auth status` para exibição."""
        res = self._run(["auth", "status"])
        return res.output or "Sem informação de autenticação."

    def is_authenticated(self) -> bool:
        """Indica se o `gh` está autenticado."""
        return self._run(["auth", "status"]).ok

    def repo_view(self) -> dict:
        """Dados gerais do repositório atual ou `{"error": ...}` em caso de falha."""
        try:
            return self._json(["repo", "view", "--json",
                               "name,nameWithOwner,owner,description,url,defaultBranchRef,"
                               "isPrivate,isFork,isArchived,stargazerCount,forkCount,"
                               "visibility,createdAt,updatedAt,pushedAt,"
                               "primaryLanguage,languages,repositoryTopics,licenseInfo"])
        except RuntimeError as exc:
            return {"error": str(exc)}

    def repo_list(self, limit: int = 100) -> list[dict]:
        """Repositórios do usuário autenticado (independe do diretório atual)."""
        try:
            return self._json(["repo", "list", "--limit", str(limit), "--json",
                               "name,nameWithOwner,description,url,sshUrl,isPrivate,"
                               "isFork,isArchived,pushedAt,updatedAt,primaryLanguage"]) or []
        except RuntimeError:
            return []

    def label_list(self, limit: int = 100) -> list[dict]:
        """Lista os rótulos válidos disponíveis no repositório atual.

        Args:
            `limit`: Número máximo de rótulos consultados.

        Returns:
            Lista de dicionários com `name`, `color` e `description`.
        """
        try:
            return self._json(["label", "list", "--limit", str(limit), "--json",
                               "name,color,description"]) or []
        except RuntimeError:
            return []

    def repo_clone(self, name_with_owner: str, dest: str) -> CommandResult:
        """Clona um repo do GitHub para `dest` (usa a autenticação do gh)."""
        return self.runner.run(["gh", "repo", "clone", name_with_owner, dest],
                               cwd=None, timeout=600, check=True)

    def user_view(self, login: str) -> dict:
        """Devolve dados públicos de um usuário para obter avatar e perfil."""
        login = (login or "").strip()
        if not login:
            return {}
        try:
            return self._json(["api", f"users/{login}"])
        except RuntimeError:
            return {}

    def repo_contributors(self, limit: int = 20) -> list[dict]:
        """Lista os contribuidores públicos do repositório atual.

        Args:
            `limit`: Número máximo de contribuidores consultados.

        Returns:
            Lista de dicionários com `login`, `contributions`, `avatar_url` e `html_url`.
        """
        try:
            repo = self._json(["repo", "view", "--json", "nameWithOwner"])
            name_with_owner = repo.get("nameWithOwner", "") if isinstance(repo, dict) else ""
            if not name_with_owner:
                return []
            result = self._json(["api", f"repos/{name_with_owner}/contributors",
                                 "--paginate", "--slurp"])
            contributors: list[dict] = []
            pages = result if isinstance(result, list) else []
            for page in pages:
                if isinstance(page, list):
                    contributors.extend(item for item in page if isinstance(item, dict))
            return contributors[:limit]
        except RuntimeError:
            return []

    def repo_commit_count(self) -> int:
        """Devolve o número remoto de commits da branch padrão ou `0` em caso de falha."""
        try:
            repo = self._json(["repo", "view", "--json",
                               "nameWithOwner,defaultBranchRef"])
            name_with_owner = repo.get("nameWithOwner", "")
            default = repo.get("defaultBranchRef") or {}
            branch = default.get("name", "") if isinstance(default, dict) else ""
            if not name_with_owner or not branch:
                return 0
            owner, name = name_with_owner.split("/", 1)
            query = (
                "query($owner:String!, $repo:String!, $branch:String!) {"
                " repository(owner:$owner, name:$repo) {"
                " ref(qualifiedName:$branch) { target { ... on Commit { history { totalCount } } } }"
                " } }"
            )
            result = self._json(["api", "graphql", "-f", f"query={query}",
                                 "-F", f"owner={owner}", "-F", f"repo={name}",
                                 "-F", f"branch=refs/heads/{branch}"])
            return int(result["data"]["repository"]["ref"]["target"]["history"]["totalCount"])
        except (RuntimeError, TypeError, ValueError, KeyError):
            return 0

    # Pull Requests
    PR_FIELDS = ("number,title,author,headRefName,baseRefName,state,isDraft,"
                 "url,updatedAt,mergeable,reviewDecision,labels")

    def pr_list(self, state: str = "open", limit: int = 50) -> list[dict]:
        """Lista pull requests no estado informado.

        Args:
            `state`: Estado aceito pelo `gh pr list`, como `open`, `closed` ou `all`.
            `limit`: Número máximo de pull requests consultados.

        Returns:
            Lista de dicionários com dados dos pull requests; vazia em caso de falha.
        """
        try:
            return self._json(["pr", "list", "--state", state, "--limit", str(limit),
                               "--json", self.PR_FIELDS]) or []
        except RuntimeError:
            return []

    def pr_view(self, number: int) -> dict:
        """Detalhes do pull request, ou `{"error": ...}` em caso de falha."""
        try:
            return self._json(["pr", "view", str(number), "--json",
                               self.PR_FIELDS + ",body,commits,additions,deletions,"
                               "changedFiles,createdAt,statusCheckRollup"])
        except RuntimeError as exc:
            return {"error": str(exc)}

    def pr_diff(self, number: int) -> str:
        """Devolve o diff cru do pull request."""
        return self._run(["pr", "diff", str(number)]).stdout

    def pr_checkout(self, number: int) -> CommandResult:
        """Faz checkout local da branch do pull request."""
        return self._run(["pr", "checkout", str(number)], check=True, timeout=300)

    def pr_create(self, title: str, body: str, base: str = "", head: str = "",
                  draft: bool = False, fill: bool = False) -> CommandResult:
        """Cria um pull request no repositório atual.

        Args:
            `title`: Título do pull request.
            `body`: Corpo ou descrição do pull request.
            `base`: Branch de destino. Quando vazio, usa a padrão do GitHub.
            `head`: Branch de origem.
            `draft`: Cria o pull request como rascunho.
            `fill`: Usa commits da branch para preencher título e descrição.

        Returns:
            `CommandResult` da execução de `gh pr create`.
        """
        args = ["pr", "create", "--title", title, "--body", body]
        if base:
            args += ["--base", base]
        if head:
            args += ["--head", head]
        if draft:
            args.append("--draft")
        if fill:
            args.append("--fill")
        return self._run(args, check=True, timeout=300)

    def pr_merge(self, number: int, method: str = "merge",
                 delete_branch: bool = False) -> CommandResult:
        """Mescla um pull request pelo método informado.

        Args:
            `number`: Número do pull request.
            `method`: Método de merge: `merge`, `squash` ou `rebase`.
            `delete_branch`: Exclui a branch de origem no GitHub após o merge.

        Returns:
            `CommandResult` da execução de `gh pr merge`.
        """
        args = ["pr", "merge", str(number), f"--{method}"]
        if delete_branch:
            args.append("--delete-branch")
        return self._run(args, check=True, timeout=300)

    def pr_close(self, number: int) -> CommandResult:
        """Fecha o pull request."""
        return self._run(["pr", "close", str(number)], check=True)

    def pr_reopen(self, number: int) -> CommandResult:
        """Reabre o pull request."""
        return self._run(["pr", "reopen", str(number)], check=True)

    def pr_ready(self, number: int) -> CommandResult:
        """Marca o pull request como pronto para revisão."""
        return self._run(["pr", "ready", str(number)], check=True)


    # Issues
    ISSUE_FIELDS = "number,title,author,state,url,updatedAt,labels,assignees,comments"

    def issue_list(self, state: str = "open", limit: int = 50) -> list[dict]:
        """Lista issues no estado informado.

        Args:
            `state`: Estado aceito pelo `gh issue list`, como `open`, `closed` ou `all`.
            `limit`: Número máximo de issues consultadas.

        Returns:
            Lista de dicionários com dados das issues; vazia em caso de falha.
        """
        try:
            return self._json(["issue", "list", "--state", state, "--limit", str(limit),
                               "--json", self.ISSUE_FIELDS]) or []
        except RuntimeError:
            return []

    def issue_view(self, number: int) -> dict:
        """Detalhes da issue, ou `{"error": ...}` em caso de falha."""
        try:
            return self._json(["issue", "view", str(number), "--json",
                               self.ISSUE_FIELDS + ",body,createdAt"])
        except RuntimeError as exc:
            return {"error": str(exc)}

    def issue_create(self, title: str, body: str, labels: str = "") -> CommandResult:
        """Cria uma issue no repositório atual.

        Args:
            `title`: Título da issue.
            `body`: Corpo ou descrição da issue.
            `labels`: Lista de rótulos separada por vírgulas.

        Returns:
            `CommandResult` da execução de `gh issue create`.
        """
        args = ["issue", "create", "--title", title, "--body", body]
        if labels:
            args += ["--label", labels]
        return self._run(args, check=True, timeout=300)

    def issue_close(self, number: int) -> CommandResult:
        """Fecha a issue."""
        return self._run(["issue", "close", str(number)], check=True)

    def issue_reopen(self, number: int) -> CommandResult:
        """Reabre a issue."""
        return self._run(["issue", "reopen", str(number)], check=True)

    # ---------------------------------------------------------- workflow runs
    def run_list(self, limit: int = 30) -> list[dict]:
        """Lista as execuções recentes de workflow."""
        try:
            return self._json(["run", "list", "--limit", str(limit), "--json",
                               "databaseId,name,displayTitle,status,conclusion,"
                               "headBranch,event,createdAt,url,workflowName"]) or []
        except RuntimeError:
            return []

    def run_view_log(self, run_id: int) -> str:
        """Devolve o log completo da execução."""
        return self._run(["run", "view", str(run_id), "--log"], timeout=300).stdout

    def run_view_log_failed(self, run_id: int) -> str:
        """Devolve o log apenas dos passos que falharam."""
        return self._run(["run", "view", str(run_id), "--log-failed"], timeout=300).stdout

    def run_view(self, run_id: int) -> str:
        """Devolve os detalhes da execução em texto."""
        return self._run(["run", "view", str(run_id)], timeout=120).output

    def run_rerun(self, run_id: int, failed_only: bool = False) -> CommandResult:
        """Reexecuta a execução, opcionalmente só os passos que falharam."""
        args = ["run", "rerun", str(run_id)]
        if failed_only:
            args.append("--failed")
        return self._run(args, check=True)

    def run_cancel(self, run_id: int) -> CommandResult:
        """Cancela a execução."""
        return self._run(["run", "cancel", str(run_id)], check=True)

    # ------------------------------------------------------------- auth/token
    def auth_login_token(self, token: str, host: str = "github.com") -> CommandResult:
        """Autentica o gh com um token lido via stdin (não fica no histórico)."""
        return self.runner.run(
            ["gh", "auth", "login", "--hostname", host, "--with-token"],
            cwd=self.cwd or None, input_text=token.strip() + "\n", check=True, timeout=120)

    def auth_setup_git(self, host: str = "github.com") -> CommandResult:
        """Configura o git para usar o gh como credential helper."""
        return self.runner.run(["gh", "auth", "setup-git", "--hostname", host],
                               cwd=self.cwd or None, check=True, timeout=60)

    def auth_logout(self, host: str = "github.com") -> CommandResult:
        """Encerra a autenticação do `gh` no host."""
        return self._run(["auth", "logout", "--hostname", host], check=True)

    def auth_token(self, host: str = "github.com") -> str:
        """Devolve o token do `gh` para o host (vazio se falhar)."""
        # sensitive=True: o stdout é o PAT; não pode chegar ao log de sessão.
        res = self.runner.run(["gh", "auth", "token", "--hostname", host],
                              cwd=self.cwd, sensitive=True)
        return res.stdout.strip() if res.ok else ""

    def browse(self, target: str = "") -> CommandResult:
        """Resolve a URL de `target` no GitHub sem abrir o navegador."""
        args = ["browse", "--no-browser"] if not target else ["browse", target, "--no-browser"]
        return self._run(args)
