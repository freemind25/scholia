# Audit d'intégration — Scholia face au périmètre « recherche scientifique » de Yila

**Deuxième passe** — 26 novembre 2026 · **Cible** : https://scholia-2026.vercel.app ·
**Méthode** : audit automatisé en production (`verif_integration.py`) + **24 tests** hors ligne (`pytest`).
Aucun mock : chaque chiffre ci-dessous vient d'un appel réel.

Référence : taxonomie publiée sur `yila.ai/fr` — sept entrées principales (Lite, Recherche
bibliographique, Revue de littérature, Diapositives, Figure scientifique, Projet de financement,
Humanizer), trois familles (*Recherche & Lecture*, *Rédaction & Subventions*, *Visuels & Analyse*) et
trois promesses transverses (chaque affirmation sourcée, privé par défaut, livrables éditables).

---

## 1. Matrice de couverture (après corrections)

Légende : ✅ couvert et vérifié en production · ⚠️ partiel assumé · ❌ absent.

### Recherche & Lecture

| Fonctionnalité d'origine | Équivalent Scholia | Statut | Preuve mesurée |
| --- | --- | --- | --- |
| Recherche bibliographique | `GET /api/search` | ✅ | 37 notices en 0,6–1,2 s — OpenAlex 20, arXiv 10, PubMed 8, **0 erreur** |
| Revue de littérature | mode `review` | ✅ | 33 sources, 3 axes, 1 849 citations, 7 exports 200, **0 citation orpheline** |
| Lecture d'articles (PDF) | mode `pdf` | ✅ | 15 p. / 6 537 mots en 1,9 s ; citations p. 3-4-5 ; exports `docx_doc` 39 357 o, `md_doc` 5 201 o |
| Validation du sujet et de la lacune | **mode `gap`** (ajouté) | ✅ | Verdict rendu en 1,1 s : « Lacune plausible — à confirmer par une recherche systématique », score 0–100, tableau de 5 signaux |
| Design de recherche et plan d'analyse | **mode `design`** (ajouté) | ✅ | « Travail computationnel / banc d'essai » détecté en 0,9 s ; 3 tableaux (designs, analyses, calendrier 18 mois) |

### Rédaction & Subventions

| Fonctionnalité d'origine | Équivalent Scholia | Statut | Preuve mesurée |
| --- | --- | --- | --- |
| Projet de financement | mode `grant` | ✅ | 36 sources, `proposal.docx` 200 (OOXML valide) |
| Humanizer | `POST /api/tools/humanize` | ⚠️ | Opérationnel (200, substitutions tracées) mais **règles déterministes**, pas de reformulation générative — choix assumé (aucun LLM) |
| Polissage de manuscrit | **mode `polish`** (ajouté) | ✅ | 5 modifications en 0,13 s : formules creuses supprimées, phrase de 53 mots scindée (53 → 40 mots), journal avant/après exportable |
| Rédaction / composition de manuscrit | **mode `manuscript`** (ajouté) | ✅ | Assemblage IMRaD en 1,2 s : 10 sections (Résumé, Introduction, Méthode, Résultats, 5 axes, Discussion, Limites, Conclusion) + bibliographie |
| Évaluation par les pairs simulée | **mode `peer`** (ajouté) | ✅ | Grille 9 critères en 0,13 s : score 83 %, « Révisions mineures », 6 présents / 3 partiels / 0 absents, chaque critère justifié par une phrase du manuscrit |

### Visuels & Analyse

| Fonctionnalité d'origine | Équivalent Scholia | Statut | Preuve mesurée |
| --- | --- | --- | --- |
| Diapositives | mode `slides` | ✅ | 36 sources, `pptx` 200 (12 diapositives + notes) |
| Figure scientifique | mode `figure` | ✅ | Carte + chronologie SVG 200, `csv` 200, `bib` 200 |
| Poster académique | **mode `poster`** (ajouté) | ✅ | SVG 200 + **PNG 2400 × 1697** (signature vérifiée) + `.docx`, en 2,7 s |
| Analyse de données | **mode `data`** (ajouté) | ✅ | 5 tableaux (descriptif, bases, années, revues, top cités) + 3 graphiques SVG 200 + `csv` 200, en 1,0 s |

### Promesses transverses

| Promesse | Scholia | Statut | Preuve |
| --- | --- | --- | --- |
| « Chaque affirmation est reliée à une source » | citations numérotées, pages pour les PDF | ✅ | **131 liens de citation contrôlés sur 10 runs de corpus, 0 orphelin** |
| Livrables éditables | `.docx`, `.pptx`, `.bib`, `.ris`, `.md`, `.csv`, `.svg`, `.png` | ✅ | **39 exports testés sur 12 modes, tous 200**, signatures OOXML/PNG vérifiées |
| « Privé par défaut » | aucun envoi à un tiers, stockage local | ⚠️ | Pas de compte ni de télémétrie, mais stockage **éphémère** sur Vercel et run lisible par son URL |
| Traçabilité | journal d'étapes horodaté | ✅ | 12 runs, durées par étape, base d'origine de chaque source |

