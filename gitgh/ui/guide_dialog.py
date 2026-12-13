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
    """Devolve os tópicos do guia no idioma atual."""
    return _topics_en() if lang() == "en" else _topics_pt()


def _topics_pt() -> list[tuple[str, str, str]]:
    """Devolve os tópicos do guia em português."""
    return [
        ("fluxo", "Fluxo de desenvolvimento recomendado", """
<h2>Um caminho simples do zero ao deploy</h2>
<p>O git e o GitHub têm um padrão de trabalho consagrado. Para a maioria dos
projetos — e especialmente quando você desenvolve <b>sozinho</b> ou começa uma
<b>plataforma do zero</b> — o fluxo mais simples, direto e recomendado é o
<b>GitHub Flow</b>: a branch <code>main</code> fica sempre estável, e cada
tarefa nasce e morre em uma branch própria.</p>

<h3>Qual fluxo usar no seu caso</h3>
<ul>
<li><b>Sozinho / plataforma do zero</b> — <b>GitHub Flow</b> (abaixo). Simples e
suficiente. Dá até para commitar direto na <code>main</code> no começo, mas
adotar branch + PR desde cedo te dá histórico limpo, CI e a chance de revisar
antes de juntar.</li>
<li><b>Equipe pequena</b> — o mesmo GitHub Flow, com o PR sempre revisado por
outra pessoa antes do merge.</li>
<li><b>Open source</b> — GitHub Flow com <i>forks</i>: cada pessoa trabalha em
um fork e abre PR para o repositório principal.</li>
</ul>
<p>Evite o <b>Git Flow</b> clássico (com branches <code>develop</code>,
<code>release</code> e <code>hotfix</code>) a não ser que você mantenha várias
versões lançadas em paralelo — para começar, ele só atrapalha.</p>

<h3>O passo a passo recomendado</h3>
<ol>
<li><b>Mantenha a <code>main</code> estável.</b> Ela deve sempre poder ser
publicada/deployada; nada quebrado entra nela.</li>
<li><b>Crie uma branch por tarefa</b>, a partir da <code>main</code> atualizada
(ex.: <code>feat/login</code>, <code>fix/erro-no-login</code>).
<br><i>No Octano:</i> aba <b>Ramos</b> → criar branch.</li>
<li><b>Trabalhe em commits pequenos e frequentes</b>, cada um com uma mensagem
clara. Fica mais fácil revisar, achar erros e desfazer.
<br><i>No Octano:</i> aba <b>Alterações</b> → preparar (stage) e commitar.</li>
<li><b>Publique a branch</b> (push com <code>-u</code> na primeira vez).
<br><i>No Octano:</i> a barra sugere <b>“Publicar (push -u)”</b>.</li>
<li><b>Abra o Pull Request cedo</b>, mesmo como rascunho. É nele que o CI roda e
onde a mudança é discutida e revisada.
<br><i>No Octano:</i> a barra sugere <b>“Abrir PR”</b>.</li>
<li><b>Deixe o CI validar</b> (testes, lint, build) a cada push. Só avance com o
CI verde.
<br><i>No Octano:</i> a barra sugere <b>“Ver Workflows”</b> após o push.</li>
<li><b>Revise e faça o merge na <code>main</code></b> quando estiver verde e
aprovado. Prefira <i>squash</i> para um histórico limpo.
<br><i>No Octano:</i> aba <b>GitHub → Pull Requests</b> → mesclar.</li>
<li><b>Sincronize a <code>main</code> e apague a branch</b> já mesclada.
<br><i>No Octano:</i> após o merge, o app oferece atualizar e ver o histórico.</li>
<li><b>(Opcional) Faça o deploy a partir da <code>main</code></b>, de preferência
automatizado por um workflow.</li>
</ol>

<h3>Como o Octano te guia</h3>
<p>A <b>barra de próximo passo</b> (a faixa acima das abas) lê o estado do seu
repositório e sugere exatamente a próxima ação deste fluxo — commitar, publicar,
acompanhar o CI, abrir PR. Você não precisa decorar a ordem: é só seguir a
sugestão. Para desligar, use <b>Ver → “Sugerir próximos passos”</b>.</p>

<h3>No time (colaborativo): o que muda</h3>
<p>O esqueleto é o mesmo GitHub Flow; o que entra é a <b>sincronização com o
trabalho dos outros</b> e a <b>revisão</b>:</p>
<ul>
<li><b>Atualize antes de enviar.</b> Se o remoto tem commits novos (de colegas),
faça <code>pull</code> antes do <code>push</code> — o git recusa um push
desatualizado. <i>No Octano:</i> a barra sugere <b>“Atualizar (pull)”</b> quando
há commits novos no remoto.</li>
<li><b>Mantenha sua branch perto da <code>main</code>.</b> Enquanto seu PR está
aberto, a <code>main</code> anda. Traga a <code>main</code> para a sua branch de
tempos em tempos (merge ou rebase) para evitar um conflitão no fim.</li>
<li><b>Peça revisão e não mescle sozinho.</b> Marque revisores no PR; só faça o
merge depois de <b>aprovado</b> e com o <b>CI verde</b>. Em projetos sérios,
proteja a <code>main</code> (branch protection) exigindo revisão e CI.</li>
<li><b>Responda à revisão com novos commits.</b> Não abra outro PR: empurre
commits na mesma branch e o PR se atualiza sozinho.</li>
<li><b>Resolva conflitos cedo.</b> Quanto antes você integrar a <code>main</code>,
menores os conflitos. <i>No Octano:</i> conflitos aparecem no banner, com o
resolvedor dedicado.</li>
</ul>
<p><b>Merge ou rebase para trazer a <code>main</code>?</b> O <i>merge</i> é mais
seguro (preserva o histórico); o <i>rebase</i> deixa a história linear, mas só o
use em branch que é só sua.</p>

<h3>Regras de bolso</h3>
<ul>
<li>Um objetivo por branch; um assunto por commit.</li>
<li>Atualize (pull) a <code>main</code> antes de criar uma branch nova.</li>
<li>PR pequeno é revisado rápido e quebra menos.</li>
<li>Nunca reescreva o histórico de uma branch que outras pessoas já usam.</li>
</ul>
"""),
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

        ("config", "Primeiros passos e configuração", """
<h2>Configurar sua identidade (uma vez por máquina)</h2>
<p>Todo commit guarda quem foi o autor. Antes do primeiro commit, diga ao git
quem é você:</p>
<pre>git config --global user.name "Seu Nome"
git config --global user.email "voce@exemplo.com"
git config --global init.defaultBranch main   # nome do branch inicial
git config --list                             # mostra toda a configuração</pre>

<h2>Começar um repositório</h2>
<pre>git init                 # cria um repositório novo na pasta atual
git clone &lt;url&gt;          # baixa um repositório que já existe</pre>

<h2>Ignorar arquivos (.gitignore)</h2>
<p>No arquivo <code>.gitignore</code> você lista o que o git deve ignorar
(builds, segredos, caches). Um padrão por linha:</p>
<pre>*.log
.env
__pycache__/
dist/</pre>
<p><b>Parar de versionar algo que entrou por engano</b> (mantém no disco):</p>
<pre>git rm --cached arquivo-secreto</pre>
<p class="warn">Nunca versione senhas, tokens ou arquivos <code>.env</code>. Se
já subiu um segredo, troque-o: apagar do histórico não basta.</p>
<p class="tip">No app, use <b>Repositório → Abrir…</b> ou o seletor de projetos
para começar a trabalhar numa pasta.</p>
"""),

        ("dia-a-dia", "Comandos do dia a dia", """
<h2>O essencial</h2>
<p><b>Ver o que mudou:</b></p>
<pre>git status        # resumo do que mudou
git diff          # o que mudou, linha a linha
git diff --staged # o que já está preparado (vai no próximo commit)</pre>
<p><b>Salvar um trabalho (commit):</b></p>
<pre>git add arquivo.py      # marca um arquivo para o commit
git add .               # marca tudo que mudou
git add -p              # escolhe pedaço por pedaço o que entra
git commit -m "mensagem clara do que fez"</pre>
<p><b>Enviar e receber do servidor:</b></p>
<pre>git push          # envia seus commits para o GitHub
git fetch         # verifica novidades no servidor (sem mesclar)
git pull          # traz e mescla as novidades</pre>
<p><b>Olhar o histórico e detalhes:</b></p>
<pre>git log --oneline --graph   # lista enxuta dos commits
git show &lt;hash&gt;              # vê um commit específico (mensagem + mudanças)</pre>
<p class="tip">No app você faz tudo isso pelos botões — os comandos aparecem na
aba <b>Registro</b> para você aprender o que foi executado.</p>
"""),

        ("branches", "Branches (ramos)", """
<h2>Trabalhando com branches</h2>
<pre>git branch                 # lista os branches locais
git branch -a              # inclui também os branches remotos
git switch nome            # troca para um branch existente
git switch -c novo-nome    # cria e já troca para um branch novo
git branch -m novo-titulo  # renomeia o branch atual
git branch -d nome         # apaga um branch já mesclado
git branch -D nome         # força apagar (mesmo sem merge)
git branch --merged        # lista os já mesclados no branch atual</pre>
<p><b>Por que usar:</b> cada tarefa (uma correção, uma funcionalidade) em seu
próprio branch mantém o <code>main</code> estável. Quando termina, você
<b>mescla</b> (merge) de volta.</p>
<pre>git switch main
git merge minha-tarefa     # traz o trabalho de 'minha-tarefa' para 'main'</pre>
<p><b>Publicar um branch novo</b> no servidor:</p>
<pre>git push -u origin minha-tarefa   # publica e passa a acompanhá-lo</pre>
<p class="warn">Se a mesma parte de um arquivo mudou nos dois branches, o merge
para com um <b>conflito</b> — veja o tópico "Conflitos de merge".</p>
<p class="tip">No app, troque de branch pelo botão no rodapé e gerencie tudo na
aba <b>Ramos</b>.</p>
"""),

        ("tags", "Tags e versões", """
<h2>Marcar versões</h2>
<p>Uma <b>tag</b> é um marcador fixo apontando para um commit — geralmente uma
versão publicada (v1.0.0).</p>
<pre>git tag                                # lista as tags
git tag v1.0.0                         # cria uma tag leve no commit atual
git tag -a v1.0.0 -m "Versão 1.0.0"    # tag anotada (com mensagem, data e autor)
git show v1.0.0                        # mostra a que commit a tag aponta
git tag -d v1.0.0                      # apaga uma tag local</pre>

<h2>Publicar tags</h2>
<pre>git push origin v1.0.0            # envia uma tag específica
git push --tags                  # envia todas as tags
git push origin --delete v1.0.0  # apaga a tag no servidor</pre>

<p><b>Com o gh</b>, dá para criar um <i>release</i> a partir da tag:</p>
<pre>gh release create v1.0.0 --title "Versão 1.0.0" --notes "Novidades…"</pre>
<p class="tip">No app, as tags aparecem na aba <b>Ramos</b>.</p>
"""),

        ("inspecionar", "Inspecionar e comparar", """
<h2>Ver o histórico com detalhe</h2>
<pre>git log --oneline --graph --all   # mapa de todos os branches
git log -p arquivo.py             # histórico com as mudanças de um arquivo
git log --author="Nome"           # commits de um autor
git log --since="2 weeks ago"     # por período
git log -S "texto"                # commits que adicionaram/removeram um texto</pre>

<h2>Quem mudou cada linha</h2>
<pre>git blame arquivo.py          # autor e commit de cada linha
git show &lt;hash&gt;:arquivo.py    # como o arquivo estava num commit</pre>

<h2>Comparar</h2>
<pre>git diff                      # trabalho vs. stage
git diff --staged             # stage vs. último commit
git diff main..minha-branch   # diferença entre dois branches
git diff &lt;hashA&gt; &lt;hashB&gt;       # entre dois commits</pre>
<p class="tip">No app, a aba <b>Histórico</b> lista os commits e mostra o diff ao
selecionar um deles.</p>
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

<p><b>Apagar arquivos não rastreados</b> (novos, que o git ainda não acompanha):</p>
<pre>git clean -n      # ensaio: mostra o que seria apagado
git clean -fd     # apaga de fato arquivos e pastas não rastreados</pre>
<p class="warn">O <code>clean</code> remove arquivos que nunca entraram no git —
não há volta pelo reflog.</p>

<p><b>Reverter um commit já publicado</b> (cria um commit que o anula — seguro
para trabalho compartilhado):</p>
<pre>git revert &lt;hash-do-commit&gt;</pre>

<p><b>Perdeu algo?</b> O git guarda um histórico de onde você esteve:</p>
<pre>git reflog        # ache o hash anterior e volte com git reset/checkout</pre>
<p class="tip">Enquanto não fez <code>push</code>, quase tudo é local e
reversível.</p>
"""),

        ("rebase", "Rebase e cherry-pick", """
<h2>Rebase: reaplicar seus commits sobre uma base nova</h2>
<p>Deixa o histórico mais linear do que o merge. Útil para atualizar seu branch
com o <code>main</code> antes de abrir um PR.</p>
<pre>git switch minha-branch
git rebase main           # reaplica seus commits a partir do topo do main</pre>
<p>Se aparecer conflito, resolva os arquivos e então:</p>
<pre>git add arquivo-resolvido
git rebase --continue     # segue para o próximo commit
git rebase --abort        # desiste e volta ao estado anterior</pre>

<h2>Rebase interativo: reorganizar commits</h2>
<pre>git rebase -i HEAD~3      # mexe nos 3 últimos commits</pre>
<p>Você pode reordenar, <b>juntar (squash)</b>, reescrever mensagens
(<b>reword</b>) ou remover commits.</p>

<h2>Cherry-pick: trazer um commit específico</h2>
<pre>git cherry-pick &lt;hash&gt;    # aplica aquele commit no branch atual</pre>

<p class="warn">Não faça rebase de commits já publicados e compartilhados —
isso reescreve o histórico e atrapalha quem já baixou. Para trabalho
compartilhado, prefira <code>merge</code>/<code>revert</code>.</p>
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
<pre>git stash                   # guarda as mudanças atuais
git stash -u                # inclui também arquivos novos (não rastreados)
git stash push -m "wip: login"   # guarda com um rótulo
git stash list              # vê o que está guardado
git stash show -p stash@{0} # vê o conteúdo de um stash
git stash apply             # devolve as mudanças (e mantém na pilha)
git stash pop               # devolve e remove da pilha
git stash drop stash@{0}    # descarta um stash específico
git stash branch nome       # cria um branch a partir de um stash</pre>
<p class="tip">Útil para dar um <code>pull</code> ou trocar de branch no meio de
um trabalho inacabado.</p>
"""),

        ("remoto", "Remoto e GitHub", """
<h2>Conectar com o GitHub</h2>
<pre>git clone &lt;url&gt;                 # baixa um repositório existente
git remote -v                     # mostra os remotos configurados
git remote add origin &lt;url&gt;      # conecta a um repositório remoto
git remote set-url origin &lt;url&gt;  # troca a URL do remoto
git fetch --prune                 # busca e limpa branches remotos que sumiram
git push -u origin meu-branch     # publica um branch novo pela 1ª vez
git pull --rebase                 # traz e reaplica seus commits por cima</pre>
<p class="tip">Em <b>Conta → Configurar token do GitHub…</b> você conecta sua
conta sem usar o terminal. Para os comandos do GitHub CLI, veja o tópico
<b>"GitHub pelo terminal (gh)"</b>.</p>
"""),

        ("gh", "GitHub pelo terminal (gh)", """
<h2>Autenticação</h2>
<pre>gh auth login          # conecta sua conta (ou use "Configurar token" no app)
gh auth status         # mostra quem está autenticado</pre>

<h2>Repositórios</h2>
<pre>gh repo create nome --public   # cria um repositório novo
gh repo clone dono/nome        # clona
gh repo view --web             # abre o repositório no navegador
gh repo fork                   # cria um fork</pre>

<h2>Pull requests</h2>
<pre>gh pr create              # abre um PR a partir do branch atual
gh pr list                # lista os PRs
gh pr status              # situação dos seus PRs
gh pr view &lt;n&gt; --web      # abre um PR no navegador
gh pr checkout &lt;n&gt;        # baixa o branch de um PR
gh pr diff &lt;n&gt;            # vê o diff do PR
gh pr merge &lt;n&gt;           # faz o merge do PR</pre>

<h2>Issues</h2>
<pre>gh issue create
gh issue list
gh issue view &lt;n&gt;
gh issue close &lt;n&gt;</pre>

<h2>GitHub Actions (workflows)</h2>
<pre>gh run list               # últimas execuções
gh run view &lt;id&gt;          # detalhes de uma execução
gh run watch &lt;id&gt;         # acompanha ao vivo
gh workflow run nome.yml  # dispara um workflow manualmente</pre>

<h2>Releases e gists</h2>
<pre>gh release create v1.0.0 --notes "Novidades…"
gh release list
gh gist create arquivo.txt</pre>
<p class="tip">No app, as abas <b>Pull requests</b>, <b>Issues</b> e <b>Ações</b>
usam esses comandos por baixo — os botões fazem o trabalho por você.</p>
"""),

        ("referencia", "Referência rápida", """
<h2>Verificar</h2>
<pre>git status              # o que mudou
git diff                # mudanças não preparadas
git diff --staged       # mudanças preparadas
git log --oneline       # histórico enxuto</pre>

<h2>Salvar</h2>
<pre>git add &lt;arq&gt; | .        # preparar
git commit -m "msg"     # commitar
git commit --amend      # corrigir o último</pre>

<h2>Branches</h2>
<pre>git switch &lt;nome&gt;        # trocar
git switch -c &lt;nome&gt;     # criar e trocar
git merge &lt;nome&gt;         # mesclar em
git branch -d &lt;nome&gt;     # apagar</pre>

<h2>Sincronizar</h2>
<pre>git fetch               # buscar (sem mesclar)
git pull                # buscar e mesclar
git push                # enviar
git push -u origin &lt;b&gt;  # publicar branch novo</pre>

<h2>Desfazer</h2>
<pre>git restore &lt;arq&gt;            # descartar mudanças
git restore --staged &lt;arq&gt;   # tirar do stage
git reset --soft HEAD~1      # desfazer commit (mantém mudanças)
git revert &lt;hash&gt;            # anular commit publicado</pre>

<h2>Guardar e inspecionar</h2>
<pre>git stash / git stash pop
git show &lt;hash&gt;
git blame &lt;arq&gt;
git tag -a v1.0.0 -m "…"</pre>
<p class="tip">Precisa de detalhe sobre algum comando? Use o campo de busca à
esquerda para achar o tópico certo.</p>
"""),

        ("glossario", "Glossário", """
<h2>Termos que aparecem o tempo todo</h2>
<ul>
<li><b>commit</b> — uma "foto" salva do projeto, com mensagem.</li>
<li><b>branch</b> — uma linha de trabalho paralela.</li>
<li><b>HEAD</b> — onde você está agora (normalmente o último commit do branch
atual).</li>
<li><b>detached HEAD</b> — quando você está num commit avulso, fora de um
branch.</li>
<li><b>stage / index</b> — o que está marcado para o próximo commit.</li>
<li><b>remoto / origin</b> — a cópia no servidor (GitHub).</li>
<li><b>upstream / tracking</b> — o branch remoto que o seu branch local
acompanha.</li>
<li><b>clone</b> — cópia local completa de um repositório remoto.</li>
<li><b>fork</b> — sua cópia, no GitHub, de um repositório de outra pessoa.</li>
<li><b>merge</b> — juntar o trabalho de um branch em outro.</li>
<li><b>fast-forward</b> — merge sem commit extra, quando basta avançar o
ponteiro.</li>
<li><b>rebase</b> — reaplicar seus commits sobre outra base (histórico mais
linear).</li>
<li><b>squash</b> — juntar vários commits em um só.</li>
<li><b>cherry-pick</b> — copiar um commit específico para o branch atual.</li>
<li><b>tag</b> — um marcador fixo num commit, geralmente para versões
(v1.0.0).</li>
<li><b>pull / PR (pull request)</b> — <code>pull</code> traz e junta; um PR é o
pedido, no GitHub, para mesclar seu branch.</li>
<li><b>fetch</b> — baixar novidades do remoto sem mexer no seu trabalho.</li>
<li><b>conflito</b> — quando o git precisa que você escolha entre duas versões
da mesma parte do arquivo.</li>
<li><b>stash</b> — gaveta temporária para mudanças não commitadas.</li>
</ul>
"""),
    ]


