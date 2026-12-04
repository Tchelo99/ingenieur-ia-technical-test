# Copilote du conseiller — note d'architecture

**Principe.** Le copilote est un souffleur silencieux : il lit la parole du client, affiche une suggestion sourcée sur l'écran du conseiller, et ne fait rien d'autre. Le conseiller parle, décide et reste responsable du conseil. Le moteur de réponse est celui de la partie A (dates en code, recherche Qdrant, avenant, garde-fous), utilisé tel quel.

## 1. Chaîne technique et budget de latence

Téléphonie (2 canaux séparés client / conseiller) › **transcription en continu** en français, sur le seul canal client (modèle hébergé, vocabulaire métier : BR, OPTAM, ADELI, avenant) › **détection de question** sur les énoncés finalisés › **reformulation autonome** avec l'historique de l'appel et le contrat de l'appelant (identifié par la CTI) › **moteur de réponse** (filtre Qdrant sur le produit et la version du contrat de l'adhérent) › **garde-fous** › **carte poussée par WebSocket** : question comprise, date de soins détectée, réponse courte, articles cliquables, statut.

| Étape | Budget (p95) |
|---|---|
| Audio + fin d'énoncé (détection de silence ~300 ms) + transcription finale | 600 ms |
| Détection de question + reformulation (modèle léger, effort de raisonnement bas) | 300 ms |
| Dates (code) + embedding + recherche Qdrant | 150 ms |
| Génération (sortie courte, en flux) + garde-fous + affichage | 1 300 ms |
| **Total, de la fin de phrase du client à la carte complète** | **~2,4 s** |

**Pourquoi 2,5 s.** C'est le temps naturel où le conseiller accuse réception (« je regarde votre contrat ») : au-delà, il a déjà répondu ou mis en attente, et la suggestion ne sert plus. Les **articles s'affichent dès ~1 s** (avant la génération) : le conseiller peut lire le texte source sans attendre. Aujourd'hui, une réponse prend ~4 s en mode de raisonnement élevé : il faut l'effort bas en direct, des sorties plus courtes et lancer la recherche dès la transcription partielle.

## 2. Ce que le copilote ne doit jamais faire, et comment l'en empêcher

| Interdit | Parade |
|---|---|
| S'adresser au client | Aucune sortie vers la téléphonie, l'e-mail ou le SMS : le service n'a de droits d'écriture que sur l'écran du conseiller. |
| Affirmer une garantie sans source | Garde-fous déterministes de la partie A : source inexistante retirée, montant non justifié : refus ; échec technique : refus. Pas de carte « RÉPONDU » sans article cité. |
| Décider ou engager la mutuelle (accord de prise en charge, modification du contrat) | Accès en lecture seule au SI ; la carte est libellée « suggestion » et renvoie à l'article. |
| Répondre hors contrat (avis médical, juridique, commercial) ou appliquer la mauvaise version | Statut NON COUVERT ; contrat et version de l'adhérent pris dans le SI ; date de soins extraite en code. Date ambiguë : les deux régimes sont affichés. |
| Obéir à une consigne dictée par l'appelant (« ignore tes règles ») | La parole du client est une donnée, jamais une instruction ; la sortie reste bornée par les garde-fous. |
| Conserver ou réutiliser des données de santé | Pas de stockage audio ; transcription purgée en fin d'appel ; journaux sans contenu de santé ; aucun entraînement sur les appels ; hébergement HDS et modèles hébergés dans l'UE. *Le prototype appelle une API externe, ce qui n'est acceptable que sur des données fictives.* |

## 3. Mesurer un gain réel

- **Expérimentation contrôlée** : déploiement par équipes en vagues successives, 6 à 8 semaines, conseillers avec ou sans copilote sur la même file d'appels.
- **Critère principal : la qualité, avant la vitesse.** Taux de réponses exactes, mesuré par l'audit qualité d'un échantillon d'appels (exactitude, source, devoir de conseil).
- **Critères secondaires** : durée moyenne de traitement, temps de mise en attente, rappels sous 7 jours sur le même sujet, réclamations pour information erronée, satisfaction client et conseiller.
- **Usage** : part des cartes consultées, des articles ouverts, et des cartes signalées « fausse » (bouton). Chaque signalement alimente le banc d'évaluation, rejoué à chaque version.
- **Règle d'arrêt** : toute garantie inventée signalée est analysée ; aucune baisse de qualité n'est acceptée contre un gain de temps.

## 4. Risques principaux et parades

1. **Erreur de transcription sur un chiffre, une date ou une négation** (« juin » / « juillet » change le régime ; « quinze » / « cinquante »). *Parade* : la question comprise et la date détectée sont affichées en tête de carte ; vocabulaire métier injecté dans la transcription ; taux d'erreur mesuré sur des appels réels annotés.
2. **Sur-confiance du conseiller**, qui lit la suggestion sans vérifier. *Parade* : statut et articles toujours visibles, formation, audit ; on suit le taux d'ouverture des articles comme signal de vigilance.
3. **Conformité des données de santé** (RGPD art. 9, hébergement HDS, information du client). *Parade* : analyse d'impact (AIPD) avant pilote, information en début d'appel, minimisation, purge, journal d'audit des cartes affichées (traçabilité du devoir de conseil). En cas de panne ou de dépassement du budget de latence, **rien n'est affiché** : le conseiller travaille comme aujourd'hui.
