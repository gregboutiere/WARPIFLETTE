# WARPIFLETTE · Map it. Bake it. Play it.

Outil de mapping vidéo local sous Windows. **Lancer WARPIFLETTE.cmd** ouvre l’interface. **Démo** charge le MOV ProRes/PCM fourni avec un quad déformé. Tu peux aussi ouvrir le projet UHD fourni dans `demo`.

**V1 portable et tests :** voir [les paquets et leur statut](WARPIFLETTE-RECETTE-MULTIPLATEFORME.md) et [la chaîne GitHub Actions](GITHUB-ACTIONS.md). Les médias de démo des paquets sont générés automatiquement ; aucun média personnel n’est inclus dans le dépôt. Les sections historiques ci-dessous décrivent des versions antérieures.

## De la vidéo au projecteur

1. Importe le master. Choisis l’écran et la résolution du canevas séparément. Le bouton « Reprendre la résolution de l’écran » utilise la définition physique rapportée par Windows/Qt.
2. Choisis Fit (« Ajuster »), Fill (« Remplir »), « Étirer », « Taille native » ou « Manuel ». Déplace les quatre points de contrôle, avec Maj + glisser pour bouger tout le quad et les flèches pour affiner. Une coordonnée peut être saisie en pixels. Les quads croisés ou retournés sont rejetés.
3. « Projeter » affiche uniquement le rendu sur l’écran choisi. Échap ferme cette fenêtre quand elle a le focus ; un second clic sur « Projeter » la ferme aussi. La mire est optionnelle et exclue du fichier exporté.
4. Enregistre le projet JSON versionné `.warpiflette`. En rouvrant un projet, l’app peut relocaliser le média. La dernière session est enregistrée dans `reprise.warpiflette`, que tu peux ouvrir explicitement.
5. Choisis H.264 ou H.265, une piste audio ou « Sans son », puis « Exporter MP4 ». Pour un vrai lecteur d’expo, valide le format sur le modèle BrightSign concerné avant de partir en installation.

L’export ne capture pas la fenêtre : FFmpeg décode le master, Qt applique exactement la même homographie qu’en aperçu, et FFmpeg encode les images calculées et la piste audio AAC-LC stéréo 48 kHz. La résolution du MP4 est celle du canevas, pas celle de la source. Une source CFR garde sa cadence rationnelle ; une source VFR est échantillonnée en CFR à sa cadence nominale reconnue (sinon sa moyenne mesurée), ou à la cadence choisie, par répétition/suppression d’images, en gardant la chronologie. Le curseur de prévisualisation est indépendant de l’export. Le média source ne change jamais. Le fichier final n’est rendu disponible qu’après vérification par FFprobe ; aucun fichier existant n’est écrasé.

## Installer et tester

Python 3.10+ avec PySide6, NumPy et OpenCV (versions testées dans `requirements.txt`), FFmpeg et FFprobe sur le PATH, ou les exécutables FFmpeg et FFprobe dans le dossier `bin`. FFmpeg doit inclure libx264, libx265 et AAC. Le script d’installation crée un environnement virtuel et installe PySide6 s’il manque. Après installation, l’utilisation est entièrement locale. Pas de compte ni d’abonnement.

Recette PowerShell :
```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:WARP_UHD = '1'
python -X utf8 test_warpiflette.py
```

Sous Fedora, utiliser un venv Python, PySide6 avec le plugin Qt Wayland et installer FFmpeg/FFprobe avec les encodeurs nécessaires, puis lancer `python warpiflette.py`. Aucun build natif n’est requis pour ce code Python. Windows est le seul OS essayé ici.

## V0.2

Lancer par `Lancer WARPIFLETTE.cmd`. Le moteur de la V1 est conservé pour les projets sans déformations supplémentaires. Une archive versionnée vérifiée est disponible dans `backups`. Les fichiers JSON V1 s’ouvrent toujours. Fedora/Wayland et la sortie physique ne sont pas validés ici.

