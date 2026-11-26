# Scholia — espace de travail de recherche académique

Reconstruction fonctionnelle et originale d'une application du type **Yila AI** (assistant de
recherche académique) : recherche bibliographique fédérée, revue de littérature **sourcée**,
figures SVG, diapositives PowerPoint et trames de financement — le tout exportable.

> **Note de méthode** : ce projet est une *réingénierie propre* (« clean room »). Aucun code,
> asset, logo ou texte propriétaire de Yila AI n'a été copié. Seules les fonctions visibles
> publiquement ont servi de cahier des charges. Nom, identité visuelle et implémentation sont
> originaux. Ce prototype n'est pas affilié à Yila AI.

---

## 1. Ce que fait l'application

| Module | Ce que ça produit | Techno |
|---|---|---|
| Lecture de PDF | Texte intégral d'un article : structure détectée, extraits verbatim cités **par page**, questions/réponses sur le document, export .docx/.md | PyMuPDF + TF-IDF |
| Recherche fédérée | Corpus normalisé, déduplicaté et classé (OpenAlex + arXiv + PubMed) | API publiques, httpx |
| Revue de littérature | **Texte rédigé** (cadrage chiffré, axes argumentés, protocoles comparés, résultats, lacunes, clôture analytique) : chaque énoncé propositionnel porte `[n]`, les extraits verbatim restent fournis en preuve sous chaque section | k-means TF-IDF + rédaction par gabarits calculés (`app/synth.py`) |
| Axes thématiques | 2 à 4 axes nommés automatiquement, renommables par le chercheur | TF-IDF, cosinus |
| Figure scientifique | Carte thématique (un point = un article, taille = citations) + chronologie, en SVG | génération SVG maison |
| Diapositives | `.pptx` 16:9 éditable, notes d'orateur, graphique natif, tableau des axes | python-pptx |
| Manuscrit | `.docx` avec page de titre, sections, tableau, bibliographie, annexe de traçabilité | python-docx |
| Projet de financement | Trame ancrée sur les lacunes déclarées (objectifs, méthode, risques) | même moteur + gabarit |
| Bibliographie | `.bib`, `.ris`, `.csv`, Markdown | export direct |
| Outils libres | Résumé extractif, humaniseur à règles, détecteur heuristique, plan automatique, générateur de citation | règles + statistiques, sans LLM |

**Aucun LLM externe n'est appelé.** C'est un choix assumé : tout ce qui est affirmé est soit
calculé sur le corpus, soit rapporté d'un abstract et numéroté. La revue est *rédigée*
(`app/synth.py`) : phrases de cadrage calculées, énoncés intégrés sous forme rapportée
(« Hoummady (2015) montre que… [1] »), comparaisons lexicales entre travaux, clôture
analytique. Le contenu propositionnel reste celui des sources — aucune paraphrase libre.
On peut brancher un LLM plus tard (voir §7) sans changer l'architecture.

---

## 2. Démarrage

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Site public : <http://localhost:8000/>
- Espace de travail : <http://localhost:8000/app>
- Documentation OpenAPI : <http://localhost:8000/api/docs>

Aucune clé d'API n'est nécessaire : OpenAlex, arXiv et PubMed (E-utilities) sont ouverts.
OpenAlex limite le débit par IP ; en production, ajoutez `api_key=` dans `app/search.py`
(une clé gratuite suffit) et un cache disque.

---

## 3. Architecture

```
scholia/
├── app/
│   ├── main.py        FastAPI : routes, orchestration des « runs », exports
│   ├── pdf.py         extraction page par page, structure, chunking, récupération
│   ├── store.py       résolution des répertoires (local / Docker / serverless)
│   ├── search.py      fédération OpenAlex / arXiv / PubMed, fusion, dédup, scoring
│   ├── review.py      keyphrases, k-means TF-IDF, sélection des preuves, sections
│   ├── proposal.py    trame de financement + export .docx
│   ├── figure.py      carte thématique et chronologie en SVG
│   ├── exports.py     .docx / .pptx / .bib / .ris / .csv / .md
│   └── tools.py       résumé, humaniseur, détecteur, plan
├── api/index.py       point d'entrée serverless Vercel (ASGI + restauration du chemin)
├── vercel.json        configuration Vercel (includeFiles static/, maxDuration 60)
├── static/
│   ├── index.html     landing (hero + composer + démos + tarifs)
│   ├── workspace.html espace de travail (sidebar, onglets, dock d'affinage)
│   ├── css/style.css  design system (papier / encre / vert profond)
│   └── js/            common.js (outils), landing.js, workspace.js
└── data/runs/         persistance JSON des runs
```

