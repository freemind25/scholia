/* Landing — sélection du mode et lancement vers l'espace de travail */
(() => {
  const { MODES } = window.SCHOLIA;
  const form = document.getElementById('composer');
  const textarea = document.getElementById('query');
  const chips = document.querySelectorAll('#modes .chip');
  const desc = document.getElementById('mode-desc');
  let mode = 'review';

  chips.forEach((chip) => {
    chip.addEventListener('click', () => {
      mode = chip.dataset.mode;
      chips.forEach((c) => c.setAttribute('aria-pressed', String(c === chip)));
      desc.textContent = MODES[mode]?.desc || '';
    });
  });

  document.querySelectorAll('[data-fill]').forEach((btn) => {
    btn.addEventListener('click', () => {
      textarea.value = btn.dataset.fill;
      textarea.focus();
      textarea.setSelectionRange(textarea.value.length, textarea.value.length);
    });
  });

  textarea.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const q = textarea.value.trim();
    if (q.length < 3) {
      textarea.focus();
      textarea.style.outline = '2px solid rgba(184,87,58,.4)';
      setTimeout(() => { textarea.style.outline = 'none'; }, 1200);
      return;
    }
    const sources = [...document.querySelectorAll('[data-src]:checked')].map((i) => i.dataset.src);
    const params = new URLSearchParams({ q, mode, sources: sources.join(',') });
    window.location.href = '/app?' + params.toString();
  });

  // petite mise en avant des exemples de démonstration
  const steps = document.querySelectorAll('.demo-step.live');
  if (steps.length) {
    let i = 0;
    const labels = [
      'Regroupement thématique…',
      'Sélection des preuves…',
      'Rédaction sourcée…',
      'Vérification des citations…',
    ];
    setInterval(() => {
      steps.forEach((el) => {
        el.childNodes[el.childNodes.length - 1].textContent = labels[i % labels.length];
      });
      i += 1;
    }, 2600);
  }
})();
