# Analyse des erreurs du banc d'évaluation

Exécution du 04/12/2026 : génération `deepseek-flash`, juge `deepseek-v4-pro`, embeddings `openai/text-embedding-3-small`, top-k 8. Détail : `eval_details.csv` ; synthèse : `eval_summary.csv`.

## Résultats

| Indicateur | Valeur | n |
|---|---|---|
| Réponses exactes (juge + statut + faits clés) | **20 / 20** | 20 |
| Garanties inventées | **0** | 20 |
| Refus justes (Q10, Q11) | 2 / 2 | 2 |
| Faux refus | 0 / 18 | 18 |
| Sources exactes (ensemble identique) | 14 / 18 (78 %) | 18 |
| Rappel des sources / précision moyenne | 100 % / 89 % | 18 |
| Rappel de la recherche (articles attendus parmi les articles récupérés) | 100 % | 18 |

## Erreurs restantes

1. **Sources en trop (Q9, Q12, Q17, Q18)** : la réponse est juste mais cite un article de plus que l'attendu. Q9, Q17 et Q18 ajoutent CG art. 3 (délais de carence), Q9 ajoute CG art. 6.2 (montant de l'équipement), Q12 ajoute CG art. 7.2 (pour expliquer d'où vient le « 250 % BR » de la prémisse fausse). Aucune source manquante (rappel 100 %). Cause : les règles transversales (carence, exclusions) sont toujours fournies au modèle, qui les mentionne par prudence. Ce n'est pas faux pour un conseiller, mais c'est moins précis que l'attendu.
2. **Omissions mineures relevées par le juge (Q5 0,8 ; Q11 0,7 ; Q13 0,9 ; Q20 0,8)** : conclusion juste, une précision secondaire absente (date d'application de l'avenant pour Q5, révision au 1er janvier pour Q11 et Q20, « OPTAM-CO » pour Q13). Toutes au-dessus du seuil de 0,7.

## Erreurs trouvées puis corrigées pendant le développement

| Version | Constat du banc / de la relecture | Cause | Correction |
|---|---|---|---|
| 1re exécution | Q8 et Q16 refusées à tort | Le garde-fou rejetait 400 € et 825 € : le calcul était écrit dans le raisonnement du modèle, pas dans la réponse | Les calculs du raisonnement sont acceptés s'ils sont exacts et fondés sur des chiffres des articles cités |
| 1re exécution | L'avenant cité dans 10 réponses sans rapport (carence, implants, réclamations…) | Sans date de soins, la consigne « deux régimes » poussait à citer l'avenant partout | Consigne limitée aux articles réellement modifiés + filtre déterministe : une citation d'avenant n'est gardée que si l'article modifié est cité ou si son nouveau montant est utilisé |
| Garde-fou | Un « 80 €/jour » inventé passait le contrôle des montants | Toute opération libre (40 + 40) rend presque tout montant rond « justifiable » | Seuls sont acceptés les montants présents dans les articles cités ou issus d'un calcul écrit et revérifié |
| Banc | 11 « garanties inventées » sur des réponses justes | Échelle du juge : GEval note sur 10, le « 1 = aucun problème » demandé devenait 0,1 | Échelle explicite (10 / 0) et texte des articles fourni au juge en contexte |

## Conclusions

- **L'objectif prioritaire est tenu** : aucune garantie inventée, aucun faux refus, dates et avenant appliqués correctement, prémisse fausse (Q12) corrigée.
- **Le maillon faible est la précision des sources**, pas l'exactitude : à corriger en demandant au modèle de ne citer la carence que si la question donne une ancienneté, ou en ne fournissant les règles transversales que lorsqu'elles sont pertinentes.
- **Le banc a trouvé un défaut dans le banc lui-même** (échelle du juge) : un juge LLM doit toujours être relu, et les métriques déterministes (statut, faits clés, sources) servent de garde-fou au juge.
- **Limites** : 20 questions, rédigées en même temps que l'assistant, avec un juge de la même famille que le générateur ; un score de 20 / 20 n'est pas une preuve de généralisation. Prochaines étapes : questions adverses (mois sans année, soins avant 2026, dates à cheval sur le 1er juillet, injections), plusieurs exécutions pour mesurer la variance, et un juge d'une autre famille de modèles.
