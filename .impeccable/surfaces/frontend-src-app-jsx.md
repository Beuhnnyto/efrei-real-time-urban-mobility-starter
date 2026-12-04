---
version: 1
slug: "frontend-src-app-jsx"
primary_target: "frontend/src/App.jsx"
related_targets: []
---

# Surface : dashboard Voltaire

Scope : application React unique (frontend/src). Mode : Operate.
Audience : jury EFREI sur poste de bureau / projecteur, salle éclairée ; opérateur de flotte fictif.
Tâche : trouver en quelques secondes chaque exigence du sujet (8 KPI, graphiques, carte, filtres, actualisation, cas < 20 %) et comprendre où recharger.
Contenu réel : flux GBFS Dott (véhicules, places virtuelles, zones réglementées, tarif), Open-Meteo, historique Cassandra.
Contraintes : seuils batterie 20 / 40 % ; désactivés/réservés non publiés par Dott, à expliquer ; aucune valeur codée en dur.

## Direction contract

THESIS : la tournée de recharge se lit comme une ligne de métro ; chaque zone prioritaire est une station, dans l'ordre de passage calculé. Refuse le tableau de bord générique « cartes KPI + carte + graphiques » sans fil conducteur.

OWN-WORLD : fond #f7f8fa, cartes blanches filetées #e3e6ec, encre #16213e, ligne teal #00a88f (tournée, sélection, marque), états batterie rouge #d7372f / orange #e8901c / vert #1f9d55 doublés par la forme (anneau, demi-plein, plein). Sans humaniste de signalétique (Hind), chiffres tabulaires, pastilles numérotées, tracé épais à stations.

STORY : le jury voit la flotte, la tournée et ses arrêts, filtre les véhicules < 20 %, ouvre une station ou un vélo, lit l'historique et comprend les limites du flux.

FIRST VIEWPORT : en-tête (marque, navigation par sections avec volumes, fraîcheur, Actualiser) ; barre de filtres ; bandeau de ligne « Tournée T1 » avec 10 stations ordonnées, distance et durée ; dessous, carte claire bornée à la zone de service (60 %) avec la ligne tracée, et colonne de 8 KPI + répartition batterie. Action primaire : « Batterie < 20 % » en tête des filtres.

FORM : plan de ligne de métro (choix n° 1 de ma liste, carte IMPECCABLE’S PICK) · seed:1bcb2bcd497b6df2

FINISH : unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
