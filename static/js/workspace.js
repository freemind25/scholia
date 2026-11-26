/* Espace de travail Scholia */
(() => {
  const { MODES, esc, fmt, toast, api } = window.SCHOLIA;

  const state = {
    run: null,
    tab: 'revue',
    modes: MODES,
    runs: [],
    sourceQuery: '',
    sourceSort: 'score',
    figure: 'map',
    openAbstract: new Set(),
    busy: false,
    documents: [],
    qa: null,
    pageQuery: '',
  };

  const TEXT_MODES = new Set(['peer', 'polish']);
  const REPORT_MODES = new Set(['poster', 'peer', 'manuscript', 'data', 'gap', 'design', 'polish']);

  const stage = document.getElementById('stage');
  const crumb = document.getElementById('crumb-title');
  const topPill = document.getElementById('top-pill');
  const dockInput = document.getElementById('dock-input');
  const dockMode = document.getElementById('dock-mode');
  const dockHint = document.getElementById('dock-hint');

  /* ------------------------------------------------------------------ */
  /* démarrage                                                          */
  /* ------------------------------------------------------------------ */
  async function init() {
    renderModeList();
    renderDockModes();
    await Promise.all([refreshRuns(), refreshDocs()]);
    renderDockModes();

    const params = new URLSearchParams(location.search);
    const q = params.get('q');
    const mode = params.get('mode') || 'review';
    const sources = (params.get('sources') || 'openalex,arxiv,pubmed').split(',').filter(Boolean);

    if (q && q.trim().length >= 3) {
      startRun({ query: q.trim(), mode, sources });
    } else if (params.get('run')) {
      try {
        const run = await api('/api/runs/' + params.get('run'));
        state.run = run;
        renderRun();
      } catch (e) {
        toast('Run introuvable');
        renderEmpty();
      }
    } else {
      renderEmpty();
    }
  }

  function renderModeList() {
    const host = document.getElementById('mode-list');
    host.innerHTML = Object.entries(state.modes).map(([id, m]) => `
      <button class="side-item" data-mode="${id}">
        <span class="ico">${modeIcon(id)}</span>${esc(m.label)}
      </button>`).join('');
    host.querySelectorAll('[data-mode]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const chosen = btn.dataset.mode;
        if (chosen === 'pdf') {
          const input = document.getElementById('pdf-file');
          if (input) input.click();
          else toast('Ouvrez « Nouvelle recherche » pour importer un PDF.');
          return;
        }
        dockMode.value = chosen;
        if (!state.run) {
          const input = document.getElementById('hero-query');
          if (input) input.focus();
          toast('Mode « ' + state.modes[btn.dataset.mode].label + ' » sélectionné');
        } else {
          dockMode.value = btn.dataset.mode;
          dockInput.placeholder = 'Affiner avec le mode « ' + state.modes[btn.dataset.mode].label + ' »…';
          dockInput.focus();
        }
      });
    });
  }

  function modeIcon(id) {
    return ({
      lite: '⚡', review: '§', slides: '▤', figure: '◫', grant: '◆', pdf: '▥',
      poster: '▦', peer: '✓', manuscript: '¶', data: '◔', gap: '◇', design: '⌗', polish: '✎',
    })[id] || '·';
  }

  function renderDockModes() {
    dockMode.innerHTML = Object.entries(state.modes)
      .map(([id, m]) => `<option value="${id}">${esc(m.label)}</option>`).join('');
    dockMode.value = 'review';
  }

  async function refreshRuns() {
    try {
      const data = await api('/api/runs');
      state.runs = data.runs || [];
      if (data.modes) state.modes = data.modes;
    } catch (e) { /* hors ligne : on continue */ }
    const host = document.getElementById('recents');
    if (!state.runs.length) {
      host.innerHTML = '<div class="small muted" style="padding:8px 10px">Aucun run pour l’instant.</div>';
      return;
    }
    const seen = new Set();
    const deduped = state.runs.filter((r) => {
      const key = (r.query || '').toLowerCase().trim() + '|' + r.mode;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    host.innerHTML = deduped.slice(0, 8).map((r) => `
      <button class="recent-item" data-run="${r.id}">
        <span class="q">${esc(r.query)}</span>
        <span class="m">${esc(r.mode_label)} · ${r.n_sources} sources</span>
      </button>`).join('');
    host.querySelectorAll('[data-run]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        state.run = await api('/api/runs/' + btn.dataset.run);
        renderRun();
      });
    });
  }

  async function refreshDocs() {
    try {
      const data = await api('/api/documents');
      state.documents = data.documents || [];
    } catch (e) { state.documents = []; }
    const host = document.getElementById('doc-list');
    if (!host) return;
    const seenDocs = new Set();
    state.documents = state.documents.filter((d) => {
      const key = (d.title || d.filename || '').toLowerCase();
      if (seenDocs.has(key)) return false;
      seenDocs.add(key);
      return true;
    });
    if (!state.documents.length) {
      host.innerHTML = '<div class="small muted" style="padding:8px 10px">Aucun PDF importé.</div>';
      return;
    }
    host.innerHTML = state.documents.slice(0, 6).map((d) => `
      <button class="recent-item" data-doc="${d.id}" title="${esc(d.title)}">
        <span class="q">${esc(d.title)}</span>
        <span class="m">${d.pages} pages · ${fmt(d.words)} mots</span>
      </button>`).join('');
    host.querySelectorAll('[data-doc]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const doc = state.documents.find((d) => d.id === btn.dataset.doc);
        startRun({
          query: doc ? doc.title : 'Document',
          mode: 'pdf',
          sources: [],
          documentId: btn.dataset.doc,
        });
      });
    });
  }

  /* ------------------------------------------------------------------ */
  /* état vide                                                          */
  /* ------------------------------------------------------------------ */
  function renderEmpty() {
    state.run = null;
    crumb.textContent = 'Espace de travail';
    topPill.textContent = 'prêt';
    topPill.className = 'pill';
    stage.innerHTML = `
      <div class="empty">
        <div class="eyebrow">Espace de travail · ${state.runs.length} run(s) enregistré(s)</div>
        <h1>La recherche commence ici.</h1>
        <p>Décrivez un sujet, une population, un mécanisme ou collez un DOI. Scholia interroge les bases savantes, lit les abstracts et rend une synthèse où chaque phrase porte sa référence.</p>

        <form class="composer" id="hero-form" style="margin-top:26px">
          <textarea id="hero-query" rows="2" placeholder="Ex. : Effets de la privation de sommeil sur la consolidation mnésique chez l’adulte jeune"></textarea>
          <div class="composer-bar">
            <div class="chips" id="hero-modes">
              ${Object.entries(state.modes).map(([id, m], i) => `
                <button type="button" class="chip" data-mode="${id}" aria-pressed="${id === 'review'}"><span class="k"></span>${esc(m.label)}</button>`).join('')}
            </div>
            <div class="composer-foot">
              <div class="src-toggle">
                <label><input type="checkbox" checked data-src="openalex">OpenAlex</label>
                <label><input type="checkbox" checked data-src="arxiv">arXiv</label>
                <label><input type="checkbox" checked data-src="pubmed">PubMed</label>
              </div>
              <div class="composer-send"><button class="btn btn-accent" type="submit">Lancer</button></div>
            </div>
          </div>
        </form>

        <div class="pdf-drop" id="pdf-drop">
          <div class="pdf-icon">PDF</div>
          <div style="flex:1; min-width:0">
            <b>Déposer un PDF</b>
            <div class="small muted">Texte intégral, structure et extraits cités par page — glissez le fichier ici</div>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" id="pdf-pick">Choisir un fichier</button>
          <input type="file" accept="application/pdf,.pdf" id="pdf-file" hidden>
        </div>

        <div class="examples">
          <button class="example-card" data-q="Microplastiques dans les écosystèmes d’eau douce : transfert trophique et exposition humaine">
            <b>Sciences de l’environnement</b>Microplastiques en eau douce : transfert trophique et exposition humaine
          </button>
          <button class="example-card" data-q="Édition de base CRISPR : spécificité et effets hors cible">
            <b>Génétique</b>Édition de base CRISPR : spécificité et effets hors cible
          </button>
          <button class="example-card" data-q="Grands modèles de langue pour la rédaction scientifique : évaluation de la qualité">
            <b>Méthodes</b>Grands modèles de langue et rédaction scientifique : évaluer la qualité
          </button>
        </div>
      </div>`;

    let mode = 'review';
    const form = document.getElementById('hero-form');
    const input = document.getElementById('hero-query');
    const chips = document.querySelectorAll('#hero-modes .chip');
    chips.forEach((chip) => chip.addEventListener('click', () => {
      mode = chip.dataset.mode;
      chips.forEach((c) => c.setAttribute('aria-pressed', String(c === chip)));
      dockMode.value = mode;
      dockInput.placeholder = state.modes[mode].desc;
    }));
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
    });
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const q = input.value.trim();
      if (q.length < 3) { input.focus(); toast('Décrivez votre sujet en quelques mots.'); return; }
      const sources = [...document.querySelectorAll('[data-src]:checked')].map((i) => i.dataset.src);
      startRun({ query: q, mode, sources });
    });
    document.querySelectorAll('[data-q]').forEach((btn) => {
      btn.addEventListener('click', () => { input.value = btn.dataset.q; input.focus(); });
    });

    /* import de PDF */
    const drop = document.getElementById('pdf-drop');
    const fileInput = document.getElementById('pdf-file');
    const pick = document.getElementById('pdf-pick');
    if (pick && fileInput) {
      pick.addEventListener('click', () => fileInput.click());
      fileInput.addEventListener('change', () => {
        if (fileInput.files && fileInput.files[0]) uploadPdf(fileInput.files[0]);
      });
    }
    if (drop) {
      ['dragenter', 'dragover'].forEach((evt) => drop.addEventListener(evt, (e) => {
        e.preventDefault();
        drop.classList.add('over');
      }));
      ['dragleave', 'drop'].forEach((evt) => drop.addEventListener(evt, (e) => {
        e.preventDefault();
        drop.classList.remove('over');
      }));
      drop.addEventListener('drop', (e) => {
        const file = e.dataTransfer?.files?.[0];
        if (file) uploadPdf(file);
      });
    }
    state.qa = null;
    dockInput.value = '';
    dockInput.placeholder = 'Décrivez une nouvelle recherche…';
    dockHint.textContent = '↵ pour lancer';
    refreshDocs();
    input.focus();
  }

  /* ------------------------------------------------------------------ */
  /* exécution                                                          */
  /* ------------------------------------------------------------------ */
  const PROGRESS_STEPS = [
    { key: 'search', label: 'Recherche fédérée OpenAlex · arXiv · PubMed' },
    { key: 'read', label: 'Lecture et indexation des abstracts' },
    { key: 'cluster', label: 'Regroupement thématique (k-means TF-IDF)' },
    { key: 'synthesize', label: 'Sélection et annotation des preuves' },
    { key: 'export', label: 'Préparation des artefacts exportables' },
  ];

  function showProgress(query, mode) {
    const ov = document.createElement('div');
    ov.className = 'overlay';
    ov.innerHTML = `
      <div class="progress-card">
        <div class="eyebrow">Run · ${esc(state.modes[mode]?.label || mode)}</div>
        <h3>${esc(query.length > 90 ? query.slice(0, 88) + '…' : query)}</h3>
        <div class="sub">Les bases savantes sont interrogées en direct. Cela prend quelques secondes.</div>
        <div id="prows">
          ${PROGRESS_STEPS.map((s, i) => `<div class="prow ${i === 0 ? 'active' : ''}" data-i="${i}">
            <span class="sp"></span><span>${esc(s.label)}</span></div>`).join('')}
        </div>
        <div class="bar"><i id="pbar"></i></div>
        <div class="small muted" style="margin-top:10px" id="pfoot">Connexion aux API publiques…</div>
      </div>`;
    document.body.appendChild(ov);
    let i = 0;
    const rows = ov.querySelectorAll('.prow');
    const bar = ov.querySelector('#pbar');
    const foot = ov.querySelector('#pfoot');
    const notes = [
      'Interrogation des index bibliographiques…',
      'Reconstruction des abstracts et vectorisation…',
      'Regroupement du corpus en axes thématiques…',
      'Sélection des extraits et vérification des références…',
      'Génération des fichiers .docx / .pptx / .bib…',
    ];
    const advance = () => {
      if (i < rows.length) {
        rows[i].classList.remove('active');
        rows[i].classList.add('done');
        i += 1;
        if (i < rows.length) {
          rows[i].classList.add('active');
          foot.textContent = notes[i];
        }
        bar.style.width = Math.round((i / rows.length) * 100) + '%';
      }
    };
    const timer = setInterval(advance, 850);
    return {
      finish() {
        clearInterval(timer);
        rows.forEach((r) => { r.classList.remove('active'); r.classList.add('done'); });
        bar.style.width = '100%';
        foot.textContent = 'Terminé.';
        setTimeout(() => ov.remove(), 260);
      },
      fail(msg) {
        clearInterval(timer);
        foot.textContent = msg;
        foot.style.color = 'var(--terra)';
        setTimeout(() => ov.remove(), 1800);
      },
    };
  }

  async function localDocumentRun(doc, question) {
    const rev = await api('/api/documents/analyse', {
      method: 'POST',
      body: JSON.stringify({ document: doc }),
    });
    const st = rev.stats || {};
    return {
      id: 'local-' + Math.random().toString(16).slice(2, 12),
      kind: 'document',
      query: question || doc.title || doc.filename || 'Document',
      mode: 'pdf',
      mode_label: 'Lecture de PDF',
      created_at: new Date().toISOString(),
      elapsed_ms: 0,
      steps: [
        { key: 'read_pdf', label: 'Extraction du texte intégral', detail: `${st.pages} page(s) · ${st.words} mots · ${st.chunks} passages indexés`, duration_ms: 0, status: 'done' },
        { key: 'structure', label: 'Détection de la structure', detail: `${st.sections} section(s) · ${st.references} référence(s)`, duration_ms: 0, status: 'done' },
        { key: 'extract', label: 'Sélection des extraits cités', detail: `${(rev.sections || []).reduce((n, x) => n + (x.evidence || []).length, 0)} extraits avec numéro de page`, duration_ms: 0, status: 'done' },
      ],
      document: {
        id: doc.id,
        filename: doc.filename,
        title: (doc.meta || {}).title,
        authors: (doc.meta || {}).authors,
        pages: (doc.meta || {}).pages,
        words: (doc.meta || {}).words,
        images: (doc.meta || {}).images,
      },
      doc_review: rev,
      doc_pages: (doc.pages || []).map((p, i) => ({ n: p.page || i + 1, text: p.text || '', words: (p.text || '').split(/\s+/).filter(Boolean).length })),
      review: { stats: { n_sources: 0, n_themes: 0, year_min: null, year_max: null, total_citations: 0, databases: {}, n_retrieved: 0, n_with_abstract: 0 } },
      artifacts: ['docx_doc', 'md_doc'],
      local: true,
    };
  }

  async function startRun({ query, mode, sources, documentId, documentPayload }) {
    if (state.busy) return;
    state.busy = true;
    topPill.textContent = 'run en cours';
    topPill.className = 'pill warn';
    const progress = showProgress(query, mode);
    try {
      let run;
      try {
        run = await api('/api/runs', {
          method: 'POST',
          body: JSON.stringify({
            query, mode, sources,
            document_id: documentId || null,
            text: TEXT_MODES.has(mode) ? query : null,
          }),
        });
      } catch (err) {
        if (mode !== 'pdf' || !(documentPayload || state.docPayload)) throw err;
        run = await localDocumentRun(documentPayload || state.docPayload, query);
        toast('Stockage éphémère : lecture effectuée sans état serveur.');
      }
      progress.finish();
      state.run = run;
      const extra = run.kind === 'report' ? REPORT_EXTRA_TAB[((run.report || {}).extras || {}).kind] : null;
      state.tab = run.kind === 'document' ? 'lecture'
        : run.kind === 'report' ? (extra ? extra[0] : 'rapport')
        : (run.mode === 'grant' ? 'projet' : 'revue');
      state.openAbstract.clear();
      state.sourceQuery = '';
      history.replaceState({}, '', '/app?run=' + run.id);
      renderRun();
      refreshRuns();
      if (run.kind === 'document') {
        toast(`${run.doc_review?.stats?.pages ?? 0} pages lues · ${run.doc_review?.stats?.sections ?? 0} sections · extraits cités par page`);
      } else {
        const n = run.review?.stats?.n_sources ?? 0;
        toast(`${n} sources lues · ${run.review?.stats?.n_themes ?? 0} axes · artefacts prêts`);
      }
    } catch (err) {
      progress.fail(err.message);
      toast('Échec du run : ' + err.message);
      renderEmpty();
    } finally {
      state.busy = false;
      topPill.textContent = state.run ? 'run chargé' : 'prêt';
      topPill.className = 'pill accent';
    }
  }

  /* ------------------------------------------------------------------ */
  /* rendu d'un run                                                     */
  /* ------------------------------------------------------------------ */
  function renderRun() {
    const run = state.run;
    if (!run) return renderEmpty();
    if (run.kind === 'report') return renderReportRun();
    if (run.kind === 'document') return renderDocumentRun();
    const rev = run.review;
    const st = rev.stats;
    crumb.textContent = run.mode_label;
    topPill.textContent = `${st.n_sources} sources`;
    topPill.className = 'pill accent';
    dockInput.placeholder = 'Affiner ce run : ajoutez une contrainte, une population, une période…';
    dockHint.textContent = '↵ pour relancer';
    dockMode.value = run.mode;
    document.querySelectorAll('#mode-list [data-mode]').forEach((b) => {
      b.classList.toggle('active', b.dataset.mode === run.mode);
    });

    const tabs = [
      ['revue', 'Revue'],
      ['sources', `Sources (${st.n_sources})`],
      ['axes', `Axes (${st.n_themes})`],
      ['diapositives', 'Diapositives'],
    ];
    if (run.proposal) tabs.push(['projet', 'Projet']);
    tabs.push(['journal', 'Journal du run']);

    stage.innerHTML = `
      <div class="run-head">
        <div>
          <div class="eyebrow">Run ${esc(run.id)} · ${esc(run.mode_label)} · ${new Date(run.created_at).toLocaleString('fr-FR')}</div>
          <h1>${esc(run.query)}</h1>
          <div class="run-meta">
            <span class="pill accent">${st.n_sources} sources lues</span>
            <span class="pill">${esc(st.year_min || '—')}–${esc(st.year_max || '—')}</span>
            <span class="pill">${st.n_themes} axes</span>
            <span class="pill">${fmt(st.total_citations)} citations cumulées</span>
            <span class="pill">${(run.elapsed_ms / 1000).toFixed(1)} s</span>
            ${Object.entries(st.databases || {}).map(([db, n]) => `<span class="pill">${esc(db)} ${n}</span>`).join('')}
          </div>
        </div>
        <div class="run-actions">
          <a class="btn btn-primary btn-sm" href="/api/runs/${run.id}/export/docx">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3v12M7 11l5 5 5-5"/><path d="M4 20h16"/></svg>
            .docx
          </a>
          <button class="btn btn-ghost btn-sm" id="btn-export-all">Tout exporter</button>
          <button class="btn btn-quiet btn-sm" id="btn-new" title="Nouveau run">＋</button>
        </div>
      </div>

      <div class="timeline">
        ${run.steps.map((s) => `
          <div class="tl-row">
            <span class="tl-dot">✓</span>
            <span class="tl-label">${esc(s.label)}</span>
            <span class="tl-detail">${esc(s.detail)}</span>
            <span class="tl-time">${s.duration_ms >= 1 ? s.duration_ms + ' ms' : '< 1 ms'}</span>
          </div>`).join('')}
      </div>

      <div class="tabs" id="tabs">
        ${tabs.map(([id, label]) => `<button class="tab" data-tab="${id}" aria-selected="${id === state.tab}">${esc(label)}</button>`).join('')}
      </div>

      <div id="tab-body"></div>
    `;

    document.getElementById('tabs').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-tab]');
      if (!btn) return;
      state.tab = btn.dataset.tab;
      document.querySelectorAll('.tab').forEach((t) => t.setAttribute('aria-selected', String(t === btn)));
      renderTab();
    });
    document.getElementById('btn-export-all').addEventListener('click', () => openExports());
    document.getElementById('btn-new').addEventListener('click', () => {
      history.replaceState({}, '', '/app');
      renderEmpty();
    });

    renderTab();
  }

  /* ------------------------------------------------------------------ */
  /* PDF                                                                */
  /* ------------------------------------------------------------------ */
  async function uploadPdf(file) {
    if (state.busy) return;
    if (!/pdf$/i.test(file.name) && file.type !== 'application/pdf') {
      toast('Seuls les PDF sont acceptés.');
      return;
    }
    state.busy = true;
    topPill.textContent = 'import du PDF';
    topPill.className = 'pill warn';
    const progress = showProgress(file.name, 'pdf');
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch('/api/documents', { method: 'POST', body: form });
      const doc = await res.json();
      if (!res.ok) throw new Error(doc.detail || doc.error || 'Import impossible');
      state.docPayload = doc.document || null;  // mode sans état (serverless)
      progress.finish();
      state.busy = false;
      await refreshDocs();
      toast(`${doc.pages} pages lues · ${doc.references || 0} références détectées`);
      startRun({
        query: doc.title || doc.filename || 'Document',
        mode: 'pdf',
        sources: [],
        documentId: doc.id,
        documentPayload: doc.document || null,
      });
    } catch (err) {
      progress.fail(err.message);
      toast('Échec de l’import : ' + err.message);
      state.busy = false;
      topPill.textContent = 'prêt';
      topPill.className = 'pill';
    }
  }

  function pageChips(pages) {
    return `<span class="cites">${(pages || []).map((p) => `<span class="cite page-cite">p. ${p}</span>`).join('')}</span>`;
  }

  function renderDocumentRun() {
    const run = state.run;
    const doc = run.document || {};
    const rev = run.doc_review || { sections: [], stats: {}, structure: [] };
    const st = rev.stats || {};
    crumb.textContent = 'Lecture de PDF';
    topPill.textContent = `${st.pages} pages`;
    topPill.className = 'pill accent';
    dockInput.placeholder = 'Poser une question à ce PDF (récupération de passages, page indiquée)…';
    dockHint.textContent = '↵ pour interroger';
    dockMode.value = 'pdf';
    document.querySelectorAll('#mode-list [data-mode]').forEach((b) => {
      b.classList.toggle('active', b.dataset.mode === 'pdf');
    });

    const tabs = [
      ['lecture', 'Lecture'],
      ['structure', 'Structure'],
      ['pages', 'Pages'],
      ['journal', 'Journal'],
    ];
    if (state.qa) tabs.unshift(['questions', 'Questions']);

    stage.innerHTML = `
      <div class="run-head">
        <div>
          <div class="eyebrow">PDF · ${esc(doc.filename || '')} · ${new Date(run.created_at).toLocaleString('fr-FR')}</div>
          <h1>${esc(rev.title || doc.title || 'Document')}</h1>
          <div class="run-meta">
            <span class="pill accent">${st.pages} pages</span>
            <span class="pill">${fmt(st.words)} mots</span>
            <span class="pill">${st.images} images</span>
            <span class="pill">${st.sections} sections</span>
            <span class="pill">${st.references} références</span>
          </div>
        </div>
        <div class="run-actions">
          <a class="btn btn-primary btn-sm" href="/api/runs/${run.id}/export/docx">Lecture .docx</a>
          <a class="btn btn-ghost btn-sm" href="/api/runs/${run.id}/export/md">.md</a>
          <button class="btn btn-quiet btn-sm" id="btn-new">＋</button>
        </div>
      </div>

      <div class="timeline">
        ${run.steps.map((s) => `
          <div class="tl-row">
            <span class="tl-dot">✓</span>
            <span class="tl-label">${esc(s.label)}</span>
            <span class="tl-detail">${esc(s.detail)}</span>
            <span class="tl-time">${s.duration_ms >= 1 ? s.duration_ms + ' ms' : '< 1 ms'}</span>
          </div>`).join('')}
      </div>

      <div class="tabs" id="tabs">
        ${tabs.map(([id, label]) => `<button class="tab" data-tab="${id}" aria-selected="${id === state.tab}">${esc(label)}</button>`).join('')}
      </div>
      <div id="tab-body"></div>
    `;
    document.getElementById('tabs').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-tab]');
      if (!btn) return;
      state.tab = btn.dataset.tab;
      document.querySelectorAll('.tab').forEach((t) => t.setAttribute('aria-selected', String(t === btn)));
      renderDocTab();
    });
    document.getElementById('btn-new').addEventListener('click', () => {
      history.replaceState({}, '', '/app');
      state.qa = null;
      renderEmpty();
    });
    renderDocTab();
  }

  function renderDocTab() {
    const host = document.getElementById('tab-body');
    const run = state.run;
    const rev = run.doc_review || {};
    const st = rev.stats || {};
    if (state.tab === 'lecture') {
      host.innerHTML = `
        <div class="review-grid">
          <div>
            ${state.qa ? `
              <div class="card" style="margin-bottom:22px; border-color:#cfe0d7; background:var(--accent-soft)">
                <h4>Question · ${esc(state.qa.question)}</h4>
                ${state.qa.hits.map((h) => `
                  <div class="ev"><p>« ${esc(h.text)} » ${pageChips([h.page])}</p>
                  <div class="tiny muted">score ${h.score} · ${esc((h.context || '').slice(0, 120))}…</div></div>`).join('')}
                <div class="tiny muted" style="margin-top:8px">${esc(state.qa.note || '')}</div>
              </div>` : ''}
            ${rev.sections.map((sec, i) => `
              <section class="sec ${sec.kind}">
                <h3>${esc(sec.heading)} <span class="n">${String(i + 1).padStart(2, '0')}</span></h3>
                <div class="lead">${esc(sec.lead)}</div>
                ${sec.evidence.length ? sec.evidence.map((ev) => `
                  <div class="ev"><p>« ${esc(ev.text)} » ${pageChips(ev.pages)}</p></div>`).join('') : '<div class="lead">Aucun extrait sélectionné.</div>'}
              </section>`).join('')}
          </div>
          <aside class="rail">
            <div class="card">
              <h4>Document</h4>
              <div class="kv"><span>Fichier</span><b style="max-width:150px; overflow:hidden; text-overflow:ellipsis">${esc(run.document.filename)}</b></div>
              <div class="kv"><span>Pages</span><b>${st.pages}</b></div>
              <div class="kv"><span>Mots</span><b>${fmt(st.words)}</b></div>
              <div class="kv"><span>Sections détectées</span><b>${st.sections}</b></div>
              <div class="kv"><span>Références</span><b>${st.references}${st.ref_years && st.ref_years.length ? ` (${st.ref_years[0]}–${st.ref_years[1]})` : ''}</b></div>
              <div class="kv"><span>Passages indexés</span><b>${st.chunks}</b></div>
            </div>
            <div class="card">
              <h4>Traçabilité</h4>
              <div class="note">${(rev.notes || []).map((n) => '• ' + esc(n)).join('<br><br>')}</div>
            </div>
            <div class="card">
              <h4>Exporter</h4>
              <div class="export-list">
                <a class="export-btn" href="/api/runs/${run.id}/export/docx"><span style="opacity:.55">⤓</span>Lecture — Word (.docx)</a>
                <a class="export-btn" href="/api/runs/${run.id}/export/md"><span style="opacity:.55">⤓</span>Lecture — Markdown</a>
              </div>
            </div>
          </aside>
        </div>`;
    } else if (state.tab === 'structure') {
      host.innerHTML = `
        <div class="card">
          <h4>Structure déduite de la mise en page</h4>
          <table class="kv-table">
            <thead><tr><th>Section</th><th>Pages</th><th>Mots</th><th></th></tr></thead>
            <tbody>
              ${(rev.structure || []).map((it) => `
                <tr>
                  <td>${esc(it.heading)}</td>
                  <td class="mono">${it.page_start}–${it.page_end}</td>
                  <td class="mono">${fmt(it.words)}</td>
                  <td><button class="link-btn" data-goto-page="${it.page_start}">voir</button></td>
                </tr>`).join('')}
            </tbody>
          </table>
          <p class="tiny muted" style="margin-top:10px">Les intitulés proviennent des titres détectés (taille de police + lexique de sections). Ils peuvent inclure des légendes de figures.</p>
        </div>`;
    } else if (state.tab === 'pages') {
      host.innerHTML = `
        <div class="sources-toolbar">
          <input class="input" id="page-q" placeholder="Chercher dans le texte intégral…" style="flex:1; min-width:200px" value="${esc(state.pageQuery)}">
          <span class="pill" id="page-count"></span>
        </div>
        <div id="pages-host"></div>`;
    } else if (state.tab === 'questions') {
      host.innerHTML = state.qa ? `
        <div class="card">
          <h4>Question · ${esc(state.qa.question)}</h4>
          ${state.qa.hits.map((h) => `
            <div class="ev"><p>« ${esc(h.text)} » ${pageChips([h.page])}</p>
            <div class="tiny muted">score ${h.score}</div></div>`).join('')}
          <div class="tiny muted" style="margin-top:8px">${esc(state.qa.note || '')}</div>
        </div>` : '<div class="card">Posez une question via la barre du bas.</div>';
    } else {
      host.innerHTML = viewDocJournal();
    }
    bindDocTab();
  }

  function viewDocJournal() {
    const run = state.run;
    const st = run.doc_review.stats;
    return `
      <div class="card">
        <h4>Journal d'exécution</h4>
        ${run.steps.map((s) => `<div class="kv"><span><b>${esc(s.label)}</b><br><span class="tiny muted">${esc(s.detail)}</span></span><b>${s.duration_ms >= 1 ? s.duration_ms + ' ms' : '< 1 ms'}</b></div>`).join('')}
      </div>
      <div class="card" style="margin-top:12px">
        <h4>Document</h4>
        <div class="kv"><span>Identifiant</span><b>${esc(run.document.id)}</b></div>
        <div class="kv"><span>Fichier</span><b>${esc(run.document.filename)}</b></div>
        <div class="kv"><span>Pages / mots</span><b>${st.pages} / ${fmt(st.words)}</b></div>
        <div class="kv"><span>Références détectées</span><b>${st.references}</b></div>
        <div class="kv"><span>Passages indexés</span><b>${st.chunks}</b></div>
      </div>
      <div class="card" style="margin-top:12px">
        <h4>Méthode</h4>
        <div class="note">
          1. Extraction PyMuPDF page par page (blocs, taille de police, images).<br><br>
          2. Détection des sections par taille de police et lexique d'intitulés ; la bibliographie est exclue de l'index.<br><br>
          3. Découpage en passages (~900 caractères, chevauchement 160) conservant la page d'origine.<br><br>
          4. Sélection des extraits par amorces méthodologiques/résultats/limites ; récupération TF-IDF pour les questions.<br><br>
          5. Toutes les citations renvoient à la page ; aucune phrase n'est reformulée.
        </div>
      </div>`;
  }

  function renderPages() {
    const host = document.getElementById('pages-host');
    if (!host) return;
    const pages = state.run.doc_pages || [];
    const q = state.pageQuery.toLowerCase().trim();
    const filtered = q ? pages.filter((p) => (p.text || '').toLowerCase().includes(q)) : pages;
    const count = document.getElementById('page-count');
    if (count) count.textContent = `${filtered.length} page(s)`;
    host.innerHTML = filtered.length ? filtered.map((p) => `
      <article class="page-block" id="page-${p.n}">
        <header><span class="page-num">p. ${p.n}</span><span class="tiny muted">${fmt(p.words)} mots · ${p.images} image(s)</span></header>
        <div class="page-text">${esc(p.text)}</div>
      </article>`).join('') : '<div class="card"><div class="muted small">Aucune page ne contient ce terme.</div></div>';
  }

  async function loadDocPages() {
    const run = state.run;
    if (!run || run.kind !== 'document' || run.doc_pages) return;
    let doc = null;
    try {
      doc = await api('/api/documents/' + run.document.id);
    } catch (err) {
      if (!state.docPayload) throw err;
      doc = state.docPayload;
    }
    run.doc_pages = (doc.pages || []).map((p) => ({
      n: p.n,
      images: p.images,
      words: (p.blocks || []).reduce((acc, b) => acc + b.text.split(/\s+/).length, 0),
      text: (p.blocks || []).map((b) => b.text).join('\n'),
    }));
  }

  function bindDocTab() {
    const pageQ = document.getElementById('page-q');
    if (pageQ) {
      loadDocPages().then(() => {
        renderPages();
        pageQ.addEventListener('input', window.SCHOLIA.debounce(() => {
          state.pageQuery = pageQ.value;
          renderPages();
        }, 220));
      });
    }
    stage.querySelectorAll('[data-goto-page]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.tab = 'pages';
        state.pageQuery = '';
        document.querySelectorAll('.tab').forEach((t) => t.setAttribute('aria-selected', String(t.dataset.tab === 'pages')));
        renderDocTab();
        loadDocPages().then(() => {
          renderPages();
          const el = document.getElementById('page-' + btn.dataset.gotoPage);
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
      });
    });
  }

  async function askDocument(question) {
    const run = state.run;
    if (!run || run.kind !== 'document' || state.busy) return;
    state.busy = true;
    topPill.textContent = 'recherche dans le PDF';
    try {
      let res;
      try {
        res = await api(`/api/documents/${run.document.id}/ask`, {
          method: 'POST',
          body: JSON.stringify({ question, k: 5 }),
        });
      } catch (err) {
        if (!state.docPayload) throw err;
        res = await api('/api/documents/ask', {
          method: 'POST',
          body: JSON.stringify({ document: state.docPayload, question, k: 5 }),
        });
      }
      state.qa = { question, hits: res.hits, note: res.note };
      state.tab = 'questions';
      renderDocumentRun();
      toast(res.hits.length + ' passage(s) trouvé(s)');
    } catch (err) {
      toast('Échec : ' + err.message);
    } finally {
      state.busy = false;
      topPill.textContent = run.doc_review ? run.doc_review.stats.pages + ' pages' : 'prêt';
      topPill.className = 'pill accent';
    }
  }


  /* ------------------------------------------------------------------ */
  /* modes « rapport » (poster, pairs, manuscrit, données, lacune…)      */
  /* ------------------------------------------------------------------ */
  function svgDataUri(svg) {
    try {
      return 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(svg)));
    } catch (e) {
      return '';
    }
  }

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  async function downloadPoster(run, fmt) {
    const poster = (run.report || {}).poster;
    if (!poster) return;
    if (fmt === 'svg') {
      const inline = ((run.report.extras || {}).svg) || '';
      if (inline) { downloadBlob(new Blob([inline], { type: 'image/svg+xml' }), 'scholia-poster.svg'); return; }
    }
    try {
      const res = await fetch('/api/render/poster.png', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ poster }),
      });
      if (!res.ok) throw new Error('rendu indisponible');
      downloadBlob(await res.blob(), 'scholia-poster.png');
    } catch (err) {
      toast('Export impossible : ' + err.message);
    }
  }

  const REPORT_EXTRA_TAB = {
    poster: ['poster', 'Poster'],
    rubric: ['grille', 'Grille'],
    stats: ['donnees', 'Données'],
    diff: ['modifs', 'Modifications'],
  };

  function renderReportRun() {
    const run = state.run;
    const rep = run.report || { sections: [], extras: {} };
    const kind = (rep.extras || {}).kind;
    const st = (run.review || {}).stats || {};
    crumb.textContent = run.mode_label;
    topPill.textContent = run.mode_label;
    topPill.className = 'pill accent';
    dockInput.placeholder = 'Décrire un nouveau sujet ou coller un texte…';
    dockHint.textContent = '↵ pour relancer';
    dockMode.value = run.mode;
    document.querySelectorAll('#mode-list [data-mode]').forEach((b) => {
      b.classList.toggle('active', b.dataset.mode === run.mode);
    });

    const tabs = [['rapport', 'Rapport']];
    if ((st.n_sources || 0) > 0) tabs.push(['sources', `Sources (${st.n_sources})`]);
    if (REPORT_EXTRA_TAB[kind]) tabs.push(REPORT_EXTRA_TAB[kind]);
    tabs.push(['journal', 'Journal du run']);
    if (!tabs.some(([id]) => id === state.tab)) {
      // le livrable d'abord : un poster s'ouvre sur le poster, une grille sur la grille…
      state.tab = REPORT_EXTRA_TAB[kind] ? REPORT_EXTRA_TAB[kind][0] : 'rapport';
    }

    const extras = rep.extras || {};
    const badge = kind === 'rubric'
      ? `<span class="pill accent">${extras.score}% · ${esc(extras.recommendation || '')}</span>`
      : kind === 'stats' ? `<span class="pill accent">${(extras.tables || []).length} tableaux</span>`
        : kind === 'diff' ? `<span class="pill accent">${extras.metrics.modifications} modifications</span>`
          : `<span class="pill accent">${run.mode_label}</span>`;

    stage.innerHTML = `
      <div class="run-head">
        <div>
          <div class="eyebrow">Run ${esc(run.id)} · ${esc(run.mode_label)} · ${new Date(run.created_at).toLocaleString('fr-FR')}</div>
          <h1>${esc(rep.title || run.query)}</h1>
          <div class="run-meta">
            ${badge}
            ${st.n_sources ? `<span class="pill">${st.n_sources} sources</span>` : ''}
            ${st.year_min ? `<span class="pill">${esc(st.year_min)}–${esc(st.year_max)}</span>` : ''}
            <span class="pill">${(run.elapsed_ms / 1000).toFixed(1)} s</span>
          </div>
        </div>
        <div class="run-actions">
          <a class="btn btn-primary btn-sm" href="/api/runs/${run.id}/export/docx">.docx</a>
          <button class="btn btn-ghost btn-sm" id="btn-export-all">Tout exporter</button>
          <button class="btn btn-quiet btn-sm" id="btn-new" title="Nouveau run">＋</button>
        </div>
      </div>

      <div class="timeline">
        ${run.steps.map((s) => `
          <div class="tl-row">
            <span class="tl-dot">✓</span>
            <span class="tl-label">${esc(s.label)}</span>
            <span class="tl-detail">${esc(s.detail)}</span>
            <span class="tl-time">${s.duration_ms >= 1 ? s.duration_ms + ' ms' : '< 1 ms'}</span>
          </div>`).join('')}
      </div>

      <div class="tabs" id="tabs">
        ${tabs.map(([id, label]) => `<button class="tab" data-tab="${id}" aria-selected="${id === state.tab}">${esc(label)}</button>`).join('')}
      </div>

      <div id="tab-body"></div>
    `;

    document.getElementById('tabs').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-tab]');
      if (!btn) return;
      state.tab = btn.dataset.tab;
      document.querySelectorAll('.tab').forEach((t) => t.setAttribute('aria-selected', String(t === btn)));
      renderReportTab();
    });
    document.getElementById('btn-export-all').addEventListener('click', () => openExports());
    document.getElementById('btn-new').addEventListener('click', () => {
      state.run = null; state.tab = 'rapport'; renderEmpty();
    });
    renderReportTab();
  }

  function reportEvidence(ev) {
    const cites = (ev.cites || []).map((c) => `<button class="cite" data-cite="${c}">${c}</button>`).join('');
    const pages = (ev.pages || []).map((p) => `<span class="cite page-cite">p. ${p}</span>`).join('');
    return `<div class="ev"><p>« ${esc(ev.text)} » <span class="cites">${cites}${pages}</span></p></div>`;
  }

  function reportTables(extras, hostId) {
    return (extras.tables || []).map((t) => `
      <div class="card" style="padding:16px 18px; margin:16px 0">
        <div class="eyebrow" style="margin-bottom:8px">${esc(t.heading)}</div>
        <table style="width:100%; border-collapse:collapse; font-size:13px">
          <thead><tr>${t.columns.map((c) => `<th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE; font-weight:600">${esc(c)}</th>`).join('')}</tr></thead>
          <tbody>${t.rows.map((r) => `<tr>${r.map((c) => `<td style="padding:6px 8px; border-bottom:1px solid #F0EBE0; vertical-align:top">${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody>
        </table>
      </div>`).join('');
  }

  function viewReport(rep) {
    const extras = rep.extras || {};
    const lead = rep.lead ? `<p class="lead">${esc(rep.lead)}</p>` : '';
    const thumbnail = extras.kind === 'poster' && extras.svg
      ? `<div class="card" style="padding:10px; background:#fff; margin:14px 0">
           <img src="${svgDataUri(extras.svg)}" alt="Aperçu du poster" style="width:100%; height:auto; display:block; border:1px solid #E3DCCE; border-radius:4px" />
           <div class="small muted" style="padding:8px 2px 2px">Aperçu — l'onglet « Poster » permet le téléchargement PNG et SVG.</div>
         </div>`
      : '';
    const sections = (rep.sections || []).map((s) => `
      <section style="margin-top:22px">
        <h2 style="font-family:var(--serif); font-size:21px; margin-bottom:8px">${esc(s.heading)}</h2>
        ${(s.paragraphs || []).map((p) => `<p style="margin:6px 0 10px; line-height:1.62">${esc(p)}</p>`).join('')}
        ${(s.bullets || []).length ? `<ul style="margin:8px 0 12px 18px; line-height:1.7">${s.bullets.map((b) => `<li>${esc(b)}</li>`).join('')}</ul>` : ''}
        ${(s.evidence || []).map(reportEvidence).join('')}
      </section>`).join('');
    return `${thumbnail}${lead}${sections}${reportTables(extras)}`;
  }

  function viewPosterView(run) {
    const rep = run.report || {};
    const inline = (rep.extras || {}).svg;
    const src = inline ? svgDataUri(inline) : `/api/runs/${run.id}/artifacts/poster.png`;
    return `
      <p class="lead">Poster rendu depuis ${esc(((rep.extras || {}).subtitle) || 'le corpus')} — ${rep.references ? rep.references.length : 0} références en pied de page.</p>
      <div style="display:flex; gap:8px; flex-wrap:wrap; margin:12px 0 16px">
        <button class="btn btn-primary btn-sm" id="dl-poster-png">Télécharger le PNG (2400 × 1697)</button>
        <button class="btn btn-ghost btn-sm" id="dl-poster-svg">Version vectorielle (SVG)</button>
      </div>
      <div class="card" style="padding:10px; background:#fff">
        <img id="poster-img" src="${src}" alt="Poster académique"
             style="width:100%; height:auto; display:block; border:1px solid #E3DCCE; border-radius:4px" />
      </div>`;
  }

  async function renderPosterPreview() {
    const img = document.getElementById('poster-img');
    const run = state.run;
    const poster = (run && run.report || {}).poster;
    if (!img || !poster) return;
    try {
      const res = await fetch('/api/render/poster.png', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ poster }),
      });
      if (!res.ok) return;
      const blob = await res.blob();
      img.src = URL.createObjectURL(blob);
    } catch (e) { /* aperçu SVG conservé */ }
  }

  function bindPosterButtons() {
    const png = document.getElementById('dl-poster-png');
    const svg = document.getElementById('dl-poster-svg');
    if (png) png.addEventListener('click', () => downloadPoster(state.run, 'png'));
    if (svg) svg.addEventListener('click', () => downloadPoster(state.run, 'svg'));
    renderPosterPreview();
  }

  function viewRubric(rep) {
    const extras = rep.extras || {};
    const counts = extras.counts || {};
    const bar = (pct) => `<div style="height:8px; background:#EFEAE0; border-radius:99px; overflow:hidden; margin:10px 0 4px">
        <div style="width:${pct}%; height:100%; background:${pct >= 80 ? 'var(--vert)' : pct >= 55 ? 'var(--or)' : 'var(--terra)'}"></div>
      </div>`;
    const items = (extras.items || []).map((i) => `
      <tr>
        <td style="padding:7px 8px; border-bottom:1px solid #F0EBE0">${esc(i.name)}</td>
        <td style="padding:7px 8px; border-bottom:1px solid #F0EBE0">
          <span class="pill ${i.status === 'ok' ? 'accent' : i.status === 'partial' ? 'warn' : ''}">${i.status === 'ok' ? 'présent' : i.status === 'partial' ? 'partiel' : 'absent'}</span>
        </td>
        <td style="padding:7px 8px; border-bottom:1px solid #F0EBE0">${i.score}/${i.max}</td>
        <td style="padding:7px 8px; border-bottom:1px solid #F0EBE0; font-style:italic; color:#4A463E">${esc(i.quote || '—')}</td>
      </tr>`).join('');
    return `
      <p class="lead">${esc(rep.lead || '')}</p>
      <div class="card" style="padding:18px; margin:14px 0">
        <div style="display:flex; justify-content:space-between; align-items:baseline">
          <span class="eyebrow">Score de recevabilité</span>
          <b style="font-family:var(--serif); font-size:24px">${extras.score}%</b>
        </div>
        ${bar(extras.score)}
        <div class="small muted">${esc(extras.recommendation || '')} · ${counts.ok || 0} critères présents · ${counts.partial || 0} partiels · ${counts.missing || 0} absents</div>
      </div>
      <div class="card" style="padding:16px 18px">
        <table style="width:100%; border-collapse:collapse; font-size:13px">
          <thead><tr>
            <th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE">Critère</th>
            <th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE">Statut</th>
            <th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE">Score</th>
            <th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE">Citation du manuscrit</th>
          </tr></thead>
          <tbody>${items}</tbody>
        </table>
      </div>`;
  }

  function viewData(run) {
    const rep = run.report || {};
    const extras = rep.extras || {};
    const charts = (extras.charts || []).map((c) => {
      const src = c.svg ? svgDataUri(c.svg) : `/api/runs/${run.id}/artifacts/chart/${c.route}.svg`;
      return `
      <div class="card" style="padding:12px; margin:14px 0; background:#fff">
        <img src="${src}" alt="${esc(c.heading)}" style="width:100%; height:auto" />
      </div>`;
    }).join('');
    return `<p class="lead">${esc(rep.lead || '')}</p>${charts}${reportTables(extras)}
      <a class="btn btn-ghost btn-sm" href="/api/runs/${run.id}/export/csv">Notices (.csv)</a>`;
  }

  function viewDiff(rep) {
    const extras = rep.extras || {};
    const m = extras.metrics || {};
    const changes = (extras.changes || []).map((c) => `
      <tr>
        <td style="padding:6px 8px; border-bottom:1px solid #F0EBE0">${esc(c.rule)}</td>
        <td style="padding:6px 8px; border-bottom:1px solid #F0EBE0; color:var(--terra)">${esc(c.before)}</td>
        <td style="padding:6px 8px; border-bottom:1px solid #F0EBE0; color:var(--vert)">${esc(c.after)}</td>
      </tr>`).join('');
    return `
      <p class="lead">${esc(rep.lead || '')}</p>
      <div class="run-meta" style="margin:10px 0">
        <span class="pill">${m.mots ? m.mots[0] + ' → ' + m.mots[1] + ' mots' : ''}</span>
        <span class="pill">${m.phrases ? m.phrases[0] + ' → ' + m.phrases[1] + ' phrases' : ''}</span>
        <span class="pill accent">${m.modifications || 0} modifications</span>
      </div>
      <div class="card" style="padding:16px 18px; margin:12px 0; line-height:1.7">${esc((extras.text || '').slice(0, 4000))}</div>
      <div class="card" style="padding:16px 18px">
        <table style="width:100%; border-collapse:collapse; font-size:13px">
          <thead><tr>
            <th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE">Règle</th>
            <th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE">Avant</th>
            <th style="text-align:left; padding:6px 8px; border-bottom:1px solid #E3DCCE">Après</th>
          </tr></thead>
          <tbody>${changes || '<tr><td style="padding:8px">Aucune modification.</td></tr>'}</tbody>
        </table>
      </div>`;
  }

  function renderReportTab() {
    const host = document.getElementById('tab-body');
    const run = state.run;
    const rep = run.report || {};
    const kind = (rep.extras || {}).kind;
    if (state.tab === 'sources') host.innerHTML = viewSources(run);
    else if (state.tab === 'journal') host.innerHTML = viewJournal(run);
    else if (state.tab === 'poster') host.innerHTML = viewPosterView(run);
    else if (state.tab === 'grille') host.innerHTML = viewRubric(rep);
    else if (state.tab === 'donnees') host.innerHTML = viewData(run);
    else if (state.tab === 'modifs') host.innerHTML = viewDiff(rep);
    else host.innerHTML = viewReport(rep);
    if (state.tab === 'poster') bindPosterButtons();
    host.querySelectorAll('[data-cite]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.tab = 'sources';
        document.querySelectorAll('.tab').forEach((t) => t.setAttribute('aria-selected', String(t.dataset.tab === 'sources')));
        renderReportTab();
        const el = document.getElementById('src-' + btn.dataset.cite);
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          el.classList.add('highlight');
          setTimeout(() => el.classList.remove('highlight'), 2400);
        }
      });
    });
  }

  function renderTab() {
    const host = document.getElementById('tab-body');
    const run = state.run;
    if (state.tab === 'revue') host.innerHTML = viewReview(run);
    else if (state.tab === 'sources') host.innerHTML = viewSources(run);
    else if (state.tab === 'axes') host.innerHTML = viewAxes(run);
    else if (state.tab === 'diapositives') host.innerHTML = viewSlides(run);
    else if (state.tab === 'projet') host.innerHTML = viewProposal(run);
    else host.innerHTML = viewJournal(run);
    bindTab();
  }

  function citeInline(text) {
    // « … [12]. » → pastilles cliquables, texte échappé par morceaux
    const parts = String(text || '').split(/(\[\d+(?:,\s*\d+)*\])/g);
    return parts.map((part) => {
      const m = part.match(/^\[(\d+(?:,\s*\d+)*)\]$/);
      if (!m) return esc(part);
      const nums = m[1].split(',').map((x) => x.trim());
      return citeButtons(nums);
    }).join('');
  }

  function citeButtons(cites) {
    return `<span class="cites">${cites.map((c) => `<button class="cite" data-cite="${c}">${c}</button>`).join('')}</span>`;
  }

  function viewReview(run) {
    const rev = run.review;
    const st = rev.stats;
    return `
      <div class="review-grid">
        <div>
          <h2 class="review-title">${esc(rev.title)}</h2>
          <div class="review-sub">
            Revue rédigée · ${st.n_sources} sources · ${esc(st.year_min || '—')}–${esc(st.year_max || '—')} ·
            ${st.n_themes} axes · chaque énoncé renvoie à sa notice
          </div>
          ${rev.sections.map((sec, i) => `
            <section class="sec ${sec.kind}">
              <h3>${esc(sec.heading)} <span class="n">${String(i + 1).padStart(2, '0')}</span></h3>
              ${(sec.paragraphs || []).length ? '' : `<div class="lead">${esc(sec.lead)}</div>`}
              ${(sec.paragraphs || []).map((para) => `<p class="prose">${citeInline(para)}</p>`).join('')}
              ${sec.evidence.length ? `
                ${(sec.paragraphs || []).length ? '<div class="proof-label">Preuves verbatim</div>' : ''}
                ${sec.evidence.map((ev) => `
                <div class="ev" data-cites="${ev.cites.join(',')}">
                  <p>« ${esc(ev.text)} » ${citeButtons(ev.cites)}</p>
                </div>`).join('')}` : ((sec.paragraphs || []).length ? '' : '<div class="lead">Aucun extrait exploitable dans cette catégorie pour ce corpus.</div>')}
            </section>`).join('')}
          <div class="sec">
            <h3>Axes du corpus</h3>
            <div class="themes-grid" style="margin-top:12px">
              ${rev.themes.map((t, i) => `
                <div class="theme-card">
                  <div class="tlabel"><span class="swatch" style="background:${swatch(i)}"></span>${esc(t.label)}</div>
                  <div class="theme-stats"><span>${t.size} article(s)</span><span>${esc(t.year_min || '—')}–${esc(t.year_max || '—')}</span><span>cit. moy. ${t.mean_citations}</span></div>
                  <div>${(t.keywords || []).map((k) => `<span class="kw">${esc(k)}</span>`).join('')}</div>
                </div>`).join('')}
            </div>
          </div>
        </div>
        <aside class="rail">
          <div class="card">
            <h4>Corpus</h4>
            <div class="kv"><span>Notices récupérées</span><b>${fmt(st.n_retrieved)}</b></div>
            <div class="kv"><span>Abstracts exploitables</span><b>${fmt(st.n_with_abstract)}</b></div>
            <div class="kv"><span>Sources dans la revue</span><b>${fmt(st.n_sources)}</b></div>
            <div class="kv"><span>Fenêtre</span><b>${esc(st.year_min || '—')}–${esc(st.year_max || '—')}</b></div>
            <div class="kv"><span>Citations cumulées</span><b>${fmt(st.total_citations)}</b></div>
          </div>
          <div class="card">
            <h4>Traçabilité</h4>
            <div class="note">${rev.notes.map((n) => '• ' + esc(n)).join('<br><br>')}</div>
          </div>
          <div class="card">
            <h4>Exporter</h4>
            <div class="export-list">${exportButtons(run, 4)}</div>
          </div>
        </aside>
      </div>`;
  }

  function swatch(i) {
    return ['#2e5d4f', '#b8573a', '#7c6a9b', '#3d6e93', '#9a7b4f'][i % 5];
  }

  function viewSources(run) {
    const st = run.review.stats;
    return `
      <div class="sources-toolbar">
        <input class="input" id="src-q" placeholder="Filtrer par titre, auteur, revue…" style="flex:1; min-width:200px" value="${esc(state.sourceQuery)}">
        <select class="select" id="src-sort">
          <option value="score">Tri : score composite</option>
          <option value="citations">Tri : citations</option>
          <option value="year-desc">Tri : année (récent)</option>
          <option value="year-asc">Tri : année (ancien)</option>
        </select>
        <span class="pill">${st.n_sources} notices</span>
      </div>
      <div id="sources-list"></div>`;
  }

  function renderSourcesList() {
    const run = state.run;
    const host = document.getElementById('sources-list');
    if (!host) return;
    let items = [...run.review.sources];
    const q = state.sourceQuery.toLowerCase().trim();
    if (q) {
      items = items.filter((s) => (
        (s.title + ' ' + (s.authors || []).join(' ') + ' ' + (s.venue || '') + ' ' + (s.abstract || ''))
          .toLowerCase().includes(q)
      ));
    }
    const sorters = {
      score: (a, b) => (b.score || 0) - (a.score || 0),
      citations: (a, b) => (b.citations || 0) - (a.citations || 0),
      'year-desc': (a, b) => (b.year || 0) - (a.year || 0),
      'year-asc': (a, b) => (a.year || 0) - (b.year || 0),
    };
    items.sort(sorters[state.sourceSort] || sorters.score);

    host.innerHTML = items.length ? items.map((s) => `
      <article class="source" id="src-${s.n}">
        <div class="source-head">
          <span class="source-n">[${s.n}]</span>
          <div style="flex:1; min-width:0">
            <h4>${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a>` : esc(s.title)}</h4>
            <div class="source-meta">
              <span class="db">${esc(s.source_db)}</span>
              <span>${esc(s.year || 's. d.')}</span>
              ${s.venue ? `<span>· ${esc(s.venue)}</span>` : ''}
              <span>· ${fmt(s.citations)} citations</span>
              ${s.doi ? `<span>· DOI ${esc(s.doi)}</span>` : ''}
              <span>· score ${(s.score || 0).toFixed(2)}</span>
            </div>
            <div class="source-authors">${esc((s.authors || []).slice(0, 6).join(', '))}${(s.authors || []).length > 6 ? ' et al.' : ''}</div>
            <p class="abst ${state.openAbstract.has(s.n) ? '' : 'clamped'}">${esc(s.abstract || 'Abstract indisponible pour cette notice.')}</p>
            <div class="source-actions">
              <button class="link-btn" data-toggle-abs="${s.n}">${state.openAbstract.has(s.n) ? 'Réduire' : 'Lire l’abstract'}</button>
              <button class="link-btn" data-copy-cite="${s.n}">Copier la citation APA</button>
              ${s.doi ? `<a class="link-btn" href="https://doi.org/${esc(s.doi)}" target="_blank" rel="noopener">Ouvrir le DOI ↗</a>` : ''}
              ${s.pdf ? `<a class="link-btn" href="${esc(s.pdf)}" target="_blank" rel="noopener">PDF ↗</a>` : ''}
            </div>
          </div>
        </div>
      </article>`).join('') : '<div class="card"><div class="muted small">Aucune source ne correspond à ce filtre.</div></div>';
  }

  function apaCitation(s) {
    const names = (s.authors || []).map((a) => {
      const parts = a.split(' ');
      const last = parts.pop();
      const initials = parts.map((p) => p[0] + '.').join(' ');
      return `${last}, ${initials}`.trim();
    });
    let authors;
    if (!names.length) authors = 'Auteur inconnu';
    else if (names.length === 1) authors = names[0];
    else if (names.length === 2) authors = `${names[0]}, & ${names[1]}`;
    else authors = `${names[0]}, et al.`;
    const doi = s.doi ? ` https://doi.org/${s.doi}` : (s.url ? ' ' + s.url : '');
    return `${authors} (${s.year || 's. d.'}). ${s.title}. ${s.venue || ''}.${doi}`.replace(/\s+/g, ' ').trim();
  }

  function viewAxes(run) {
    const rev = run.review;
    return `
      <div class="themes-grid">
        ${rev.themes.map((t, i) => `
          <div class="theme-card">
            <div class="tlabel"><span class="swatch" style="background:${swatch(i)}"></span>${esc(t.label)}
              <button class="link-btn" style="margin-left:auto; font-size:11.5px" data-rename="${i}">renommer</button>
            </div>
            <div class="theme-stats"><span>${t.size} article(s)</span><span>${esc(t.year_min || '—')}–${esc(t.year_max || '—')}</span><span>cit. moy. ${t.mean_citations}</span></div>
            <div>${(t.keywords || []).map((k) => `<span class="kw">${esc(k)}</span>`).join('')}</div>
            <div class="members">Références : ${t.paper_ids.map((n) => `<button class="cite" data-cite="${n}">${n}</button>`).join(' ')}</div>
          </div>`).join('')}
      </div>

      <div style="display:flex; gap:8px; margin:22px 0 0; align-items:center; flex-wrap:wrap">
        <button class="chip" data-fig="map" aria-pressed="${state.figure === 'map'}">Carte thématique</button>
        <button class="chip" data-fig="timeline" aria-pressed="${state.figure === 'timeline'}">Chronologie</button>
        <a class="btn btn-ghost btn-sm" style="margin-left:auto" href="/api/runs/${run.id}/artifacts/figure.svg?kind=${state.figure}" download>
          Télécharger le SVG
        </a>
      </div>
      <div class="figure-frame">
        <img src="/api/runs/${run.id}/artifacts/figure.svg?kind=${state.figure}&t=${Date.now()}" alt="Figure générée à partir du corpus">
      </div>
      <p class="small muted" style="margin-top:10px">Figure calculée localement à partir des métadonnées du corpus — aucun rendu génératif. Les points sont proportionnels au nombre de citations.</p>`;
  }

  function buildSlides(run) {
    const rev = run.review;
    const st = rev.stats;
    const slides = [
      { type: 'cover', title: run.query, lines: [`${st.n_sources} sources · ${st.year_min}–${st.year_max} · ${st.n_themes} axes`] },
      { type: 'kpi', title: 'Le corpus en un coup d’œil', lines: [
        `${st.n_sources} sources lues`, `${st.n_themes} axes thématiques`,
        `${st.year_min}–${st.year_max}`, `${fmt(st.total_citations)} citations cumulées`] },
      { type: 'plan', title: 'Plan de la revue', lines: rev.sections.map((s, i) => `${String(i + 1).padStart(2, '0')} · ${s.heading}`) },
      ...rev.sections.map((s) => ({ type: 'section', title: s.heading, lines: [s.lead, ...s.evidence.slice(0, 2).map((e) => `« ${e.text} » [${e.cites.join(',')}]`)] })),
      { type: 'table', title: 'Axes thématiques et force des preuves', lines: rev.themes.map((t) => `${t.label} — ${t.size} art. · ${t.year_min}–${t.year_max} · cit. moy. ${t.mean_citations}`) },
      { type: 'sources', title: 'Sources principales', lines: rev.top_sources.slice(0, 6).map((s) => `[${s.n}] ${s.title} (${s.year || 's. d.'})`) },
      { type: 'notes', title: 'Traçabilité & relecture humaine', lines: rev.notes },
    ];
    return slides;
  }

  function viewSlides(run) {
    const slides = buildSlides(run);
    return `
      <div style="display:flex; align-items:center; gap:10px; margin-bottom:16px; flex-wrap:wrap">
        <div>
          <div class="eyebrow">Deck généré</div>
          <h2 class="review-title" style="margin:4px 0 2px">${slides.length} diapositives, notes d’orateur incluses</h2>
          <div class="small muted">Chaque diapositive reprend un extrait sourcé ; les notes contiennent la citation complète et sa référence.</div>
        </div>
        <a class="btn btn-primary btn-sm" style="margin-left:auto" href="/api/runs/${run.id}/export/pptx">Télécharger le .pptx</a>
      </div>
      <div class="slides-strip">
        ${slides.map((s, i) => `
          <div class="slide-thumb ${s.type === 'cover' ? 'dark' : ''}">
            <div class="stitle">${esc(s.title.length > 78 ? s.title.slice(0, 76) + '…' : s.title)}</div>
            <ul class="sbullets">
              ${s.lines.slice(0, 4).map((l) => `<li>${esc(l.length > 110 ? l.slice(0, 108) + '…' : l)}</li>`).join('')}
            </ul>
            <div class="snum">${i + 1}/${slides.length}</div>
          </div>`).join('')}
      </div>
      <div class="card" style="margin-top:18px">
        <h4>Notes d’orateur — diapositive 4</h4>
        <div class="note">${esc((slides[3]?.lines || []).join('\n\n'))}</div>
      </div>`;
  }

  function viewProposal(run) {
    const p = run.proposal;
    if (!p) return '<div class="card">Aucune trame pour ce run.</div>';
    return `
      <div style="display:flex; align-items:flex-start; gap:12px; flex-wrap:wrap; margin-bottom:14px">
        <div>
          <div class="eyebrow">Trame de financement</div>
          <h2 class="review-title" style="margin:4px 0 2px">${esc(p.title)}</h2>
          <div class="small muted">Ancrée sur les lacunes déclarées par la littérature — budget et calendrier à compléter.</div>
        </div>
        <a class="btn btn-primary btn-sm" style="margin-left:auto" href="/api/runs/${run.id}/export/proposal">Télécharger le .docx</a>
      </div>
      ${p.sections.map((sec) => `
        <section class="sec">
          <h3>${esc(sec.heading)}</h3>
          ${(sec.paragraphs || []).map((t) => `<p style="font-size:14.5px; color:var(--ink-soft)">${esc(t)}</p>`).join('')}
          ${(sec.bullets || []).map((t) => `<div class="ev"><p>• ${esc(t)}</p></div>`).join('')}
          ${(sec.evidence || []).map((ev) => `<div class="ev"><p>« ${esc(ev.text)} » ${citeButtons(ev.cites)}</p></div>`).join('')}
        </section>`).join('')}`;
  }

  function viewJournal(run) {
    const st = run.review.stats;
    return `
      <div class="card">
        <h4>Journal d'exécution</h4>
        ${run.steps.map((s) => `
          <div class="kv" style="align-items:flex-start; gap:14px">
            <span><b>${esc(s.label)}</b><br><span class="tiny muted">${esc(s.detail)}</span></span>
            <b>${s.duration_ms} ms</b>
          </div>`).join('')}
        <div class="kv"><span>Durée cumulée</span><b>${(run.elapsed_ms / 1000).toFixed(2)} s</b></div>
      </div>

      <div class="card" style="margin-top:12px">
        <h4>Bases interrogées</h4>
        ${Object.entries(run.search.per_source || {}).map(([db, n]) => `<div class="kv"><span>${esc(db)}</span><b>${n} notice(s)</b></div>`).join('')}
        ${Object.entries(run.search.errors || {}).map(([db, e]) => `<div class="kv"><span>${esc(db)}</span><b style="color:var(--terra)">${esc(e)}</b></div>`).join('')}
        <div class="kv"><span>Après fusion et déduplication</span><b>${run.search.retrieved}</b></div>
      </div>

      <div class="card" style="margin-top:12px">
        <h4>Paramètres</h4>
        <div class="kv"><span>Mode</span><b>${esc(run.mode_label)}</b></div>
        <div class="kv"><span>Sources dans la synthèse</span><b>${st.n_sources} / ${st.n_retrieved}</b></div>
        <div class="kv"><span>Identifiant du run</span><b>${esc(run.id)}</b></div>
        <div class="kv"><span>Parent</span><b>${esc(run.parent_id || '—')}</b></div>
      </div>

      <div class="card" style="margin-top:12px">
        <h4>Méthode</h4>
        <div class="note">
          1. Requêtes parallèles sur OpenAlex, arXiv et PubMed, fusion par DOI et titre normalisé.<br><br>
          2. Reconstruction des abstracts (index inversé OpenAlex), tokenisation, TF-IDF.<br><br>
          3. k-means déterministe (k = 2–4) sur les vecteurs TF-IDF du titre et de l'abstract.<br><br>
          4. Sélection extractive des phrases par signaux (amorces méthodologiques, chiffres, marqueurs de limite), une phrase par article au premier passage.<br><br>
          5. Annotation systématique des citations, export .docx / .pptx / .bib / .ris / .csv / .svg.
        </div>
      </div>`;
  }

  /* ------------------------------------------------------------------ */
  /* exports                                                            */
  /* ------------------------------------------------------------------ */
  function exportButtons(run, limit) {
    const all = [
      ['docx', 'Revue — Word (.docx)', '⤓'],
      ['pptx', 'Diapositives (.pptx)', '⤓'],
      ['bib', 'Bibliographie BibTeX', '⤓'],
      ['ris', 'Bibliographie RIS', '⤓'],
      ['md', 'Revue — Markdown', '⤓'],
      ['csv', 'Notices (.csv)', '⤓'],
      ['poster', 'Poster vectoriel (.svg)', '▦'],
      ['png', 'Poster raster (.png)', '▦'],
    ];
    const allowed = new Set(run.artifacts || ['docx', 'pptx', 'bib', 'md']);
    const filtered = all.filter(([fmt]) => allowed.has(fmt));
    if (run.proposal) filtered.unshift(['proposal', 'Trame de projet (.docx)', '◆']);
    const list = limit ? filtered.slice(0, limit) : filtered;
    return list.map(([fmt, label]) => `
      <a class="export-btn" href="/api/runs/${run.id}/export/${fmt}">
        <span style="opacity:.55">${fmt === 'proposal' ? '◆' : '⤓'}</span>${esc(label)}
      </a>`).join('');
  }

  function openExports() {
    const run = state.run;
    const ov = document.createElement('div');
    ov.className = 'overlay';
    ov.innerHTML = `
      <div class="progress-card" style="width:min(520px,100%)">
        <div class="eyebrow">Exporter</div>
        <h3 style="margin:6px 0 4px">Artefacts de ce run</h3>
        <div class="small muted" style="margin-bottom:16px">Tous les fichiers sont générés à partir du corpus réel. Les formats Office restent éditables.</div>
        <div class="export-list">
          ${exportButtons(run)}
          <a class="export-btn" href="/api/runs/${run.id}/artifacts/figure.svg?kind=map" download><span style="opacity:.55">⤓</span>Carte thématique (.svg)</a>
          <a class="export-btn" href="/api/runs/${run.id}/artifacts/figure.svg?kind=timeline" download><span style="opacity:.55">⤓</span>Chronologie (.svg)</a>
        </div>
        <div style="display:flex; gap:8px; margin-top:16px">
          <button class="btn btn-ghost btn-block" id="close-exp">Fermer</button>
        </div>
      </div>`;
    document.body.appendChild(ov);
    ov.addEventListener('click', (e) => { if (e.target === ov) ov.remove(); });
    ov.querySelector('#close-exp').addEventListener('click', () => ov.remove());
  }

  /* ------------------------------------------------------------------ */
  /* interactions des onglets                                           */
  /* ------------------------------------------------------------------ */
  function bindTab() {
    // citations -> source
    stage.querySelectorAll('[data-cite]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const n = Number(btn.dataset.cite);
        state.tab = 'sources';
        document.querySelectorAll('.tab').forEach((t) => t.setAttribute('aria-selected', String(t.dataset.tab === 'sources')));
        renderTab();
        const el = document.getElementById('src-' + n);
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          el.classList.add('highlight');
          setTimeout(() => el.classList.remove('highlight'), 2400);
        }
        toast('Source [' + n + ']');
      });
    });

    const srcQ = document.getElementById('src-q');
    if (srcQ) {
      srcQ.addEventListener('input', window.SCHOLIA.debounce(() => {
        state.sourceQuery = srcQ.value;
        renderSourcesList();
        bindTab();
      }, 220));
    }
    const srcSort = document.getElementById('src-sort');
    if (srcSort) {
      srcSort.value = state.sourceSort;
      srcSort.addEventListener('change', () => {
        state.sourceSort = srcSort.value;
        renderSourcesList();
        bindTab();
      });
    }
    if (document.getElementById('sources-list')) { renderSourcesList(); }

    stage.querySelectorAll('[data-toggle-abs]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const n = Number(btn.dataset.toggleAbs);
        if (state.openAbstract.has(n)) state.openAbstract.delete(n);
        else state.openAbstract.add(n);
        renderSourcesList();
        bindTab();
      });
    });
    stage.querySelectorAll('[data-copy-cite]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const n = Number(btn.dataset.copyCite);
        const src = state.run.review.sources.find((s) => s.n === n);
        if (!src) return;
        try {
          await navigator.clipboard.writeText(apaCitation(src));
          toast('Citation APA copiée');
        } catch (e) {
          toast(apaCitation(src).slice(0, 90) + '…');
        }
      });
    });

    stage.querySelectorAll('[data-rename]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const idx = Number(btn.dataset.rename);
        const current = state.run.review.themes[idx]?.label || '';
        const label = window.prompt('Renommer cet axe thématique', current);
        if (!label || label.trim() === current) return;
        try {
          await api(`/api/runs/${state.run.id}/themes/${idx}`, {
            method: 'PATCH',
            body: JSON.stringify({ label: label.trim() }),
          });
          state.run.review.themes[idx].label = label.trim();
          renderRun();
          toast('Axe renommé');
        } catch (e) { toast('Renommage impossible : ' + e.message); }
      });
    });

    stage.querySelectorAll('[data-fig]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.figure = btn.dataset.fig;
        renderTab();
      });
    });
  }

  /* ------------------------------------------------------------------ */
  /* dock                                                               */
  /* ------------------------------------------------------------------ */
  document.getElementById('dock-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const value = dockInput.value.trim();
    const mode = dockMode.value;
    if (!value) { toast('Écrivez une question ou une contrainte.'); return; }
    dockInput.value = '';
    if (!state.run) {
      startRun({ query: value, mode, sources: ['openalex', 'arxiv', 'pubmed'] });
      return;
    }
    if (state.run.kind === 'document') {
      askDocument(value);
      return;
    }
    if (TEXT_MODES.has(mode) || REPORT_MODES.has(mode)) {
      // pas d'affinage : ces modes produisent un livrable complet, on relance proprement
      startRun({ query: value, mode, sources: ['openalex', 'arxiv', 'pubmed'] });
      return;
    }
    // affiner : nouvelle requête dérivée de la précédente
    if (state.busy) return;
    state.busy = true;
    topPill.textContent = 'run en cours';
    topPill.className = 'pill warn';
    const derived = /^(sur|pour|autour|concernant)\b/i.test(value) ? `${state.run.query} — ${value}` : `${state.run.query} — ${value}`;
    const progress = showProgress(derived, mode);
    try {
      const run = await api(`/api/runs/${state.run.id}/refine`, {
        method: 'POST',
        body: JSON.stringify({ instruction: value, mode }),
      });
      progress.finish();
      state.run = run;
      state.tab = mode === 'grant' ? 'projet' : 'revue';
      history.replaceState({}, '', '/app?run=' + run.id);
      renderRun();
      refreshRuns();
      toast('Run affiné · ' + run.review.stats.n_sources + ' sources');
    } catch (err) {
      progress.fail(err.message);
      toast('Échec : ' + err.message);
    } finally {
      state.busy = false;
      topPill.textContent = 'run chargé';
      topPill.className = 'pill accent';
    }
  });

  const mobileNew = document.getElementById('mobile-new');
  if (mobileNew) mobileNew.addEventListener('click', () => {
    history.replaceState({}, '', '/app');
    renderEmpty();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
  document.getElementById('new-run').addEventListener('click', () => {
    history.replaceState({}, '', '/app');
    renderEmpty();
  });
  document.getElementById('top-tools').addEventListener('click', () => {
    // le tiroir est géré par common.js via [data-open-tools]
    document.querySelector('[data-open-tools]').click();
  });

  init();
})();
