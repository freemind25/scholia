# Audit d'intégration — Scholia face au périmètre « recherche scientifique » de Yila

**Date** : 26 novembre 2026 · **Cible testée** : https://scholia-2026.vercel.app · **Méthode** : audit
automatisé (`verif_integration.py`, 100 % d'appels réels sur la production) + tests hors ligne
(`pytest`, **15/15**). Aucun mock, aucun résultat recopié à la main.

Le périmètre de référence est la taxonomie publiée sur `yila.ai/fr` : sept entrées principales
(Lite, Recherche bibliographique, Revue de littérature, Diapositives, Figure scientifique, Projet de
financement, Humanizer) réparties en trois familles — *Recherche & Lecture*, *Rédaction & Subventions*,
*Visuels & Analyse* — et trois promesses transverses (chaque affirmation sourcée, privé par défaut,
livrables éditables).

---

## 1. Matrice de couverture

Légende : ✅ couvert et vérifié en production · ⚠️ partiel · ❌ absent.

### Recherche & Lecture

| Fonctionnalité d'origine | Équivalent Scholia | Statut | Preuve mesurée en production |
| --- | --- | --- | --- |
| Recherche bibliographique | `GET /api/search` (OpenAlex + arXiv + PubMed) | ✅ | 37 notices en 0,6–1,2 s — OpenAlex 20, arXiv 10, PubMed 8, **0 erreur de source** |
| Revue de littérature | mode `review` (40 sources) | ✅ | 33 sources lues, 3 axes, 1 849 citations cumulées, 7 exports HTTP 200, **27 liens de citation, 0 orphelin** |
| Lecture d'articles (PDF) | mode `pdf` (texte intégral PyMuPDF) | ✅ | 15 pages, 6 537 mots, 3 images, 9 références en 1,6 s ; sections Résumé/Méthode/Résultats/Limites ; citations localisées p. 3, 4, 5 |
| Validation du sujet et de la lacune de recherche | section « Lacunes déclarées et perspectives » de chaque revue | ⚠️ | Présente dans les 5 modes testés, mais pas de mode dédié avec verdict explicite |
| Design de recherche et plan d'analyse | section « Méthodes et protocoles comparés » | ⚠️ | Présente dans les 5 modes ; aucun plan d'analyse généré |

### Rédaction & Subventions

| Fonctionnalité d'origine | Équivalent Scholia | Statut | Preuve mesurée en production |
| --- | --- | --- | --- |
| Projet de financement | mode `grant` + `proposal.docx` | ✅ | 36 sources, 6 125 citations, export `proposal` HTTP 200 (OOXML valide) |
| Humanizer | `POST /api/tools/humanize` | ⚠️ | 200, 5 substitutions détectées — **règles déterministes**, pas de reformulation générative (choix assumé : aucun LLM) |
| Polissage de manuscrit | `tools/humanize` + `tools/summarize` | ⚠️ | Opèrent phrase par phrase ; pas de passe globale sur un manuscrit entier |
| Rédaction de sections de manuscrit | sections de revue exportées en `.docx` / `.md` | ⚠️ | Export 200 ; c'est une restitution sourcée, pas une rédaction guidée par plan |
| Évaluation par les pairs simulée | — | ❌ | Aucun endpoint ; `tools/summarize` ne produit pas de grille d'évaluation |

### Visuels & Analyse

| Fonctionnalité d'origine | Équivalent Scholia | Statut | Preuve mesurée en production |
| --- | --- | --- | --- |
| Diapositives | mode `slides` | ✅ | 36 sources, `pptx` 200 (12 diapositives + notes d'orateur), `docx`/`bib`/`figure` 200 |
| Figure scientifique | mode `figure` | ✅ | Carte thématique + chronologie en SVG 200, `csv` 200, `bib` 200 |
| Analyse de données | export `csv` du corpus | ⚠️ | Données exportées (années, citations, base) mais aucune statistique ni test calculé |
| Composition de manuscrit | — | ❌ | Aucun assemblage IMRaD ; seules les sections de revue sont exportées |
| Poster académique | — | ❌ | Aucun gabarit de poster (Yila le produit en PNG 3 colonnes) |

### Promesses transverses

| Promesse d'origine | Scholia | Statut | Preuve |
| --- | --- | --- | --- |
| « Chaque affirmation est reliée à une source » | citations numérotées par extrait + page pour les PDF | ✅ | **131 liens de citation contrôlés sur 5 runs, 0 orphelin** ; chaque extrait porte `cites: [n]` ou `pages: [n]` |
| Livrables éditables | `.docx`, `.pptx`, `.bib`, `.ris`, `.md`, `.csv`, `.svg` | ✅ | Tous en HTTP 200, signature OOXML (`PK`) vérifiée, PPTX = 12 diapositives, DOCX = 63 paragraphes |
| « Privé par défaut » | stockage local sans compte | ⚠️ | Aucune donnée envoyée à un tiers, mais sur Vercel le stockage est **éphémère** et un run est lisible par son URL |
| Traçabilité du run | onglet « Journal du run » + `/api/runs/{id}` | ✅ | Étapes horodatées (durées en ms), requête d'origine, paramètres, base de chaque source |

**Bilan** : 7 fonctions pleinement couvertes, 7 partielles, 3 absentes (évaluation par les pairs,
composition de manuscrit, poster académique).

---

## 2. Défauts trouvés pendant l'audit, puis corrigés

| Défaut | Symptôme | Cause | Correctif | Verrou |
| --- | --- | --- | --- | --- |
| Export d'un run PDF cassé | `GET /api/runs/{id}/export/docx_doc` et `md_doc` → **400 « format non supporté »** | le garde-fou `fmt not in MEDIA` rejetait `docx_doc`/`md_doc` avant la branche document | formats ajoutés à la liste autorisée | `tests/test_api.py` (6 tests d'API, dont export document + format inconnu → 400) |
| Axes thématiques mal nommés | libellés « Accurate », « Experiments », « Contact », « Computational » | vocabulaire académique générique absent du filtre, unigrammes prioritaires | dictionnaire de termes génériques étendu, seuils de pureté durcis, locutions privilégiées, fragments de mots composés écartés | labels revérifiés sur 5 requêtes : *Sleep & Memory*, *Spindle Density*, *Density Separation*, *Macular Edema*, *Deep Learning*… |
| Mots-clés identiques d'un axe à l'autre | chaque axe affichait la même liste (« Slow, Motor, Memories ») | parcours dans l'ordre du corpus, sans score de spécificité | classement par pureté × exclusivité, avec bonus aux locutions | idem |

Après correctifs : **15/15 tests**, 5 modes × tous leurs artefacts en HTTP 200, exports PDF 39 357 o
(`.docx`) et 5 201 o (`.md`).

---

## 3. Reste à couvrir (chiffrage réaliste, sans LLM)

| Manque | Ce qu'il faudrait | Faisable sans LLM ? |
| --- | --- | --- |
| Poster académique | gabarit 3 colonnes (titre, auteurs, sections, figures SVG) → SVG puis PNG | Oui, génération vectorielle déterministe |
| Évaluation par les pairs simulée | grille de lecture sur un texte importé : structure, claims vs preuves, taille d'échantillon, limites, reproductibilité | Oui, règles + comptage de marqueurs |
| Composition de manuscrit | assemblage IMRaD à partir des sections de revue + bibliographie | Oui, mise en page `.docx` |
| Analyse de données | statistiques descriptives du corpus (années, citations, bases) + graphiques | Oui, calculs purs |
| Validation du sujet / design de recherche | modes dédiés produisant un verdict et un plan | Oui, mais sortie plus schématique qu'un LLM |

---

## 4. Reproductibilité

```bash
# audit production (écrit verif_integration.json)
python verif_integration.py

# tests hors ligne
cd scholia && python -m pytest tests -q     # 15 passed
```

Routes exposées : **21** (`/openapi.json`), dont les 6 modes, 5 outils, 8 endpoints documents,
3 endpoints d'export par run.
