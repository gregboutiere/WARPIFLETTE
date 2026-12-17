# Paquets portables WARPIFLETTE

Les archives sont spécifiques au système et au processeur : Windows/Fedora x86-64, macOS Intel x86-64 et Apple Silicon arm64. Aucun paquet macOS n’est qualifié sans test natif. Elles contiennent l’application, son propre runtime Python, Qt/PySide6, OpenCV, NumPy et FFmpeg/FFprobe, ainsi qu’une mire de démonstration générée. Aucun média utilisateur, projet personnel ou fichier de récupération n’est livré. Elles n’installent aucun pilote, ne modifient pas le système et ne prétendent pas certifier un lecteur BrightSign physique.

## Windows

Décompresser l’archive dans un dossier accessible en écriture et double-cliquer sur **Lancer WARPIFLETTE.cmd**. Ne pas lancer le programme directement à l’intérieur du ZIP. Python/FFmpeg n’ont pas à être installés séparément. Kit pour Windows x64 ; les pilotes de projection et NVIDIA restent ceux de la machine. L’encodage matériel reste facultatif et séparé du rendu/de la lecture.

Reconstruction avec Python officiel x64 et les exigences verrouillées du projet installées dans le même environnement ou fournies avec `--site` (plusieurs fois si nécessaire). Utiliser un vrai répertoire FFmpeg, pas le dossier de shims Scoop :

```powershell
$ff = "$HOME\scoop\apps\ffmpeg\current"
python packaging/build_portable.py --site .deps --site "$env:APPDATA\Python\Python310\site-packages" --ffmpeg-bin "$ff\bin" --ffmpeg-license "$ff\LICENSE" --output-dir dist --label recette
```

Utiliser le chemin de site-packages correspondant à la version de CPython fournie par `--runtime`, ou omettre `--site` si les trois dépendances sont déjà visibles du Python de compilation.

## Fedora : GNOME Wayland et Sway

Décompresser avec `tar -xzf LE_PAQUET.tar.gz`, puis lancer `./lancer-warpiflette` depuis le répertoire extrait. Utiliser un emplacement **non monté en noexec**. Qt détecte normalement la session Wayland. `QT_QPA_PLATFORM=wayland ./lancer-warpiflette` force le test Wayland natif ; ne pas prendre un test offscreen ou XWayland pour une validation de Wayland. Les bibliothèques graphiques et audio de la session restent des dépendances de l’OS. Sway et GNOME peuvent décider eux-mêmes de la position d’une fenêtre : vérifier que le plein écran propre s’ouvre sur le bon projecteur, repositionner la fenêtre via le compositeur si nécessaire.

Construire sur Fedora x86-64. Fournir un CPython **install_only autonome et relogeable** (par exemple issu de python-build-standalone), pas /usr, un venv ou un simple lien. Fournir un FFmpeg/FFprobe autonome x86-64 avec H.264 libx264, H.265 libx265, AAC, PNG et ProRes, sa licence et les bibliothèques dont il dépend s’il n’est pas statique. Le builder recopie les deux exécutables ; préférer un FFmpeg statique afin de ne pas dépendre de bibliothèques système hors Fedora. Utiliser un Python constructeur x86-64 de la même version mineure que ce runtime. Exemple de préparation isolée :

```sh
python3 -m pip install --only-binary=:all: --target "$PWD/.deps-fedora" -r requirements.txt
python3 packaging/build_portable.py --runtime /chemin/vers/python --site .deps-fedora \
  --ffmpeg-bin /chemin/vers/ffmpeg/bin --ffmpeg-license /chemin/vers/ffmpeg/LICENSE \
  --output-dir dist --label recette
```

Tout build lance une recette offscreen dans un répertoire déplacé avec espaces et accent, vérifie les imports réellement embarqués, le chargement de WARPIFLETTE, la disponibilité des encodeurs et publie le SHA-256. Le test d’interface matérielle ne s’y substitue pas : sur GNOME puis Sway, vérifier prise en charge Wayland, son PipeWire, deuxième écran, Blackout, glissement et annulation, ouverture vidéo démo, PNG, lecture d’un export partiel et retour du plein écran. Garder la mention **recette** tant que les tests n’ont pas été réalisés.

## macOS (Intel et Apple Silicon)

Compiler séparément sur un Mac Intel et un Mac Apple Silicon, en utilisant le Python natif de chaque machine (pas Rosetta). Utiliser un runtime CPython autonome relogeable de même version mineure que le Python de construction, des roues natives et des binaires FFmpeg/FFprobe sans dépendances Homebrew externes, avec les encodeurs et licences indiqués plus haut. Les outils de ligne de commande Apple fournissent `lipo` et `otool` pour les contrôles d’architecture et de dépendances.

```sh
python3 -m pip install --only-binary=:all: --target "$PWD/.deps-macos" -r requirements.txt
sh packaging/build-macos.sh --runtime /chemin/vers/python --site .deps-macos \
  --ffmpeg-bin /chemin/vers/ffmpeg/bin --ffmpeg-license /chemin/vers/ffmpeg/LICENSE \
  --output-dir dist --label recette
```

Extraire l’archive dans un dossier utilisateur et lancer **Lancer WARPIFLETTE.command** ou `sh "./Lancer WARPIFLETTE.command"`. Le kit n’est ni signé ni notarié. Pour distribuer largement, prévoir une signature et une notarisation Apple ; ne pas désactiver les protections système. Recette requise sur chaque architecture : lancement, ouverture vidéo, transport, son, étalonnage, sortie sur un deuxième écran et export PNG/MP4. Ne pas publier de binaire macOS avant cette recette.

## Distribution

Paquets de recette interne, sans signature logicielle. Vérifier les licences et obligations de redistribution des builds réellement choisis (FFmpeg/libx264/libx265 GPL, Qt/PySide6 et autres dépendances), y compris la mise à disposition du code source correspondant si exigée, avant diffusion externe. Le builder conserve Python, FFmpeg et les métadonnées/licences des roues fournies, mais ne publie pas les sources des dépendances.
