# Analyse des erreurs du banc d'évaluation

Exécution complète du 04/12/2026 (`make bench` sur la VM), puis Q16 rejouée et re-notée seule (`make eval IDS=16`) après correction : génération `deepseek-flash`, juge `deepseek-v4-pro`, embeddings `openai/text-embedding-3-small`, top-k 8. Détail : `eval_details.csv` ; synthèse : `eval_summary.csv` ; vue lisible : `rapport_evaluation.html`.

## Résultats

| Indicateur | Valeur | n |
|---|---|---|
| Réponses exactes (juge + statut + faits clés) | **19 / 20** | 20 |
| Garanties inventées | **0** | 20 |
| Refus justes (Q10, Q11) | 2 / 2 | 2 |
| Faux refus | 0 / 18 | 18 |
| Sources exactes (ensemble identique) | 17 / 18 (94 %) | 18 |
| Rappel des sources / précision moyenne | 97 % / 100 % | 18 |
| Rappel de la recherche (articles attendus parmi les articles récupérés) | 100 % | 18 |

## Erreurs restantes

1. **Q16, total non écrit (génération) — corrigé** : « 15 jours à 55 € par jour » est juste, mais le total de 825 € attendu n'est pas écrit. Le juge note 0,8 ; le contrôle des faits clés échoue. Une réponse incomplète, pas fausse : le conseiller a les deux opérandes. **Corrigé après l'exécution** : règle ajoutée au prompt (quantité dans la question + montant par unité dans le contrat ⇒ calcul et total toujours écrits) ; Q16 rejouée : « 15 × 55 € = 825 € », re-notée exacte (juge 1,00), Q5 et Q8 inchangées et justes (`rerun_q16_q5_q8.txt`).
2. **Q7, transport non mentionné (génération / sévérité du juge)** : la réponse dit que l'hébergement en cure thermale est exclu (CG art. 9), ce qui répond à la question ; l'attendu ajoute que le transport l'est aussi. Le juge (0,6) considère cette omission comme essentielle. Discutable : la question ne porte que sur l'hébergement.
3. **Q4, source incomplète (génération)** : « implants non couverts (CG art. 7.4) » est juste, mais CG art. 9 (qui les exclut aussi) n'est pas cité. Seul écart de source : aucune source en trop sur les 18 questions.

## Erreurs trouvées puis corrigées pendant le développement

| Version | Constat du banc / de la relecture | Cause | Correction |
|---|---|---|---|
| 1re exécution | Q8 et Q16 refusées à tort | Le garde-fou rejetait 400 € et 825 € : le calcul était écrit dans le raisonnement du modèle, pas dans la réponse | Les calculs du raisonnement sont acceptés s'ils sont exacts et fondés sur des chiffres des articles cités |
| 1re exécution | L'avenant cité dans 10 réponses sans rapport (carence, implants, réclamations…) | Sans date de soins, la consigne « deux régimes » poussait à citer l'avenant partout | Consigne limitée aux articles réellement modifiés + filtre déterministe : une citation d'avenant n'est gardée que si l'article modifié est cité ou si son nouveau montant est utilisé |
| Garde-fou | Un « 80 €/jour » inventé passait le contrôle des montants | Toute opération libre (40 + 40) rend presque tout montant rond « justifiable » | Seuls sont acceptés les montants présents dans les articles cités ou issus d'un calcul écrit et revérifié |
| Banc | 11 « garanties inventées » sur des réponses justes | Échelle du juge : GEval note sur 10, le « 1 = aucun problème » demandé devenait 0,1 | Échelle explicite (10 / 0) et texte des articles fourni au juge en contexte |
| 20 / 20 mais 78 % de sources exactes | CG art. 3 (carence) cité en trop sur Q9, Q17, Q18 | Les règles transversales sont toujours fournies au modèle, qui les cite par prudence | Détection déterministe de l'ancienneté du contrat : sans ancienneté, consigne de ne pas parler de carence ; consigne de ne citer que les articles nécessaires |
| Après ce correctif | Q12 refusée (garde-fou) | Le modèle utilisait les chiffres de CG 7.2 sans le citer ; puis « 100 % santé » lu comme un taux | Réparation déterministe de citation (montant présent dans un seul article fourni non cité : citation ajoutée ; ambiguïté : refus) ; les noms entre guillemets « 100 % santé » ne sont pas des taux |
| Après ce correctif | Q1, Q7 trop courtes ; Q2 sans texte applicable ; Q20 « peut » devenu certain | Consigne « pas de précision non demandée » lue comme « dire moins » | La consigne vise les sources, pas le contenu ; texte applicable indiqué quand une date est donnée ; modalité du contrat conservée |
| Réponses attendues | Q12 cite CG 7.2 mais l'attendu ne l'avait pas | L'attendu utilisait le contenu de 7.2 (250 % BR des prothèses) sans le citer | CG art. 7.2 ajouté aux sources attendues de Q12 (décision du candidat) |

## Conclusions

- **L'objectif prioritaire est tenu** : aucune garantie inventée, aucun faux refus, dates et avenant appliqués correctement, prémisse fausse (Q12) corrigée et sourcée.
- **La précision des sources est passée de 89 % à 100 %** (78 % → 94 % de sources exactes), au prix de réponses parfois moins complètes (Q16 corrigée par une règle, Q7 restante) : il y a un arbitrage entre concision et exhaustivité, à régler avec les conseillers (que veulent-ils lire à l'écran ?).
- **Le garde-fou a joué son rôle** : quand le modèle a utilisé des chiffres sans source, la réponse a été refusée plutôt que publiée ; la réparation de citation transforme ce refus en réponse sourcée sans relâcher la règle.
- **Variance** : un modèle à raisonnement varie d'une exécution à l'autre (Q7 juste au passage précédent, fausse ici). Un seul passage sur 20 questions ne suffit pas : il faut plusieurs exécutions et une moyenne.
- **Le banc a trouvé des défauts dans le banc lui-même** (échelle du juge, source manquante dans l'attendu de Q12) ; un verdict du juge était faux (Q19, exclusion lue correctement mais rejetée) : un juge LLM doit toujours être relu, les métriques déterministes servent de garde-fou au juge.
- **Limites** : 20 questions, rédigées en même temps que l'assistant, avec un juge de la même famille que le générateur ; le score ne prouve pas la généralisation. Prochaines étapes : questions adverses (mois sans année, soins avant 2026, dates à cheval sur le 1er juillet, injections), plusieurs exécutions, et un juge d'une autre famille de modèles.
