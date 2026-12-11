(function () {
  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  const themeLabel = document.getElementById("themeLabel");
  const sunIcon = document.getElementById("themeIconSun");
  const moonIcon = document.getElementById("themeIconMoon");
  const langBtn = document.getElementById("langToggle");
  const langLabel = document.getElementById("langLabel");

  const previewImg = document.getElementById("previewImage");
  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightboxImg");
  const lightboxClose = document.getElementById("lightboxClose");

  // English comes from the markup; these are texts that are not in the page,
  // plus the Portuguese translation.
  const extra = {
    en: { themeLight: "Light", themeDark: "Dark", btnCopied: "Copied" },
    pt: { themeLight: "Claro", themeDark: "Escuro", btnCopied: "Copiado" }
  };

  const pt = {
    panelBadge: "KDE Plasma",
    navFeatures: "Recursos",
    navWorkflow: "Fluxo",
    navScreens: "Telas",
    navInstall: "Instalar",
    navApps: "Mais apps",
    heroKicker: "Aplicativo para KDE Plasma · v1.1.0",
    heroTitle: "Git e o GitHub CLI, em uma janela nativa do Plasma",
    heroLead: "Um gerenciador de git e GitHub para desktop, feito com Python e PySide6 (Qt 6). Veja o repositório de relance, prepare mudanças trecho a trecho, leia diffs por palavra, acompanhe o grafo de histórico, gerencie ramos, tags e stashes, resolva conflitos de merge em três vias, rode comandos num terminal embutido e controle o GitHub pelo gh oficial. Toda ação é um comando git ou gh real, executado como você, com registro completo.",
    ctaGet: "Obter o Octano",
    ctaSource: "Código-fonte",
    chipDiffs: "Diffs por trecho e por palavra",
    chipConflict: "Resolução de conflitos em três vias",
    chipTray: "Bandeja e notificações",
    tabOverview: "Visão geral",
    tabChanges: "Alterações",
    tabHistory: "Histórico",
    tabBranches: "Ramos",
    zoomHint: "Clique para ampliar",
    featEyebrow: "Tudo em um só lugar",
    featTitle: "Todo o seu fluxo de git numa interface Plasma limpa",
    featSub: "Projetado para parecer parte nativa do Plasma, respeitando tema, esquema de cores Breeze, fontes e ícones, no claro e no escuro.",
    f1Title: "Visão Geral de Relance",
    f1Desc: "Branch, upstream e HEAD, badges de itens pendentes, stashes, tags e último fetch, ao lado dos commits e da prévia do que será enviado. Uma barra de próximo passo guia você entre commitar, atualizar, enviar, acompanhar workflow e abrir PR.",
    f2Title: "Preparação e Diffs Finos",
    f2Desc: "Prepare e desfaça arquivos inteiros ou trechos isolados, descarte com segurança e leia diffs unificados ou lado a lado, com destaque por palavra e opções de espaços em branco. Faça commit com amend, sign-off ou sem hooks, e Commit & Push em um passo.",
    f3Title: "Grafo de Histórico",
    f3Desc: "Percorra o grafo de commits com autores, datas e referências. Abra qualquer commit para ver o diff e faça checkout, cherry-pick, revert, tag ou reset a partir do log.",
    f4Title: "Ramos, Tags e Stashes",
    f4Desc: "Ramos locais e remotos, tags e stashes numa só árvore com menus de contexto ricos. Crie a partir de qualquer base, renomeie, exclua, mescle, faça rebase, push e defina upstream; faça stash antes do pull, aplique, pop ou descarte — com confirmação antes de qualquer ação destrutiva.",
    f5Title: "Terminal e Registro de Comandos",
    f5Desc: "Um terminal interativo de verdade com cores ANSI dentro da janela para o que os painéis não cobrem, e um registro que guarda cada comando git e gh que o Octano executa, com saída, código de saída e tempo.",
    f6Title: "GitHub, via gh",
    f6Desc: "Entre com o GitHub CLI oficial, navegue e clone em Meus Repositórios, abra PRs e issues, acompanhe workflows (em execução no topo) e minimize para a bandeja com sync multi-repo sob demanda ou periódico.",
    trustEyebrow: "Sobre git puro",
    trustTitle: "Poderoso e honesto sobre o que executa",
    trustSub: "O Octano é uma face amigável sobre o git e o gh — nunca uma caixa-preta.",
    t1Title: "Resolução de Conflitos em Três Vias",
    t1Desc: "Quando um merge ou rebase para com conflitos, o Octano percorre cada arquivo bloco a bloco, mostrando <strong>o seu</strong>, <strong>o deles</strong> e a <strong>base</strong> comum. Mantenha um lado, use ambos ou edite o resultado, com um modo de foco para um conflito por vez — depois prepare e continue.",
    t2Title: "Toda Ação É um Comando Real",
    t2Desc: "Nada é simulado. Cada botão executa o mesmo comando <code>git</code> ou <code>gh</code> que você digitaria, como o seu usuário, e a aba <strong>Registro</strong> guarda todo o histórico com saída, códigos de saída e tempo, para você sempre saber exatamente o que aconteceu.",
    t3Title: "Sua Conta, Sua Máquina",
    t3Desc: "O Octano não mantém conta própria e fala com o GitHub apenas pelo <code>gh</code>, com a sua autenticação já existente. Ele guarda apenas seus repositórios recentes e preferências localmente; nada sai do seu computador além do que o <code>git</code> e o <code>gh</code> já fazem.",
    scrEyebrow: "Mais telas",
    scrTitle: "Um olhar mais de perto",
    scrSub: "Clique em qualquer captura para ampliar. Elas seguem o tema claro ou escuro que você escolher no topo.",
    winChanges: "Octano — Alterações",
    winHistory: "Octano — Histórico",
    winTerminal: "Octano — Terminal",
    s1Title: "Preparação e diffs",
    s1Desc: "Preparação por trecho com destaque por palavra e caixa de commit.",
    s2Title: "Grafo de histórico",
    s2Desc: "Autores, datas e referências; abra um commit para ver o diff.",
    s3Title: "Terminal integrado",
    s3Desc: "Um shell de verdade na janela para o que os painéis não cobrem.",
    compatEyebrow: "Compatibilidade",
    compatTitle: "Feito para o Plasma no Linux",
    cColComponent: "Camada / Integração",
    cColDetails: "Suporte",
    cRowDesktopLabel: "Desktop",
    cRowDesktop: "KDE Plasma com Breeze e o seu esquema de cores. Também roda em outros desktops, seguindo o tema Qt ativo.",
    cRowToolkitLabel: "Base",
    cRowToolkitVal: "Python &ge; 3.10 e <code>PySide6</code> (Qt 6). Sem necessidade de compilador.",
    cRowToolsLabel: "Ferramentas",
    cRowToolsVal: "<code>git</code> para tudo local; o GitHub CLI (<code>gh</code>) é opcional e só é necessário para a aba do GitHub.",
    cRowDistroLabel: "Distribuições",
    cRowDistroVal: "Qualquer Linux com Python 3.10+ e PySide6. O instalador configura tudo para o seu usuário, sem sudo, adicionando entrada de menu e ícone.",
    cRowLangLabel: "Idiomas",
    cRowLangVal: "Segue o idioma do sistema: inglês e português do Brasil (<code>pt_BR</code>).",
    cRowLicLabel: "Licença",
    cRowLicVal: "Livre e de código aberto sob a licença <strong>MIT</strong> — use, estude, altere e compartilhe.",
    instEyebrow: "Instalar",
    instTitle: "Instale o Octano no seu sistema",
    instSub: "O Octano é um app em Python/PySide6. Escolha o instalador, uma instalação isolada com pipx, ou rode direto do código-fonte.",
    tabInstaller: "Instalador (recomendado)",
    tabSource: "Do código-fonte",
    scriptTitle: "install.sh (por usuário, sem sudo)",
    scriptNote: "Clona o repositório e executa o <code>install.sh</code>, que instala o Octano para o seu usuário (via pipx ou pip) e adiciona o comando <code>octano</code>, uma entrada de menu e um ícone. Ele <strong>nunca executa sudo</strong>. Precisa de Python 3.10+ e PySide6.",
    btnCopy: "Copiar",
    scriptFoot: "Remova depois com <code>./uninstall.sh</code>.",
    pipxTitle: "Instalação isolada com pipx",
    pipxNote: "Instala o Octano num ambiente isolado e põe <code>octano</code> no <code>PATH</code>. No KDE/Linux com <code>PySide6</code> do sistema, use <code>--system-site-packages --pip-args=\"--no-deps\"</code> para manter o tema Breeze nativo.",
    pipxFoot: "Sem pipx? Instale com <code>python3 -m pip install --user pipx</code> primeiro, ou use <code>pip install --user git+…</code>.",
    srcTitle: "Rodar do código-fonte",
    srcNote: "Com o PySide6 disponível (da sua distribuição ou via pip), clone e rode o Octano diretamente — útil para desenvolvimento.",
    btnReadme: "Ler o README",
    footLicense: "MIT, livre e de código aberto",
    footRepo: "Repositório",
    footLicenseLink: "Licença",
    footApps: "Todos os apps",
    footNote: "O Octano é um projeto independente, não feito pelo KDE nem pela GitHub, Inc. KDE® e Plasma® são marcas registradas da KDE e.V. GitHub® é marca registrada da GitHub, Inc."
  };

  // Snapshot of the English texts that ship in the markup.
  const en = {};
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    en[el.getAttribute("data-i18n")] = el.textContent.trim();
  });
  document.querySelectorAll("[data-i18n-html]").forEach((el) => {
    en[el.getAttribute("data-i18n-html")] = el.innerHTML.trim();
  });
  const strings = { en: en, pt: pt };

  let currentLang = "en";
  let currentScreen = "overview";

  function resolvedDark() {
    const mode = root.getAttribute("data-theme");
    if (mode === "dark") return true;
    if (mode === "light") return false;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }

  function shotSrc(name) {
    return "screenshots/" + name + (resolvedDark() ? "-dark" : "") + ".png";
  }

  function syncShots() {
    document.querySelectorAll("img[data-shot]").forEach((img) => {
      const src = shotSrc(img.getAttribute("data-shot"));
      if (img.getAttribute("src") !== src) img.setAttribute("src", src);
    });
  }

  function syncThemeUI() {
    const isDark = resolvedDark();
    sunIcon.style.display = isDark ? "block" : "none";
    moonIcon.style.display = isDark ? "none" : "block";
    themeLabel.textContent = isDark ? extra[currentLang].themeLight : extra[currentLang].themeDark;
    syncShots();
  }

  function applyLang(lang) {
    currentLang = lang;
    root.setAttribute("data-lang", lang);
    root.lang = lang === "pt" ? "pt-BR" : "en";
    langLabel.textContent = lang === "pt" ? "EN" : "PT";
    const dict = strings[lang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (dict[key] !== undefined) el.textContent = dict[key];
    });
    document.querySelectorAll("[data-i18n-html]").forEach((el) => {
      const key = el.getAttribute("data-i18n-html");
      if (dict[key] !== undefined) el.innerHTML = dict[key];
    });
    syncThemeUI();
  }

  themeBtn.addEventListener("click", () => {
    root.setAttribute("data-theme", resolvedDark() ? "light" : "dark");
    syncThemeUI();
  });

  if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", syncThemeUI);
  }

  langBtn.addEventListener("click", () => {
    applyLang(currentLang === "pt" ? "en" : "pt");
  });

  document.querySelectorAll(".win-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentScreen = btn.getAttribute("data-screen");
      document.querySelectorAll(".win-tab").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
      });
      previewImg.setAttribute("data-shot", currentScreen);
      syncShots();
    });
  });

  document.querySelectorAll(".inst-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-install");
      document.querySelectorAll(".inst-tab").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
      });
      document.querySelectorAll(".install-pane").forEach((pane) => {
        pane.classList.toggle("active", pane.id === "pane-" + target);
      });
    });
  });

  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const codeEl = document.getElementById(btn.getAttribute("data-copy"));
      if (!codeEl) return;
      try {
        await navigator.clipboard.writeText(codeEl.textContent.trim());
        btn.textContent = extra[currentLang].btnCopied;
        setTimeout(() => {
          btn.textContent = strings[currentLang].btnCopy;
        }, 1600);
      } catch (_) {}
    });
  });

  document.querySelectorAll(".viewport-zoom").forEach((btn) => {
    btn.addEventListener("click", () => {
      const img = btn.querySelector("img");
      lightboxImg.src = img.src;
      lightboxImg.alt = img.alt;
      lightbox.hidden = false;
    });
  });

  lightboxClose.addEventListener("click", () => {
    lightbox.hidden = true;
  });

  lightbox.addEventListener("click", (e) => {
    if (e.target === lightbox) lightbox.hidden = true;
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !lightbox.hidden) lightbox.hidden = true;
  });

  const preferred = (navigator.languages && navigator.languages[0]) || navigator.language || "en";
  applyLang(preferred.toLowerCase().startsWith("pt") ? "pt" : "en");
})();
