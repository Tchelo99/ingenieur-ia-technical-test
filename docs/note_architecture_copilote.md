# Copilote du conseiller — note d'architecture

**Principe.** Le copilote est un souffleur silencieux : il lit la parole du client, affiche une suggestion sourcée sur l'écran du conseiller, et ne fait rien d'autre. Le conseiller parle, décide et reste responsable du conseil. Le moteur de réponse est celui de la partie A (dates en code, recherche Qdrant, avenant, garde-fous), utilisé tel quel.

## 1. Chaîne technique et budget de latence

Téléphonie (canaux client et conseiller séparés) › **transcription en continu** du seul canal client › **détection de question** › **reformulation autonome** (historique de l'appel, contrat de l'appelant identifié par la CTI) › **moteur de réponse** (Qdrant filtré sur le produit et la version du contrat) › **garde-fous** › **carte WebSocket** : question comprise, date détectée, réponse courte, articles cliquables, statut.

| Étape | Budget (p95) |
|---|---|
| Audio + fin d'énoncé (détection de silence ~300 ms) + transcription finale | 600 ms |
| Détection de question + reformulation (modèle léger, effort de raisonnement bas) | 300 ms |
| Dates (code) + embedding + recherche Qdrant | 150 ms |
| Génération (sortie courte, en flux) + garde-fous + affichage | 1 300 ms |
| **Total, de la fin de phrase du client à la carte complète** | **~2,4 s** |

**Pourquoi 2,5 s.** C'est le temps naturel où le conseiller accuse réception (« je regarde votre contrat ») : au-delà, la suggestion ne sert plus. Les **articles s'affichent dès ~1 s**, avant la génération. Aujourd'hui ~4 s par réponse (raisonnement élevé) : effort bas en direct, sorties courtes, recherche lancée sur la transcription partielle.

**Transcription : critères** = français conversationnel sur audio téléphonique 8 kHz, flux continu avec résultat final < 500 ms, vocabulaire métier, chiffres et dates fiables, données de santé (UE, hébergement HDS, aucun entraînement sur nos appels). DeepSeek n'offre pas de transcription.

| | Option A : API (clé) | Option B : auto-hébergée (GPU) |
|---|---|---|
| Modèle | **Gladia Solaria** (Paris, groupe OVH depuis 07/2026) | **Voxtral Mini 4B Realtime** (Mistral, poids ouverts Apache 2.0) |
| Atouts | Résidence UE par défaut, modèle annoncé pour l'audio téléphonique, ~300 ms, vocabulaire personnalisé, rien à opérer | Délai réglable 80 ms–2,4 s (à 480 ms, 1 à 2 points de WER de l'hors-ligne), servi par vLLM sur 1 GPU de 16 Go minimum, l'audio ne sort pas de notre périmètre |
| Réserve | Certification HDS du service temps réel à obtenir par contrat ; sinon Azure Speech France Central (hébergement HDS) | GPU chez un hébergeur HDS, capacité à mesurer ; biais de vocabulaire expérimental hors anglais. Variante : Kyutai STT 1B fr-en (détection de fin d'énoncé intégrée) |

**Recommandation** : B en cible (données de santé, coût prévisible à volume), A pour un pilote rapide si le contrat HDS est obtenu. Choix final sur 100 appels réels annotés : erreurs sur montants, dates et négations, latence p95.

## 2. Ce que le copilote ne doit jamais faire, et comment l'en empêcher

| Interdit | Parade |
|---|---|
| S'adresser au client | Aucune sortie vers téléphonie, e-mail ou SMS : seul l'écran du conseiller est accessible en écriture. |
| Affirmer une garantie sans source | Garde-fous déterministes de la partie A : source inexistante retirée, montant non justifié : refus ; échec technique : refus. Pas de carte « RÉPONDU » sans article cité. |
| Engager la mutuelle, répondre hors contrat (avis médical, juridique) ou sur la mauvaise version | Lecture seule sur le SI, carte libellée « suggestion » ; statut NON COUVERT ; version du contrat prise dans le SI, date de soins extraite en code (ambiguë : deux régimes affichés). |
| Obéir à une consigne dictée par l'appelant (« ignore tes règles ») | La parole du client est une donnée, jamais une instruction ; la sortie reste bornée par les garde-fous. |
| Conserver ou réutiliser des données de santé | Pas de stockage audio ; transcription purgée en fin d'appel ; journaux sans contenu de santé ; aucun entraînement sur les appels ; hébergement HDS et modèles hébergés dans l'UE. *Le prototype appelle une API externe, ce qui n'est acceptable que sur des données fictives.* |

## 3. Mesurer un gain réel

- **Expérimentation contrôlée** : déploiement par équipes en vagues, 6 à 8 semaines, avec et sans copilote sur la même file d'appels.
- **Critère principal, la qualité avant la vitesse** : taux de réponses exactes mesuré par l'audit qualité d'un échantillon d'appels (exactitude, source, devoir de conseil). **Secondaires** : durée de traitement, mises en attente, rappels sous 7 jours, réclamations pour information erronée, satisfaction client et conseiller.
- **Usage** : cartes consultées, articles ouverts, cartes signalées « fausse » ; chaque signalement entre dans le banc d'évaluation, rejoué à chaque version. Aucune baisse de qualité n'est acceptée contre un gain de temps.

## 4. Risques principaux et parades

1. **Erreur de transcription sur un chiffre, une date ou une négation** (« juin » / « juillet » change le régime ; « quinze » / « cinquante »). *Parade* : la question comprise et la date détectée sont affichées en tête de carte ; vocabulaire métier injecté dans la transcription ; taux d'erreur mesuré sur des appels réels annotés.
2. **Sur-confiance du conseiller**, qui lit la suggestion sans vérifier. *Parade* : statut et articles toujours visibles, formation, audit ; on suit le taux d'ouverture des articles comme signal de vigilance.
3. **Conformité des données de santé** (RGPD art. 9, hébergement HDS, information du client). *Parade* : analyse d'impact (AIPD) avant pilote, information en début d'appel, minimisation, purge, journal d'audit des cartes affichées (traçabilité du devoir de conseil). En cas de panne ou de dépassement du budget de latence, **rien n'est affiché** : le conseiller travaille comme aujourd'hui.