### Le déroulé d'un run

1. **Recherche fédérée** — 3 requêtes parallèles, 20 s de timeout chacune, erreurs non bloquantes.
2. **Normalisation** — schéma commun (titre, auteurs, année, revue, DOI, abstract, citations, score).
   Reconstruction des abstracts OpenAlex depuis l'index inversé.
3. **Déduplication** — par DOI puis titre normalisé ; fusion des métadonnées (`OpenAlex + arXiv`).
4. **Classement** — score composite : 45 % pertinence, 28 % log(citations), 17 % récence, 10 % présence d'abstract.
5. **Clustering** — TF-IDF (titre ×3 + abstract), k-means déterministe (k = 2…4, initialisation
   par point le plus éloigné), étiquetage par expressions discriminantes.
6. **Sélection des preuves** — phrases classées par amorces (« we propose », « results show »,
   « however/limitation/future work »), présence de chiffres, longueur ; une phrase par article
   au premier passage, anti-doublon par Jaccard lexical.
7. **Rendu** — revue, figures, exports ; journal d'exécution conservé dans le run.

---

## 4. API

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/api/health` | état + modes |
| `GET` | `/api/search?q=&limit=&sources=` | recherche seule |
| `POST` | `/api/runs` | exécute un run complet (`{query, mode, sources}`) |
| `GET` | `/api/runs` | liste des runs |
| `GET` | `/api/runs/{id}` | détail d'un run |
| `POST` | `/api/runs/{id}/refine` | relance dérivée (`{instruction, mode}`) |
| `PATCH` | `/api/runs/{id}/themes/{i}` | renomme un axe |
| `DELETE` | `/api/runs/{id}` | supprime un run |
| `GET` | `/api/runs/{id}/export/{docx\|pptx\|bib\|ris\|md\|csv\|proposal}` | téléchargement |
| `GET` | `/api/runs/{id}/artifacts/figure.svg?kind=map\|timeline` | figure |
| `POST` | `/api/tools/{summarize\|humanize\|detect\|outline}` | outils texte |
| `GET` | `/api/tools/citation?q=` | citation depuis OpenAlex |

Modes : `lite` (12 sources), `review` (40), `slides` (28), `figure` (30), `grant` (32),
`pdf` (lecture d'un document importé, avec `document_id`).

```bash
curl -X POST localhost:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"query":"microplastics in freshwater ecosystems","mode":"review"}'
```

---

## 4 bis. Lecture PDF complète

Pipeline (`app/pdf.py`) :

1. **Extraction** — PyMuPDF, page par page, en conservant la taille de police et la position
   verticale de chaque bloc (indispensable pour deviner titre, auteurs et sections).
2. **Métadonnées** — titre = plus gros texte de la moitié haute de la page 1, hors mentions
   éditoriales (`arXiv:`, DOI, copyright) ; auteurs = premier bloc sous le titre.
3. **Structure** — sections déduites de la taille de police (> 1,12 × corps) et d'un lexique
   d'intitulés (Abstract, Introduction, Methods, Results, Discussion, Limitations, References…).
4. **Index** — découpage en passages d'environ 900 caractères (chevauchement 160) ; la
   bibliographie est **exclue** de l'index pour éviter des citations parasites.
5. **Extraits cités** — sélection par amorces (méthode / résultats / limites), filtrage des
   lignes de tableaux, une phrase par paragraphe, déduplication par Jaccard lexical.
6. **Questions** — récupération TF-IDF sur les passages, réponse = passage verbatim + page.
7. **Exports** — `.docx` (extraits + tableau de structure) et `.md`.

Limites : pas d'OCR (un PDF scanné est refusé), pas d'analyse des figures/tableaux au-delà de
leur comptage, et la structure reste heuristique — les intitulés sont vérifiables dans l'onglet
*Structure*.

---

## 4 ter. Sept modes supplémentaires

| Mode | Ce qu'il produit | Sorties |
| --- | --- | --- |
| `poster` | poster trois colonnes (problème / méthode / résultats) depuis le corpus | SVG vectoriel, PNG 2400 × 1697, `.docx` |
| `peer` | grille d'évaluation en neuf points sur un manuscrit (`text` ou `document_id`) | `.docx`, `.md` |
| `manuscript` | assemblage IMRaD sourcé, bibliographie cohérente | `.docx`, `.md`, `.bib` |
| `data` | statistiques descriptives (années, bases, citations, revues) + trois graphiques | `.csv`, `.docx`, SVG |
| `gap` | verdict explicite sur la lacune (lacunes déclarées, saturation, fraîcheur) | `.docx`, `.md` |
| `design` | design recommandé, échantillon, plan d'analyse, calendrier, risques | `.docx`, `.md` |
| `polish` | passe de lisibilité déterministe avec journal des modifications | `.docx`, `.md` |

Les modes sans corpus (`peer`, `polish`) acceptent `text` ou `document_id` dans `POST /api/runs`.
Aucun appel à un modèle de langage : tout est calculé par règles et statistiques.

## 5. Interface

- **Landing** : hero « La recherche commence ici », composer avec sélection du mode et des bases,
  démos animées, familles d'outils, traçabilité, tarifs, footer.
- **Espace de travail** : barre latérale (modes, documents PDF, runs récents), journal
  d'exécution, onglets *Revue · Sources · Axes · Diapositives · Projet · Journal* — ou
  *Lecture · Structure · Pages · Questions · Journal* pour un PDF.
- **Import PDF** : dépôt par glisser-déposer ou sélection de fichier, analyse immédiate, puis
  questions libres dans la barre du bas (les réponses renvoient à la page).
- **Traçabilité** : chaque `[n]` de la revue est un bouton qui ouvre et surligne la notice
  correspondante (DOI, revue, année, citations, abstract).
- **Responsive**, sans dépendance externe (aucun CDN, aucune police distante) : la page se
  charge même en environnement sans réseau sortant.

---

## 6. Limites connues (à lire avant de s'en servir)

1. **La revue est rédigée mais pas générative.** Le texte est écrit par règles (cadrage,
   intégration, comparaison), jamais inventé : les propositions rapportées restent celles des
   abstracts et les extraits verbatim sont fournis. La prose est donc régulière, parfois répétitive
   à la troisième section d'un même axe — c'est le prix de la vérifiabilité sans LLM.
2. **Les libellés d'axes sont lexicaux** (« Slow Wave », « Freshwater Systems ») : ils sont
   renommables dans l'onglet *Axes* (persisté côté serveur).
3. **Pas de lecture du PDF intégral** : seuls les abstracts indexés sont analysés. Un PDF
   téléversé n'est pas encore traité (voir §7).
4. **Pas d'authentification** : monter un vrai déploiement derrière une couche d'auth.
5. **PDF scannés non gérés** (aucun OCR) ; les tableaux ne sont pas structurés.
6. **Sur Vercel, le stockage est éphémère** (`/tmp`) : runs et documents peuvent disparaître
   au redéploiement ou changer d'instance. Pour un usage réel, brancher un blob store.
7. **Détecteur de signaux IA** = heuristiques de surface ; scientifiquement non probant.
8. Les sorties doivent être **relues** : citations clés, méthodes et chiffres contestés.

---

## 7. Pistes d'extension

- Lecture PDF complète (PyMuPDF) + chunking, pour les revues « full-text grounded ».
- Brancher un LLM pour la rédaction (Anthropic/OpenAI) en gardant la couche de citations
  imposée : le prompt ne reçoit que les extraits `[n]` déjà sélectionnés.
- Cache SQLite + clé OpenAlex ; file d'attente pour les runs longs.
- Authentification (OIDC), espaces d'équipe, historique partagé.
- Export LaTeX / Word avec styles de revue, `CSL` pour 2 800 styles de citation.
- Mode « chat avec le corpus » (RAG sur les abstracts du run).

---

## 7 bis. Audit de couverture

`VERIFICATION.md` confronte chaque fonctionnalité de l'application d'origine à son équivalent
Scholia, avec les mesures relevées en production (13 modes, artefacts, liens de citation) et la liste
des limites assumées. Audit reproductible : `python verif_integration.py`, puis
`python -m pytest tests -q` (30 tests).

## 8. Déploiement

### Docker

```bash
docker build -t scholia .
docker run -p 8000:8000 scholia
```

### Vercel (serverless)

Le dépôt est déjà configuré : `api/index.py` (entrée ASGI + restauration du chemin réécrit) et
`vercel.json` (`includeFiles: static/**`, `maxDuration: 60`, `memory: 1024`).

```bash
npm i -g vercel
vercel login
vercel link            # ou : vercel --yes
vercel deploy --prod
# variante non interactive :
vercel deploy --prod --token=$VERCEL_TOKEN
```

**Point critique (vérifié en production)** : laisser Vercel détecter le preset *FastAPI* casse le
routage (toutes les URLs renvoient `{"detail":"Not Found"}`). Le projet doit être en framework
**« Other »** — sinon les réécritures sont consommées par le preset avant d'atteindre la fonction :

```bash
curl -X PATCH "https://api.vercel.com/v9/projects/$PROJECT_ID?teamId=$TEAM_ID" \
  -H "Authorization: Bearer $VERCEL_TOKEN" -H "Content-Type: application/json" \
  -d '{"framework":null}'
```

**Stockage éphémère** : sur Vercel, `app/store.py` bascule sur `/tmp` (`storage.ephemeral: true`
dans `/api/health`) : runs et PDF disparaissent au redéploiement ou si la requête suivante touche une
autre instance. L'interface gère ce cas — l'import renvoie aussi le document extrait, et deux
endpoints sans état prennent le relais :

| Endpoint | Corps | Usage |
| --- | --- | --- |
| `POST /api/documents/analyse` | `{document, question?}` | analyse complète d'un document transmis |
| `POST /api/documents/ask` | `{document, question, k}` | passages cités par page, sans stockage |

Déploiement réel de ce dépôt : **https://scholia-cyan.vercel.app** (projet `scholia`,
région `iad1`). Vérifié en production : pages `/` et `/app`, `/api/health`,
run fédéré (OpenAlex + PubMed + arXiv en ~0,9 s), import d'un PDF de 2,7 Mo en 1,6 s,
export `.docx`, recherche dans le PDF et endpoints d'outils — y compris en mode sans état
(`/api/documents/analyse`, `/api/documents/ask`).

Contraintes à connaître :

| Contrainte | Conséquence | Contournement |
|---|---|---|
| Système de fichiers en lecture seule | `data/` non inscriptible | `app/store.py` bascule sur `/tmp` automatiquement |
| `/tmp` éphémère par instance | runs/documents non partagés entre instances | brancher Vercel Blob / S3 / Postgres |
| 60 s max par requête | un run de 40 sources prend 2–5 s : OK | file d'attente + polling pour de gros corpus |
| 1 Go de mémoire | PDF jusqu'à ~30 Mo : OK | streaming / OCR externalisé |

Vérification locale de la variante serverless :

```bash
VERCEL=1 python -m uvicorn api.index:app --port 8011
```

`GET /api/health` indique `storage.ephemeral: true` lorsque le mode temporaire est actif.

---

## 9. Exemples de sorties

Le dossier `examples/` contient des artefacts réellement générés par le moteur
(run « effects of sleep deprivation on memory consolidation ») :

- `revue-exemple.docx` — revue sourcée complète, tableau des axes, bibliographie, annexe de traçabilité
- `diapositives-exemple.pptx` — 13 diapositives avec notes d'orateur et graphique natif
- `projet-exemple.docx` — trame de financement (mode `grant`)
- `bibliographie-exemple.bib` — export BibTeX des notices
- `lecture-pdf-exemple.docx` — lecture d'un PDF (Grounding DINO) : structure + extraits cités par page

---

## 10. Crédits

Données bibliographiques : [OpenAlex](https://openalex.org), [arXiv](https://arxiv.org),
[PubMed](https://pubmed.ncbi.nlm.nih.gov). Merci de respecter leurs conditions d'utilisation
(limites de débit, attribution).