- **Démo** ou `demo/V02 Courbure et masque.warpiflette` : un quad déformé, un mesh et un masque à contour doux. Dans **Déformations**, sélectionner Quad, Mesh ou Masques. Les poignées restent sélectionnées au clavier. Maj + glisser déplace le quad ou le masque entier. Une grille différente initialise un nouveau maillage sans modifier le quad.
- Le maillage interpole les points en continu. Les repliements détectés sont refusés. Les masques sont en coordonnées de sortie ; l’inversion conserve l’intérieur. Le contour doux est exprimé en pixels du canevas et suit la même géométrie à l’export.
- **Qualité** : texture bilinéaire, bicubique ou Lanczos, définition d’aperçu réglable, anticrénelage géométrique logiciel 2/4/8 échantillons, supersampling export ×1/×1,5/×2. Le MSAA matériel, le mipmapping et l’anisotropie ne sont pas implémentés. Le moteur limite la taille de l’image intermédiaire et propose de baisser le facteur si nécessaire.
- **Export** : Full HD Safe (AVC High) et UHD Safe (HEVC Main), profils génériques 4:2:0 8 bits avec un CBR cible de 20 Mb/s. Le débit mesuré peut s’écarter de la cible, notamment sur un clip très court. L’onglet affiche le mode et les débits choisis ; la barre d’état indique la voie utilisée et le débit mesuré. Les paramètres du modèle sont des gardes prudents, pas une certification du matériel.
- **Auto** utilise NVENC seulement si le test FFmpeg passe, sinon CPU. Avec le pilote NVIDIA 552.44 et le FFmpeg actuel sur ce PC, NVENC est détecté mais ne démarre pas (API requise 13.0, pilote 12.2). Nul besoin de modifier le pilote pour utiliser le logiciel.
- La copie est tentée uniquement si rien ne change géométriquement, au format, débit et cadence attendus et avec des horodatages compatibles. Sinon le rendu repart du fichier original. Copier l’AAC est une option séparée. Le choix Muet reste limité à la prévisualisation.

