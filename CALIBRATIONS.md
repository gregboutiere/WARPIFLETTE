# Format de calibration WARPIFLETTE 1

Fichier JSON UTF-8, sans chemin de média. L'extension recommandée est
`.warpcal.json`. Le format et les coordonnées sont identiques sur Windows
et Linux.

L'objet racine contient exactement `format` (chaîne
`warpiflette.calibration`), `version` (entier 1), `name` (nom de 1 à 120
caractères imprimables) et `calibration` (objet).

| Clés de calibration | Sens |
|---|---|
| width, height | Dimensions entières du canevas en pixels, 32 à 8192 par axe. |
| quad | Quatre paires normalisées x,y, dans l'ordre haut-gauche, haut-droite, bas-droite, bas-gauche. |
| mode, zoom, x, y | Adaptation du média : Ajuster, Remplir, Étirer, Taille native ou Manuel. Zoom relatif ; x et y sont en pixels du canevas. |
| mesh_on, mesh_n, mesh_points, mesh_offset | Activation booléenne, nombre de points par côté, paires normalisées rangées ligne par ligne, décalage normalisé. |
| masks_on, masks | Activation booléenne et liste de polygones. Chaque masque contient `points` (paires normalisées du canevas) et `feather` (adoucissement en pixels du canevas). |
| color | Facultatif. Objet de corrections SDR, toutes de −100 à +100, neutres à zéro : brightness, contrast, gamma, saturation, temperature, tint. |
| flip_x, flip_y | Facultatifs. Deux booléens pour le retournement du contenu avant déformation, inactifs par défaut. |
| point_locks | Facultatif. Dictionnaire des verrous de points de contrôle de l'éditeur : clés `Quad`, `Mesh` ou `Mask:<index>`, valeurs sous forme de listes d'indices de points. Les indices commencent à zéro. |

0,0 désigne le coin haut-gauche du canevas et 1,1 son coin bas-droite ;
des points hors cadre sont possibles dans les limites géométriques de
l'application. Un fichier importé est validé avant application. Le fichier
ne contient ni les réglages vidéo/audio d'export, ni le nom d'écran, ni les
points In/Out. La calibration s'applique au média ouvert sans le relocaliser.