**Bilan : 15 fonctions sur 16 pleinement couvertes, 1 partielle assumée (Humanizer), 0 absence.**

---

## 2. Ce que la deuxième passe a ajouté

| Mode | Rôle | Sorties |
| --- | --- | --- |
| `poster` | poster trois colonnes (problème / méthode / résultats) | SVG vectoriel, PNG 2400 × 1697, `.docx` |
| `peer` | grille déterministe en neuf points sur un manuscrit | `.docx`, `.md` |
| `manuscript` | assemblage IMRaD sourcé | `.docx`, `.md`, `.bib` |
| `data` | statistiques descriptives + trois graphiques | `.csv`, `.docx`, SVG |
| `gap` | verdict explicite sur la lacune | `.docx`, `.md`, `.bib` |
| `design` | design, échantillon, plan d'analyse, calendrier | `.docx`, `.md`, `.bib` |
| `polish` | passe de lisibilité avec journal des modifications | `.docx`, `.md` |

Sept modules Python (`app/poster.py`, `peer.py`, `manuscript.py`, `datalab.py`, `gap.py`, `design.py`,
`polish.py`) + un socle d'export commun (`app/report.py`). **Aucun appel à un modèle de langage** :
tout repose sur des règles, des statistiques de corpus et de la mise en page vectorielle.

L'API passe de 21 à **26 routes** ; `/api/health` expose désormais **13 modes**.

Les images sont **autoportantes** : le SVG du poster et les trois graphiques voyagent dans le run
lui-même, et le PNG est produit par `POST /api/render/poster.png` à partir du poster transmis —
aucune image ne dépend donc du stockage de l'instance qui a servi la requête.

---

## 3. Défauts trouvés et corrigés

| Défaut | Symptôme constaté | Cause | Correctif | Verrou |
| --- | --- | --- | --- | --- |
| Export PDF cassé | `export/docx_doc` et `md_doc` → **400** | garde-fou `fmt not in MEDIA` appliqué avant la branche document | formats autorisés | `tests/test_api.py` (6 tests) |
| Axes mal nommés | « Accurate », « Experiments », « Contact » | vocabulaire générique absent du filtre | dictionnaire étendu, seuils de pureté, locutions prioritaires | libellés revérifiés sur 5 requêtes |
| Mots-clés recopiés entre axes | même liste pour chaque axe | parcours dans l'ordre du corpus | classement par pureté × exclusivité | idem |
| Fragments d'axes | « Non-rapid », « Time-series » seuls | unigrammes composés admis | exclusion des jetons à trait d'union | idem |
| Titre de poster brut | requête en minuscules, byline débordante | pas de mise en forme | casse initiale + alignement à droite mesuré | `test_poster_svg_and_png` |
| Titre de run illisible | tout le manuscrit affiché en H1 pour `peer`/`polish` | `query` = texte intégral | libellé court tronqué à 88 caractères | vérifié en production |
| Images 404 en production | poster et graphiques absents (`404`) quand la requête tombait sur une autre instance | images servies par URL, donc liées au stockage local de l'instance | SVG embarqué dans le run + PNG rendu par `POST /api/render/poster.png` | 3 images chargées sur 3, aucune erreur console |
| Poster SVG illisible | textes superposés dans le navigateur | retours à la ligne calculés avec DejaVu, substituts de police côté navigateur | `textLength` + `lengthAdjust` sur chaque ligne, aperçu affiché depuis le PNG serveur | capture navigateur vérifiée |

---

## 4. Limites assumées (à ne pas confondre avec des bugs)

1. **Aucun LLM.** Humanizer, polissage et synthèse sont extractifs ou à règles : pas de reformulation
   créative, pas de style généré. C'est la conséquence directe du choix produit.
2. **Évaluation par les pairs = grille de complétude**, pas un jugement scientifique. Le score mesure la
   présence de neuf éléments (question, méthode, chiffres, incertitude, limites, données, éthique…).
3. **Analyse de données descriptive** : pas de test inférentiel sur les notices (les abstracts ne
   contiennent pas les données individuelles).
4. **Stockage éphémère sur Vercel** : les runs et PDF disparaissent au redéploiement ; l'interface bascule
   sur les endpoints sans état (`/api/documents/analyse`, `/api/documents/ask`).
5. **Recherche fédérée** dépendante des quotas publics (OpenAlex, arXiv, PubMed) ; dégradation gracieuse
   si une base limite le débit (`errors` renvoyé par `/api/search`).

---

## 5. Reproductibilité

```bash
python verif_integration.py          # 12 modes + PDF + outils + recherche, en production
cd scholia && python -m pytest tests -q   # 24 tests, hors ligne
```

Couverture des tests : noyau de synthèse, exports (dont PDF et rapports), 7 modes ajoutés, contrats HTTP
(`/api/health`, exports de run, endpoints sans état), figure SVG, poster SVG+PNG, grille d'évaluation,
polissage, statistiques, lacune, design, manuscrit.