Sources de référence : [Formats vidéo BrightSign](https://docs.brightsign.biz/technical/video-formats-and-codecs) et [matrice série 5](https://docs.brightsign.biz/hardware/series-5-feature-matrix). La compatibilité dépend du modèle et du firmware. Valider sur le BrightSign et le vidéoprojecteur de l’exposition.

## Recettes de régression

Depuis PowerShell : `$env:QT_QPA_PLATFORM='offscreen'`, puis `python -X utf8 test_warpiflette.py`, `python -X utf8 test_v02.py` et `python -X utf8 test_resolutions.py`. Les essais génèrent uniquement des médias synthétiques temporaires.

Sur une autre machine, installer les dépendances listées dans `requirements.txt` via le lanceur d’installation. Le dossier local `.deps` de Windows n’est pas à copier sur Fedora.


## V0.3

Au démarrage, grille de démonstration et outil Quad. Dans le canevas, glisser l’intérieur d’une surface pour la déplacer entière, ou glisser un point pour le déplacer seul. Flèches : 1 px, Maj + flèches : 10 px, Ctrl+Z : annuler une opération. En mode Masques, cliquer le masque souhaité, tirer le carré pour changer l’échelle et le cercle pour pivoter. Les contours d’édition restent sur le canevas, pas dans la sortie.

Le panneau Export choisit une résolution autonome. Si le ratio change, l’image est centrée avec des bandes noires plutôt qu’étirée. Un preset s’allume et fixe ses paramètres ; une retouche rend le preset Personnalisé sans réinitialiser les autres champs. Un clic sur le preset rétablit ses valeurs. Les projets antérieurs gardent la résolution du canevas comme sortie par défaut.

Le mode Auto privilégie le CPU pour le CBR des profils Safe et ne sélectionne NVENC pour les autres modes que si un encodage MP4 de test passe. Le nouveau pilote est détecté, mais les diagnostics CBR NVENC n’ont pas été fiables sur ce poste. Le moteur de déformation reste sur CPU. Les recettes ont été réalisées sur Windows ; les futurs paquets portables Windows et Fedora (GNOME/Sway) ne sont pas inclus dans cette livraison.


### Accélération matérielle à l’export
Le panneau Export propose un test NVENC volontaire. Il encode un petit MP4
synthétique, puis valide la sortie ; il ne se lance ni à l’ouverture ni pendant
un export CPU. La case n’est utilisable que pour le réglage vidéo validé dans
cette session. Le moteur de mapping reste sur CPU, ainsi que l’encodage CBR
(notamment BrightSign Safe). Après une erreur d’encodage NVENC signalée par
FFmpeg, l’export repart sur CPU et désactive la validation de ce réglage.
Un blocage complet de Windows ne peut pas être récupéré par l’application.


### Fluidité du canevas et du projecteur
Le Quad simple garde son chemin direct. Pour le maillage, les masques et les
filtres avancés, le rendu CPU est séparé de l’interface. Les deux vues conservent
la dernière image rendue et ne laissent pas s’empiler les images vidéo en retard.
La résolution d’aperçu reste réglable dans Qualité. La définition, le filtrage
et l’anticrénelage d’export ne changent pas.


### Navigation du canevas
Molette : zoom centré sur le pointeur, de 5 % à 1600 %. Maintenir le clic
molette ou Espace + clic gauche permet de déplacer la vue. Espace seul
lance ou met en pause la lecture. La barre du canevas affiche le zoom et
propose le cadrage du canevas, de tous les objets (sommets hors cadre inclus)
ou l’échelle réelle (100 %, un pixel du canevas par pixel physique).
Les sommets hors cadre restent manipulables avec leur outil habituel.
Ces commandes ne modifient ni le projet, ni la projection, ni l’export.


### Transport et export partiel
In / I et Out / O incluent l’image courante ; la poignée Out représente la
limite après la dernière image. Tout réinitialise la plage. La boucle In/Out
est distincte de la boucle du média. In et Out sont enregistrés avec le projet.
Le timecode HH:MM:SS:FF est non-drop ; le transport à cadence constante utilise
la cadence source rationnelle, même pour 23,976 / 29,97. Quand la cadence
variable est détectée, le timecode représente des repères sur la cadence
nominale (pas un numéro exact d’image source).
Le panneau Export choisit le média entier, In/Out, ou dix secondes maximum
depuis la tête. Les coupes cherchent le point de départ dans la source et ne
rendent que la plage demandée. Elles réencodent les bords précisément avec
les réglages courants plutôt que de couper les flux bruts aux images clés.


### Commandes de régie
Pictogrammes vectoriels et barre adaptable. Espace : lecture/pause ; avec
clic gauche sur le canevas : déplacement de la vue. M : muet ; L : boucle
média (ou coupe la boucle In/Out active) ; Maj+L : boucle In/Out ; I/O :
marquer In et Out. Dans la barre, les quatre flèches restent affectées au
mapping. Les boutons image précédente/suivante sont indépendants.


### Export image fixe
Une sélection In/Out d’une seule image fait passer l’export de plage en PNG.
Les commandes d’encodage vidéo et audio sont alors grisées sans que leurs
valeurs changent. Étendre la sélection rétablit le MP4. Média entier et Test
rapide restent disponibles dans le menu. Le bouton Appareil photo exporte
l’image courante sans modifier les points In/Out.
Le PNG sans perte est produit depuis le média original avec le moteur de
mapping hors ligne : résolution de sortie, Quad, Mesh, masques, filtrage,
anticrénelage et supersampling. Il utilise le rendu SDR RGB 8 bits du moteur,
pas une capture du canevas ou du projecteur.
