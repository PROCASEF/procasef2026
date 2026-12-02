# Web mapping – Bureaux fonciers communaux (PROCASEF)

Carte interactive du **niveau d'opérationnalisation des bureaux fonciers communaux** :
138 communes ciblées par le PROCASEF, dont 10 bureaux non construits (base d'analyse : 128 communes),
situation au 12 novembre 2026. Fond de carte : **OpenStreetMap**. Bibliothèque cartographique : **Leaflet 1.9.4**.

## Démarrage

```bash
python3 fetch_leaflet.py          # télécharge Leaflet dans lib/leaflet/ (une seule fois)
python3 -m http.server 8000       # puis ouvrir http://localhost:8000
```

`index.html` fonctionne aussi par double-clic (les données sont chargées en `<script>`, pas en `fetch`).
Une connexion Internet est nécessaire pour les tuiles OpenStreetMap. Si `lib/leaflet/` est absent,
la page se rabat automatiquement sur le CDN unpkg.

## Fonctionnalités

- Communes colorées par statut : opérationnelle (vert), partiellement opérationnelle (orange),
  non opérationnelle (rouge), non construit (gris foncé) ; limites de grappes en trait noir avec leur nom (cases « Limites » et « Noms » dans la légende).
- Infobulle au survol, **fiche détaillée au clic** (7 critères ✓/✗, internet, électricité, commentaire).
- Bilan national : cliquer sur une tuile ou une case de la légende masque / affiche un statut.
- Tableau par grappe : cliquer sur une ligne zoome sur la grappe et filtre la carte (re-cliquer pour annuler).
- Recherche de commune, bouton « Vue d'ensemble », mise en page adaptée aux mobiles.

## Structure

```
index.html            page principale
css/style.css         styles
js/app.js             carte, légende, filtres, tableau de bord
lib/leaflet/          Leaflet (créé par fetch_leaflet.py)
fetch_leaflet.py      téléchargement de Leaflet
data/
  communes.js         communes en WGS84 + statut + critères   (généré)
  grappes.js          limites de grappes + positions des noms  (généré)
  stats.js            totaux nationaux, par grappe, critères   (généré)
  prepare_data.py     script de génération des 3 fichiers ci-dessus
  trace_limites.py    vectorise les limites de grappes (territoire entier) depuis la carte de référence
  limites_grappes_trace.json   résultat de trace_limites.py (repris par prepare_data.py)
  source/             fichiers d'origine (GeoJSON EPSG:32628 et Excel)
```

## Régénérer les données

Après mise à jour de l'Excel ou du GeoJSON (nécessite `openpyxl`) :

```bash
python3 data/prepare_data.py data/source/bilan.geojson \
        data/source/Plan_daction_operationnalisation_BF.xlsx \
        data/source/limite_grappe.geojson
```

Le script reprojette de UTM 28N (EPSG:32628) vers WGS84, simplifie légèrement les géométries (12 m),
rapproche les communes de l'Excel par nom et construit les limites de grappes à partir de `limite_grappe.geojson` (champ `Grappe`) en ne gardant que
les arêtes frontières entre deux grappes différentes ; chaque nom est placé à l'intérieur de sa grappe.

## Limites des grappes

Les GeoJSON ne contiennent que les 138 communes de la 1re phase, alors que la carte QGIS de référence entoure
le **territoire entier** de chaque grappe. `data/trace_limites.py` cale cette carte
(`data/source/carte_bilan_reference.jpg`) sur les coordonnées UTM, isole chaque grappe et vectorise son contour
(précision ≈ 200 m). Pour un tracé exact, exportez de QGIS la couche des grappes (polygones) et remplacez ce tracé.

```bash
python3 data/trace_limites.py data/source/carte_bilan_reference.jpg data/source/limite_grappe.geojson   # opencv-python, numpy, scipy
python3 data/prepare_data.py ...                                                                        # régénère grappes.js
```

## Règles de calcul

- **Statut** : celui de la couche `bilan` du GeoJSON, avec la règle « *opérationnelle = 7/7 critères* » :
  les communes classées opérationnelles dans le GeoJSON mais ne remplissant pas les 7 critères
  (13 → 6) sont reclassées « partiellement opérationnelles » (74 → 81), ce qui donne 6 / 81 / 41 / 10.
- **Grappe** : colonne « Grappe » de l'Excel (repli sur `limite_grappe.geojson` si elle est vide).
  Elle diffère de `limite_grappe.geojson` pour 3 communes (Gabou, Moudery, Ballou : Boundou dans l'Excel, Vallée du fleuve dans le GeoJSON).
- **Critères remplis** (colonnes de l'Excel) : réception = « Réceptionné » ; mobilier et matériel = « Livré » ;
  internet et électricité = réponse commençant par « oui » ; SIFCOM = « déployé » ; données = « Données intégrées ».
  Les pourcentages sont calculés sur la base de 128 communes construites.

© contributeurs OpenStreetMap – données PROCASEF.