## Versionnement des assets et rechargement forcé

Les pages sont servies en `Cache-Control: no-cache, must-revalidate` et les assets portent
l'empreinte des fichiers (`/static/js/workspace.js?v=…`). `GET /api/version` renvoie cette
empreinte en `no-store` ; `static/js/version-check.js` la compare toutes les 90 s (et au retour
de focus sur l'onglet) et affiche un bandeau « Une nouvelle version de Scholia est disponible »
avec un bouton *Recharger*. Un onglet resté ouvert après un déploiement ne peut donc plus
exécuter indéfiniment l'ancien JavaScript — c'est ce qui masquait l'onglet Poster.

### Contrôle en production (26/11/2026, https://scholia-2026.vercel.app)

| Parcours | Résultat |
|---|---|
| Landing → puce « Poster académique » → lancer | onglet actif **Poster**, PNG **2400 × 1697**, 30 sources |
| `/app?q=…&mode=poster` (lien direct) | onglet **Poster**, PNG 2400 × 1697 |
| Dock en mode Poster sur un run existant | nouveau run, titre **non dupliqué**, onglet Poster |
| Téléchargement du PNG | `scholia-poster.png`, 105 057 o, signature PNG valide |
| Mode texte (`lite`) | onglet **Revue** (pas de régression) |
| `/api/version` page ↔ serveur | `31e79a33bb` = `/api/version`, bandeau absent |
| Erreurs console | 0 |

## Rédaction de la revue (26/11/2026)

Constat utilisateur : « la revue de littérature ne génère que des extraits et n'écrit pas ».
Mesure avant correction, sur la requête de test : **113 mots rédigés pour 819 mots verbatim (12 %)**.

Correction : nouveau module `app/synth.py`, branché dans `build_review`. Chaque section reçoit
`paragraphs` (texte continu) ; les `evidence` deviennent un bloc « Preuves verbatim ». Contenu écrit :

| Élément | Source du contenu |
|---|---|
| Cadrage (2 §) | volumes récupérés/exploitables, fenêtre, citations cumulées, densité des axes |
| Axes (2 § chacun) | effectifs, période, citations moyennes, intégration de 2 à 4 énoncés rapportés, convergence lexicale, déplacement chronologique, protocoles recensés |
| Méthodes (2 §) | répartition calculée des protocoles (enquête, cas, expérimentation, modélisation, documentaire, statistique, apprentissage) |
| Résultats (2 §) | part de résumés avec résultat chiffré, énoncés chiffrés rapportés, réserve sur l'agrégation |
| Lacunes (2 §) | comptage des marqueurs de limite, énoncés rapportés |
| Synthèse (3 §) | ce qui est établi / discuté / laissé ouvert, question ouverte adossée aux lacunes déclarées |

Mesure après correction (même requête) : **1 613 mots rédigés pour 819 verbatim (66 %)**.
Le manuscrit reprend cette rédaction (67 %), les diapositives affichent le texte rédigé au lieu
d'une liste d'extraits, et les modes poster / lacune / design / données réutilisent les paragraphes.

Tests : `tests/test_synth.py` (5 tests) vérifie que chaque section est écrite, que la rédaction
domine les extraits, que **toutes** les citations `[n]` du texte existent dans le corpus, et que
les exports `.md`/`.docx`/`.pptx` transportent la rédaction. Total : **30 tests**.

### Audit des modes en production — 26/11/2026

Requête de test : « la data urbaine face à l'émergence de l'intelligence artificielle ».
`redigé` = mots de texte continu écrit par Scholia ; `verbatim` = mots d'extraits d'abstracts fournis en preuve.

| Mode | HTTP | Type | Rédigé | Verbatim | Part rédigée | Exports |
|---|---|---|---|---|---|---|
| lite | 200 | literature | 1281 | 794 | 62% | 3 |
| review | 200 | literature | 1613 | 819 | 66% | 7 |
| slides | 200 | literature | 1582 | 860 | 65% | 5 |
| figure | 200 | literature | 1520 | 843 | 64% | 5 |
| grant | 200 | literature | 1598 | 836 | 66% | 4 |
| poster | 200 | report | 289 | 1329 | 18% | 4 |
| manuscript | 200 | report | 3762 | 1887 | 67% | 3 |
| data | 200 | report | 305 | 829 | 27% | 3 |
| gap | 200 | report | 277 | 861 | 24% | 3 |
| design | 200 | report | 402 | 1199 | 25% | 3 |

Pairs et polissage : HTTP 200 sur un corpus de 20 244 caractères fourni en entrée.
Navigateur (production) : revue = 17 paragraphes rédigés + 27 preuves, 9 sections, 0 erreur console ;
export `.docx` 47 231 o (signature ZIP) ; manuscrit rendu en prose continue ; poster 2400 × 1697
non régressé ; empreinte page = `/api/version` (`117338e883`), aucun bandeau parasite.
