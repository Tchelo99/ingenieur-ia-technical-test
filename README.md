# Assistant contractuel sourcé — Atlas Santé Essentielle

Épreuve pratique Ingénieur(e) IA — Centre de recherche appliquée en IA, Groupe ECG Pereire.
Documents et données entièrement fictifs.

Un assistant qui répond aux questions des clients sur leurs garanties santé **uniquement** à partir
des conditions générales et de l'avenant, **cite l'article** utilisé, applique le **texte en vigueur
à la date des soins** et sait répondre **« NON COUVERT PAR LES DOCUMENTS »**.

> 🚧 Projet en cours de construction : les sections marquées *à compléter* seront remplies au fil du développement.

## Prérequis

- Docker Desktop (avec Docker Compose v2)
- GNU Make
- [uv](https://docs.astral.sh/uv/) (uniquement pour le développement local, les tests et le PDF)
- Une clé API DeepSeek et une clé API OpenRouter

## Installation et lancement

```bash
make setup      # crée .env à partir de .env.example, puis remplir DEEPSEEK_API_KEY et OPENROUTER_API_KEY
make up         # construit et démarre Qdrant + API + interface, indexe le corpus
```

| Service | URL |
|---|---|
| Interface Chainlit | http://localhost:8001 |
| API (OpenAPI) | http://localhost:8000/docs |
| Qdrant | http://localhost:6333/dashboard |

### Aperçu de l'interface

Chaque réponse affiche le statut, les sources citées et le texte appliqué selon la date des soins.
Une question de suivi (« Et en octobre 2026 ? ») est reformulée en question autonome avant la recherche.

![Interface Chainlit : réponse datée avant l'avenant, question de suivi après l'avenant, refus hors contrat](docs/img/ui_chainlit.jpg)

## Commandes

| Commande | Effet |
|---|---|
| `make ask Q="..."` | pose une question à l'assistant |
| `make batch` | répond aux 20 questions → `results/resultats.csv` |
| `make eval` | banc d'évaluation → `results/eval_details.csv`, `results/eval_summary.csv` (`make eval IDS=16` : re-note seulement ces questions) |
| `make bench` | `batch` puis `eval` |
| `make report` | vue HTML lisible des CSV du banc → `results/rapport_evaluation.html` |
| `make test` | tests unitaires hors ligne |
| `make pdf` | note d'architecture → `docs/note_architecture_copilote.pdf` |
| `make logs` / `make down` / `make clean` | logs, arrêt, suppression des volumes |

La collection Bruno (`bruno/`) documente l'API : ouvrir le dossier dans Bruno, choisir l'environnement `local`.

## Architecture

```
question ─► reformulation (si question de suivi, ex. « Et pour… ») ─► extraction des dates de soins (code)
        ─► recherche vectorielle Qdrant (top 8)
        ─► + articles liés par l'avenant (CG 4.4 ⇄ Avenant 1, CG 5.2 ⇄ Avenant 2)
        ─► + règles transversales toujours ajoutées (CG art. 3 carences, CG art. 9 exclusions)
        ─► choix du texte en vigueur à la date des soins (code déterministe)
        ─► génération JSON DeepSeek (deepseek-flash)
        ─► garde-fous déterministes ─► réponse + sources + statut
```

| Choix | Pourquoi |
|---|---|
| Base vectorielle même pour 13 articles | Le dispositif doit tenir sur une vraie base contractuelle (centaines de produits, versions, avenants). La recherche est la brique qui casse à l'échelle : elle est construite et mesurée dès maintenant. |
| Découpage par sous-article (4.4, 5.2…) | Une citation = une unité de recherche : la source citée est exactement le texte lu. |
| Dates gérées en code, pas par le LLM | Sélectionner la bonne version est une règle, pas une interprétation : elle doit être testable et ne jamais varier. Sans date, les deux régimes sont donnés. Soins antérieurs au 01/01/2026 : refus (version non fournie). |
| Garde-fous après génération | Sources inexistantes retirées ; tout montant en € ou % doit venir d'un article cité ou d'un calcul écrit et revérifié ; sinon la réponse est rétrogradée en « NON COUVERT ». Si un montant vient d'un seul article fourni mais non cité, la citation est ajoutée au lieu de refuser (ambiguïté = refus). Une garantie inventée coûte plus cher qu'un refus. |
| Carence citée seulement si utile | Les délais de carence ne sont évoqués que si la question donne l'ancienneté du contrat (détection déterministe) : évite les sources en trop. |
| Échec = refus | Erreur réseau, JSON invalide, statut inconnu : la réponse devient « NON COUVERT PAR LES DOCUMENTS ». |

Le lot des 20 questions (`make batch`) passe la question précédente comme historique pour les seules
questions qui commencent par « Et … » (Q2), comme le ferait la conversation dans l'interface.

## Structure du dépôt

```
data/        corpus (CG, avenant), questions et réponses attendues
src/         package atlas_assistant (ingestion, retrieval, temporal, generation, guardrails, api, cli)
ui/          interface Chainlit
eval/        banc d'évaluation (DeepEval + métriques déterministes)
results/     resultats.csv, résultats du banc, analyse des erreurs
bruno/       documentation de l'API
docs/        note d'architecture du copilote (Markdown + PDF)
tests/       tests unitaires
```

## Résultats

| Indicateur | Valeur |
|---|---|
| Réponses exactes (juge GEval + statut + faits clés) | 19 / 20 |
| Garanties inventées | 0 |
| Refus justes / faux refus | 2 / 2 · 0 / 18 |
| Sources exactes · rappel · précision | 94 % · 97 % · 100 % |
| Rappel de la recherche | 100 % |

Exécution complète du 04/12/2026 (`make bench` sur la VM), puis Q16 seule rejouée et re-notée après l'ajout de la règle « calcul et total toujours écrits » (`make eval IDS=16` : seule cette ligne est re-notée, les autres sont conservées). Écarts restants : Q7 n'évoque pas le transport (exclu avec l'hébergement), Q4 juste mais sans citer CG art. 9. Avant la correction des sources, une exécution donnait 20 / 20 réponses exactes mais 78 % de sources exactes (articles de carence cités en trop).

Fichiers : `results/resultats.csv` (livrable), `results/eval_details.csv`, `results/eval_summary.csv`,
et leur vue lisible [`results/rapport_evaluation.html`](results/rapport_evaluation.html) (`make report` : taux en cartes, une ligne par question avec réponse obtenue / attendue et pastilles vert / rouge).
Analyse des erreurs et des corrections successives : [`results/analyse_erreurs.md`](results/analyse_erreurs.md).

Itérations suivantes, pour corriger les sources en trop (VM, 04/12/2026) :

| Exécution | Réponses exactes | Sources exactes | Garanties inventées | Constat |
|---|---|---|---|---|
| Carence conditionnée à l'ancienneté + citation stricte | 16 / 20 | 100 % | 0 | Q12 refusée : montants de CG 7.2 utilisés sans la citer (le garde-fou refuse, comme prévu) ; Q2 sans mention du texte applicable ; Q20 « peut être révisée » devenu certain ; Q19 juste mais rejetée par le juge |
| + réparation de citation, texte applicable, modalité | 17 / 20 | 100 % | 0 | Q1 et Q7 trop courtes (limites omises) ; Q12 refusée sur « 100 % santé » lu comme un taux |
| + « 100 % santé » traité comme un nom, limites toujours données | Q1, Q7, Q12 rejouées : justes | Q12 cite CG 7.4, 9 et 7.2 | 0 | Réponse attendue de Q12 complétée par CG art. 7.2 (elle en utilise le contenu) |
| Banc complet | 18 / 20 | 94 % | 0 | Q16 sans le total de 825 € |
| + règle « total toujours écrit », Q16 rejouée et re-notée | 19 / 20 | 94 % | 0 | Tableau ci-dessus |

Sortie de `make eval` (DeepEval, juge `deepseek-v4-pro`) : une ligne par question, puis les taux.
Capture d'une exécution intermédiaire (04/12/2026, 11:57 UTC, 17 / 20 réponses exactes), faite
pendant les itérations sur le prompt et les contrôles ; elle ne correspond pas au tableau ci-dessus.

![Sortie de make eval : résultat par question puis taux agrégés](docs/img/eval_run.jpg)

## Limites connues

- 20 questions rédigées en même temps que l'assistant : 20 / 20 ne prouve pas la généralisation.
- Le juge (`deepseek-v4-pro`) et le générateur (`deepseek-flash`) sont de la même famille : biais d'auto-préférence possible, compensé par les métriques déterministes et la relecture des verdicts.
- Variance d'une exécution à l'autre (modèle à raisonnement, même à température 0) : une question juste peut échouer au passage suivant. Il faudrait plusieurs exécutions et une moyenne.
- Les CSV de `results/` utilisent `; ` (espace après le séparateur) et un BOM UTF-8 pour être lisibles et s'ouvrir correctement dans Excel ; un lecteur CSV standard doit ignorer l'espace initial (`skipinitialspace`).
- Un mois sans année (« en septembre ») n'est pas interprété : les deux régimes sont donnés.
- ~4 s par réponse en raisonnement élevé : trop lent pour le copilote temps réel (voir la note d'architecture).
- Prototype sur données fictives : appeler une API externe (DeepSeek, OpenRouter) ne serait pas acceptable avec de vraies données de santé.
- Sur Linux, le dossier `results/` doit appartenir à l'uid 1000 (utilisateur des conteneurs) : `sudo chown -R 1000:1000 results`.

## Outils d'IA utilisés

| Outil | Usage | Vérification humaine |
|---|---|---|
| Claude Code (Anthropic) | Lecture du sujet et des documents, rédaction de `CLAUDE.md`, échafaudage du dépôt (structure, Docker, Makefile, squelettes de modules) | Choix de la stack et de l'architecture faits par le candidat ; relecture de chaque fichier |
| Claude Code (Anthropic) | Implémentation du parseur, de l'indexation, de la recherche, de la gestion des dates, des prompts, du client LLM et des garde-fous ; 43 tests unitaires ; vérification des identifiants de modèles via l'API DeepSeek | Lecture des 20 réponses produites ; deux défauts trouvés et corrigés (calculs écrits dans le raisonnement, citations d'avenant hors sujet) |
| Claude Code (Anthropic) | Banc d'évaluation (juge GEval `deepseek-v4-pro`, faits clés, sources, refus, garanties inventées) ; rédaction du brouillon des réponses attendues ; première version de la note d'architecture | Réponses attendues relues et validées ligne à ligne par le candidat ; défaut d'échelle du juge « garantie inventée » détecté à la lecture des motifs et corrigé ; note relue |
| Claude Code (Anthropic) | Recherche des options de transcription (API / GPU auto-hébergé) pour la note ; correction des sources en trop (détection de l'ancienneté, réparation de citation, termes « 100 % santé ») ; 59 tests ; rapport HTML du banc | Choix des corrections validé par le candidat ; ajout de CG art. 7.2 aux sources attendues de Q12 décidé par le candidat ; échecs relus un par un (dont un verdict du juge erroné sur Q19) |