def _topics_en() -> list[tuple[str, str, str]]:
    """Devolve os tópicos do guia em inglês."""
    return [
        ("fluxo", "Recommended development flow", """
<h2>A simple path from scratch to deploy</h2>
<p>Git and GitHub have a well-established working pattern. For most projects —
and especially when you develop <b>on your own</b> or start a <b>platform from
scratch</b> — the simplest, most direct and recommended flow is <b>GitHub
Flow</b>: the <code>main</code> branch stays always stable, and each task is born
and dies on its own branch.</p>

<h3>Which flow to use in your case</h3>
<ul>
<li><b>Solo / platform from scratch</b> — <b>GitHub Flow</b> (below). Simple and
enough. You can even commit straight to <code>main</code> at first, but adopting
branch + PR early gives you a clean history, CI and a chance to review before
merging.</li>
<li><b>Small team</b> — the same GitHub Flow, with the PR always reviewed by
someone else before the merge.</li>
<li><b>Open source</b> — GitHub Flow with <i>forks</i>: each person works on a
fork and opens a PR to the main repository.</li>
</ul>
<p>Avoid classic <b>Git Flow</b> (with <code>develop</code>, <code>release</code>
and <code>hotfix</code> branches) unless you maintain several released versions
in parallel — to get started, it only gets in the way.</p>

<h3>The recommended step by step</h3>
<ol>
<li><b>Keep <code>main</code> stable.</b> It must always be publishable/
deployable; nothing broken goes into it.</li>
<li><b>Create one branch per task</b>, from an up-to-date <code>main</code>
(e.g. <code>feat/login</code>, <code>fix/login-error</code>).
<br><i>In Octano:</i> <b>Branches</b> tab → create branch.</li>
<li><b>Work in small, frequent commits</b>, each with a clear message. Easier to
review, to find bugs and to undo.
<br><i>In Octano:</i> <b>Changes</b> tab → stage and commit.</li>
<li><b>Publish the branch</b> (push with <code>-u</code> the first time).
<br><i>In Octano:</i> the bar suggests <b>“Publish (push -u)”</b>.</li>
<li><b>Open the Pull Request early</b>, even as a draft. It is where CI runs and
where the change is discussed and reviewed.
<br><i>In Octano:</i> the bar suggests <b>“Open PR”</b>.</li>
<li><b>Let CI validate</b> (tests, lint, build) on every push. Only move on with
CI green.
<br><i>In Octano:</i> the bar suggests <b>“View Workflows”</b> after the push.</li>
<li><b>Review and merge into <code>main</code></b> once it is green and approved.
Prefer <i>squash</i> for a clean history.
<br><i>In Octano:</i> <b>GitHub → Pull Requests</b> tab → merge.</li>
<li><b>Sync <code>main</code> and delete the merged branch</b>.
<br><i>In Octano:</i> after the merge, the app offers to update and view history.</li>
<li><b>(Optional) Deploy from <code>main</code></b>, ideally automated by a
workflow.</li>
</ol>

<h3>How Octano guides you</h3>
<p>The <b>next-step bar</b> (the strip above the tabs) reads your repository
state and suggests exactly the next action of this flow — commit, publish, watch
CI, open PR. You don't need to memorize the order: just follow the suggestion.
To turn it off, use <b>View → “Suggest next steps”</b>.</p>

<h3>On a team (collaborative): what changes</h3>
<p>The skeleton is the same GitHub Flow; what gets added is <b>syncing with
other people's work</b> and <b>review</b>:</p>
<ul>
<li><b>Update before you push.</b> If the remote has new commits (from
teammates), <code>pull</code> before <code>push</code> — git rejects an
out-of-date push. <i>In Octano:</i> the bar suggests <b>“Update (pull)”</b> when
there are new commits on the remote.</li>
<li><b>Keep your branch close to <code>main</code>.</b> While your PR is open,
<code>main</code> moves on. Bring <code>main</code> into your branch now and then
(merge or rebase) to avoid a big conflict at the end.</li>
<li><b>Ask for review and don't merge alone.</b> Request reviewers on the PR;
only merge once <b>approved</b> and with <b>CI green</b>. On serious projects,
protect <code>main</code> (branch protection) requiring review and CI.</li>
<li><b>Answer the review with new commits.</b> Don't open another PR: push
commits to the same branch and the PR updates itself.</li>
<li><b>Resolve conflicts early.</b> The sooner you integrate <code>main</code>,
the smaller the conflicts. <i>In Octano:</i> conflicts show in the banner, with
the dedicated resolver.</li>
</ul>
<p><b>Merge or rebase to bring in <code>main</code>?</b> <i>Merge</i> is safer
(it preserves history); <i>rebase</i> keeps history linear, but only use it on a
branch that is yours alone.</p>

<h3>Rules of thumb</h3>
<ul>
<li>One goal per branch; one topic per commit.</li>
<li>Pull <code>main</code> before creating a new branch.</li>
<li>A small PR is reviewed fast and breaks less.</li>
<li>Never rewrite the history of a branch other people already use.</li>
</ul>
"""),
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

        ("config", "Getting started & setup", """
<h2>Set your identity (once per machine)</h2>
<p>Every commit records who the author was. Before your first commit, tell git
who you are:</p>
<pre>git config --global user.name "Your Name"
git config --global user.email "you@example.com"
git config --global init.defaultBranch main   # name of the initial branch
git config --list                             # shows all configuration</pre>

<h2>Start a repository</h2>
<pre>git init                 # creates a new repository in the current folder
git clone &lt;url&gt;          # downloads a repository that already exists</pre>

<h2>Ignore files (.gitignore)</h2>
<p>In the <code>.gitignore</code> file you list what git should ignore (builds,
secrets, caches). One pattern per line:</p>
<pre>*.log
.env
__pycache__/
dist/</pre>
<p><b>Stop tracking something committed by mistake</b> (keeps it on disk):</p>
<pre>git rm --cached secret-file</pre>
<p class="warn">Never commit passwords, tokens or <code>.env</code> files. If you
already pushed a secret, rotate it: deleting it from history is not enough.</p>
<p class="tip">In the app, use <b>Repository → Open…</b> or the project picker to
start working on a folder.</p>
"""),

        ("dia-a-dia", "Everyday commands", """
<h2>The essentials</h2>
<p><b>See what changed:</b></p>
<pre>git status        # summary of what changed
git diff          # what changed, line by line
git diff --staged # what is already staged (goes in the next commit)</pre>
<p><b>Save your work (commit):</b></p>
<pre>git add file.py         # marks a file for the commit
git add .               # marks everything that changed
git add -p              # pick hunk by hunk what goes in
git commit -m "clear message about what you did"</pre>
<p><b>Send and receive from the server:</b></p>
<pre>git push          # sends your commits to GitHub
git fetch         # checks for news on the server (without merging)
git pull          # brings and merges the news</pre>
<p><b>Look at the history and details:</b></p>
<pre>git log --oneline --graph   # compact list of commits
git show &lt;hash&gt;              # see a specific commit (message + changes)</pre>
<p class="tip">In the app you do all this with buttons — the commands show up in
the <b>Log</b> tab so you learn what was run.</p>
"""),

        ("branches", "Branches", """
<h2>Working with branches</h2>
<pre>git branch                 # lists local branches
git branch -a              # also includes remote branches
git switch name            # switches to an existing branch
git switch -c new-name     # creates and switches to a new branch
git branch -m new-title    # renames the current branch
git branch -d name         # deletes a branch already merged
git branch -D name         # force-deletes (even if not merged)
git branch --merged        # lists those already merged into the current one</pre>
<p><b>Why use them:</b> keeping each task (a fix, a feature) on its own branch
keeps <code>main</code> stable. When you finish, you <b>merge</b> it back.</p>
<pre>git switch main
git merge my-task          # brings the work of 'my-task' into 'main'</pre>
<p><b>Publish a new branch</b> to the server:</p>
<pre>git push -u origin my-task   # publishes it and starts tracking it</pre>
<p class="warn">If the same part of a file changed on both branches, the merge
stops with a <b>conflict</b> — see the "Merge conflicts" topic.</p>
<p class="tip">In the app, switch branches with the button in the footer and
manage everything on the <b>Branches</b> tab.</p>
"""),

        ("tags", "Tags & releases", """
<h2>Mark versions</h2>
<p>A <b>tag</b> is a fixed marker pointing to a commit — usually a published
version (v1.0.0).</p>
<pre>git tag                                # lists the tags
git tag v1.0.0                         # creates a lightweight tag on the current commit
git tag -a v1.0.0 -m "Version 1.0.0"   # annotated tag (with message, date and author)
git show v1.0.0                        # shows which commit the tag points to
git tag -d v1.0.0                      # deletes a local tag</pre>

<h2>Publish tags</h2>
<pre>git push origin v1.0.0            # sends a specific tag
git push --tags                  # sends all tags
git push origin --delete v1.0.0  # deletes the tag on the server</pre>

<p><b>With gh</b>, you can create a release from the tag:</p>
<pre>gh release create v1.0.0 --title "Version 1.0.0" --notes "What's new…"</pre>
<p class="tip">In the app, tags show up on the <b>Branches</b> tab.</p>
"""),

        ("inspecionar", "Inspect & compare", """
<h2>See the history in detail</h2>
<pre>git log --oneline --graph --all   # map of all branches
git log -p file.py                # history with a file's changes
git log --author="Name"           # commits by an author
git log --since="2 weeks ago"     # by period
git log -S "text"                 # commits that added/removed some text</pre>

<h2>Who changed each line</h2>
<pre>git blame file.py          # author and commit of each line
git show &lt;hash&gt;:file.py    # how the file looked at a commit</pre>

<h2>Compare</h2>
<pre>git diff                     # working tree vs. stage
git diff --staged            # stage vs. last commit
git diff main..my-branch     # difference between two branches
git diff &lt;hashA&gt; &lt;hashB&gt;      # between two commits</pre>
<p class="tip">In the app, the <b>History</b> tab lists the commits and shows the
diff when you select one.</p>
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

<p><b>Delete untracked files</b> (new ones git is not tracking yet):</p>
<pre>git clean -n      # dry run: shows what would be deleted
git clean -fd     # actually deletes untracked files and folders</pre>
<p class="warn"><code>clean</code> removes files that never entered git — there
is no way back through the reflog.</p>

<p><b>Revert an already published commit</b> (creates a commit that cancels it —
safe for shared work):</p>
<pre>git revert &lt;commit-hash&gt;</pre>

<p><b>Lost something?</b> git keeps a history of where you have been:</p>
<pre>git reflog        # find the previous hash and go back with git reset/checkout</pre>
<p class="tip">As long as you have not done a <code>push</code>, almost everything
is local and reversible.</p>
"""),

        ("rebase", "Rebase & cherry-pick", """
<h2>Rebase: reapply your commits onto a new base</h2>
<p>Keeps the history more linear than a merge. Handy to update your branch with
<code>main</code> before opening a PR.</p>
<pre>git switch my-branch
git rebase main           # reapplies your commits on top of main</pre>
<p>If a conflict shows up, resolve the files and then:</p>
<pre>git add resolved-file
git rebase --continue     # moves on to the next commit
git rebase --abort        # gives up and returns to the previous state</pre>

<h2>Interactive rebase: reorganize commits</h2>
<pre>git rebase -i HEAD~3      # works on the last 3 commits</pre>
<p>You can reorder, <b>squash</b> (join), <b>reword</b> messages or remove
commits.</p>

<h2>Cherry-pick: bring a specific commit</h2>
<pre>git cherry-pick &lt;hash&gt;    # applies that commit on the current branch</pre>

<p class="warn">Do not rebase commits that are already published and shared —
it rewrites history and disrupts anyone who already pulled. For shared work,
prefer <code>merge</code>/<code>revert</code>.</p>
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
<pre>git stash                   # shelves the current changes
git stash -u                # also includes new (untracked) files
git stash push -m "wip: login"   # shelves with a label
git stash list              # shows what is shelved
git stash show -p stash@{0} # shows a stash's contents
git stash apply             # brings the changes back (and keeps them on the stack)
git stash pop               # brings them back and removes from the stack
git stash drop stash@{0}    # discards a specific stash
git stash branch name       # creates a branch from a stash</pre>
<p class="tip">Useful for doing a <code>pull</code> or switching branches in the
middle of unfinished work.</p>
"""),

        ("remoto", "Remotes & GitHub", """
<h2>Connecting with GitHub</h2>
<pre>git clone &lt;url&gt;                 # downloads an existing repository
git remote -v                     # shows the configured remotes
git remote add origin &lt;url&gt;      # connects to a remote repository
git remote set-url origin &lt;url&gt;  # changes the remote's URL
git fetch --prune                 # fetches and prunes remote branches that are gone
git push -u origin my-branch      # publishes a new branch for the 1st time
git pull --rebase                 # brings and reapplies your commits on top</pre>
<p class="tip">In <b>Account → Configure GitHub token…</b> you connect your
account without using the terminal. For the GitHub CLI commands, see the
<b>"GitHub from the terminal (gh)"</b> topic.</p>
"""),

        ("gh", "GitHub from the terminal (gh)", """
<h2>Authentication</h2>
<pre>gh auth login          # connects your account (or use "Configure token" in the app)
gh auth status         # shows who is authenticated</pre>

<h2>Repositories</h2>
<pre>gh repo create name --public   # creates a new repository
gh repo clone owner/name       # clones
gh repo view --web             # opens the repository in the browser
gh repo fork                   # creates a fork</pre>

<h2>Pull requests</h2>
<pre>gh pr create              # opens a PR from the current branch
gh pr list                # lists PRs
gh pr status              # status of your PRs
gh pr view &lt;n&gt; --web      # opens a PR in the browser
gh pr checkout &lt;n&gt;        # checks out a PR's branch
gh pr diff &lt;n&gt;            # sees the PR's diff
gh pr merge &lt;n&gt;           # merges the PR</pre>

<h2>Issues</h2>
<pre>gh issue create
gh issue list
gh issue view &lt;n&gt;
gh issue close &lt;n&gt;</pre>

<h2>GitHub Actions (workflows)</h2>
<pre>gh run list               # latest runs
gh run view &lt;id&gt;          # details of a run
gh run watch &lt;id&gt;         # follows it live
gh workflow run name.yml  # triggers a workflow manually</pre>

<h2>Releases and gists</h2>
<pre>gh release create v1.0.0 --notes "What's new…"
gh release list
gh gist create file.txt</pre>
<p class="tip">In the app, the <b>Pull requests</b>, <b>Issues</b> and
<b>Actions</b> tabs use these commands under the hood — the buttons do the work
for you.</p>
"""),

        ("referencia", "Quick reference", """
<h2>Check</h2>
<pre>git status              # what changed
git diff                # unstaged changes
git diff --staged       # staged changes
git log --oneline       # compact history</pre>

<h2>Save</h2>
<pre>git add &lt;file&gt; | .       # stage
git commit -m "msg"     # commit
git commit --amend      # fix the last one</pre>

<h2>Branches</h2>
<pre>git switch &lt;name&gt;        # switch
git switch -c &lt;name&gt;     # create and switch
git merge &lt;name&gt;         # merge into
git branch -d &lt;name&gt;     # delete</pre>

<h2>Sync</h2>
<pre>git fetch               # fetch (without merging)
git pull                # fetch and merge
git push                # push
git push -u origin &lt;b&gt;  # publish a new branch</pre>

<h2>Undo</h2>
<pre>git restore &lt;file&gt;           # discard changes
git restore --staged &lt;file&gt;  # unstage
git reset --soft HEAD~1      # undo commit (keep changes)
git revert &lt;hash&gt;            # cancel a published commit</pre>

<h2>Shelve and inspect</h2>
<pre>git stash / git stash pop
git show &lt;hash&gt;
git blame &lt;file&gt;
git tag -a v1.0.0 -m "…"</pre>
<p class="tip">Need detail on a command? Use the search box on the left to find
the right topic.</p>
"""),

        ("glossario", "Glossary", """
<h2>Terms that show up all the time</h2>
<ul>
<li><b>commit</b> — a saved "snapshot" of the project, with a message.</li>
<li><b>branch</b> — a parallel line of work.</li>
<li><b>HEAD</b> — where you are now (usually the last commit of the current
branch).</li>
<li><b>detached HEAD</b> — when you are on a loose commit, outside a branch.</li>
<li><b>stage / index</b> — what is marked for the next commit.</li>
<li><b>remote / origin</b> — the copy on the server (GitHub).</li>
<li><b>upstream / tracking</b> — the remote branch your local branch
follows.</li>
<li><b>clone</b> — a full local copy of a remote repository.</li>
<li><b>fork</b> — your own copy, on GitHub, of someone else's repository.</li>
<li><b>merge</b> — joining the work of one branch into another.</li>
<li><b>fast-forward</b> — a merge with no extra commit, when it is enough to move
the pointer forward.</li>
<li><b>rebase</b> — reapplying your commits onto another base (more linear
history).</li>
<li><b>squash</b> — joining several commits into one.</li>
<li><b>cherry-pick</b> — copying a specific commit onto the current branch.</li>
<li><b>tag</b> — a fixed marker on a commit, usually for versions (v1.0.0).</li>
<li><b>pull / PR (pull request)</b> — <code>pull</code> brings and joins; a PR is
the request, on GitHub, to merge your branch.</li>
<li><b>fetch</b> — downloading news from the remote without touching your
work.</li>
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
    """Guia do Git offline, com busca e tópicos explicativos."""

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
        """Filtra os tópicos pela busca e repovoa a lista."""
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
        """Exibe o conteúdo do tópico selecionado."""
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
