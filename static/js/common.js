/* Scholia — utilitaires partagés + tiroir « outils gratuits » */
const SCHOLIA = (() => {
  const MODES = {
    lite: { label: 'Lite', desc: 'Recherche rapide, 12 sources, synthèse courte' },
    review: { label: 'Revue de littérature', desc: '40 sources lues, synthèse thématique sourcée' },
    slides: { label: 'Diapositives', desc: 'Deck PowerPoint éditable avec notes d’orateur' },
    figure: { label: 'Figure scientifique', desc: 'Carte thématique et chronologie exportables en SVG' },
    grant: { label: 'Projet de financement', desc: 'Trame de projet : état de l’art, objectifs, risques' },
    pdf: { label: 'Lecture de PDF', desc: 'Texte intégral d’un PDF : structure et extraits cités par page' },
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  const fmt = (n) => (n == null ? '—' : Number(n).toLocaleString('fr-FR'));

  function toast(message, ms = 3200) {
    let host = document.getElementById('toasts');
    if (!host) {
      host = document.createElement('div');
      host.id = 'toasts';
      host.className = 'toasts';
      document.body.appendChild(host);
    }
    const el = document.createElement('div');
    el.className = 'toast';
    el.textContent = message;
    host.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translateY(6px)';
      el.style.transition = 'all .3s ease';
      setTimeout(() => el.remove(), 320);
    }, ms);
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
    const text = await res.text();
    let data;
    try { data = text ? JSON.parse(text) : {}; } catch (e) { data = { raw: text }; }
    if (!res.ok) throw new Error(data.error || data.detail || `Erreur ${res.status}`);
    return data;
  }

  const debounce = (fn, ms = 300) => {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  };

  /* ----------------------- tiroir outils ----------------------- */
  const TOOLS = [
    { id: 'summarize', label: 'Résumé de paragraphe', ph: 'Collez un paragraphe ou une section entière…', need: true },
    { id: 'humanize', label: 'Humaniseur', ph: 'Collez un texte généré que vous voulez rendre plus naturel…', need: true },
    { id: 'detect', label: 'Détecteur de signaux IA', ph: 'Collez un texte à analyser (au moins trois phrases)…', need: true },
    { id: 'outline', label: 'Plan automatique', ph: 'Collez le texte dont vous voulez extraire un plan…', need: true },
    { id: 'citation', label: 'Générateur de citation', ph: 'Titre d’article, DOI ou question…', need: false },
  ];

  const SAMPLE = 'La privation de sommeil est un phénomène de plus en plus répandu dans les sociétés contemporaines. Il est important de noter que la consolidation mnésique dépend étroitement des phases de sommeil paradoxal et de sommeil profond. De plus, plusieurs études montrent que la restriction chronique du sommeil altère les performances de rappel différé. En outre, il convient de souligner que les mécanismes moléculaires demeurent partiellement élucidés. En conclusion, il est crucial de poursuivre les recherches sur ce sujet essentiel.';

  function buildDrawer() {
    const el = document.createElement('div');
    el.className = 'overlay hidden';
    el.id = 'tool-overlay';
    el.innerHTML = `
      <div class="drawer" role="dialog" aria-label="Outils gratuits">
        <header>
          <h3>Outils gratuits</h3>
          <span class="pill">sans compte</span>
          <button class="btn btn-quiet btn-sm" style="margin-left:auto" id="tool-close">Fermer ✕</button>
        </header>
        <div class="body">
          <div class="tool-tabs" id="tool-tabs">
            ${TOOLS.map((t, i) => `<button class="tool-tab ${i === 0 ? 'on' : ''}" data-tool="${t.id}">${esc(t.label)}</button>`).join('')}
          </div>
          <textarea id="tool-input" placeholder="${esc(TOOLS[0].ph)}"></textarea>
          <div style="display:flex; gap:8px; align-items:center">
            <button class="btn btn-accent btn-sm" id="tool-run">Analyser</button>
            <button class="btn btn-ghost btn-sm" id="tool-sample">Exemple</button>
            <span class="tiny muted" id="tool-note"></span>
          </div>
          <div id="tool-out"></div>
        </div>
      </div>`;
    document.body.appendChild(el);

    let current = 'summarize';
    const $ = (id) => el.querySelector('#' + id);
    const input = $('tool-input');
    const out = $('tool-out');

    el.addEventListener('click', (e) => { if (e.target === el) el.classList.add('hidden'); });
    $('tool-close').addEventListener('click', () => el.classList.add('hidden'));
    $('tool-sample').addEventListener('click', () => { input.value = SAMPLE; });

    $('tool-tabs').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-tool]');
      if (!btn) return;
      current = btn.dataset.tool;
      el.querySelectorAll('.tool-tab').forEach((b) => b.classList.toggle('on', b === btn));
      const def = TOOLS.find((t) => t.id === current);
      input.placeholder = def.ph;
      $('tool-note').textContent = current === 'citation' ? 'Interroge OpenAlex en direct' : '';
      out.innerHTML = '';
    });

    async function run() {
      const value = input.value.trim();
      if (!value) { toast('Ajoutez d’abord du texte à analyser.'); return; }
      out.innerHTML = '<div class="skeleton" style="height:80px"></div>';
      try {
        if (current === 'citation') {
          const data = await api('/api/tools/citation?q=' + encodeURIComponent(value));
          out.innerHTML = data.records.length ? data.records.map((r) => `
            <div class="out-box" style="margin-bottom:8px">
              <b>${esc(r.title)}</b><br>
              <span class="small muted">${esc((r.authors || []).slice(0, 4).join(', '))} ${r.authors.length > 4 ? 'et al.' : ''} (${r.year || 's. d.'}). ${esc(r.venue || '')}</span><br>
              <span class="small" style="color:var(--accent)">https://doi.org/${esc(r.doi || '')}</span>
            </div>`).join('') : '<div class="out-box">Aucun résultat.</div>';
          return;
        }
        const data = await api('/api/tools/' + current, { method: 'POST', body: JSON.stringify({ text: value }) });
        out.innerHTML = renderTool(current, data);
        out.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      } catch (err) {
        out.innerHTML = `<div class="out-box" style="color:var(--terra)">${esc(err.message)}</div>`;
      }
    }

    $('tool-run').addEventListener('click', run);
    return { el, open: () => { el.classList.remove('hidden'); input.focus(); } };
  }

  function renderTool(kind, d) {
    if (d.error) return `<div class="out-box" style="color:var(--terra)">${esc(d.error)}</div>`;
    if (kind === 'summarize') {
      return `
        <div class="card" style="margin-bottom:10px">
          <h4>Compression</h4>
          <div class="kv"><span>Phrases</span><b>${d.stats.sentences}</b></div>
          <div class="kv"><span>Mots (original → résumé)</span><b>${d.stats.words} → ${d.stats.summary_words}</b></div>
          <div class="kv"><span>Gain</span><b>${esc(d.stats.compression)}</b></div>
        </div>
        <div class="out-box">${esc(d.paragraph)}</div>
        <div style="margin-top:10px">${d.bullets.map((b) => `<div class="out-box" style="margin-bottom:6px">• ${esc(b.text)}</div>`).join('')}</div>
        <p class="tiny muted" style="margin-top:10px">${esc(d.method)}</p>`;
    }
    if (kind === 'humanize') {
      return `
        <div class="out-box">${esc(d.text)}</div>
        <div class="card" style="margin-top:12px">
          <h4>${d.n_changes} modification(s)</h4>
          ${d.changes.map((c) => `<div class="kv"><span>${esc(c.before || '—')} → <b>${esc(c.after || 'supprimé')}</b></span><span class="tiny muted">${esc(c.reason)}</span></div>`).join('') || '<div class="small muted">Aucune règle ne s’applique.</div>'}
        </div>
        <p class="tiny muted" style="margin-top:10px">${esc(d.method)}</p>`;
    }
    if (kind === 'detect') {
      return `
        <div class="score-ring">
          <div class="ring" style="--p:${d.score}"><span>${d.score}</span></div>
          <div><b>${esc(d.label)}</b><div class="small muted">Indice heuristique de génération (0–100)</div></div>
        </div>
        <div class="card" style="margin-top:12px">
          <h4>Signaux</h4>
          ${d.signals.map((s) => `<div class="kv"><span><b>${esc(s.name)}</b> — ${esc(s.detail)}</span></div>`).join('')}
        </div>
        <div class="card" style="margin-top:10px">
          <h4>Métriques</h4>
          ${Object.entries(d.metrics).map(([k, v]) => `<div class="kv"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('')}
        </div>
        <p class="tiny muted" style="margin-top:10px">${esc(d.method)}</p>`;
    }
    if (kind === 'outline') {
      return `<div class="card">${d.sections.map((s, i) => `
        <div style="padding:10px 0; border-bottom:1px dashed var(--line)">
          <b>${i + 1}. ${esc(s.heading)}</b>
          <div style="margin-top:6px">${s.bullets.map((b) => `<div class="small muted">— ${esc(b)}</div>`).join('')}</div>
        </div>`).join('')}</div>
        <p class="tiny muted" style="margin-top:10px">${esc(d.method)}</p>`;
    }
    return '';
  }

  document.addEventListener('DOMContentLoaded', () => {
    const drawer = buildDrawer();
    document.querySelectorAll('[data-open-tools]').forEach((btn) => {
      btn.addEventListener('click', (e) => { e.preventDefault(); drawer.open(); });
    });
    window.SCHOLIA_TOOLS = drawer;
  });

  return { MODES, esc, fmt, toast, api, debounce };
})();

window.SCHOLIA = SCHOLIA;
