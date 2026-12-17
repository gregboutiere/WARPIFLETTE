# WARPIFLETTE V1 : recette multiplateforme

Un même code source, avec une distribution native par système et architecture. Aucun Python ne doit être installé **par le public** : les scripts de construction utilisent un Python constructeur et embarquent un runtime dans chaque paquet. Aucun besoin d’installer FFmpeg non plus. Le pilote et les bibliothèques d’affichage/audio restent ceux du système.

| Cible | Préparation | Limite de validation |
| --- | --- | --- |
| Windows 11 x64 | ZIP natif, lanceur CMD | Tests logiciels et archive extraite ; contrôler séparément toute vraie projection multi-écrans et la sortie audio. |
| Windows 10 x64 | Même ZIP, cible Qt 6.10 : 1809 minimum | Aucun poste Windows 10 testé. |
| Fedora Workstation GNOME x64 et Fedora Sway x64 | Build Fedora natif, paquet TAR.GZ unique pour les deux sessions | Le test Debian headless ne valide ni Fedora, ni Wayland, ni la projection ou PipeWire. Tester chaque session nativement. |
| macOS Intel et Apple Silicon | Construction sur des Mac natifs, deux TAR.GZ, lanceur .command, Qt 6.10 : macOS 13 minimum | Non construits ni testés en l’absence de Mac. Signature et notarisation non réalisées. |

## Encodeurs
CPU par défaut (et uniquement CPU pour CBR/BrightSign Safe). Le bouton du panneau d’export vérifie d’abord ce que l’exécutable FFmpeg embarqué annonce, puis lance un MP4 court et contrôle son profil, sa cadence et sa résolution via FFprobe. La case ne s’active qu’après succès **pour le réglage courant**. Windows essaie NVIDIA NVENC, Intel Quick Sync puis AMD AMF. Fedora peut essayer NVENC, Quick Sync puis VA-API pour des périphériques Intel/AMD accessibles. macOS essaie VideoToolbox en interdisant le secours logiciel interne. Les nouveaux encodeurs matériels sont candidats en VBR plafonné ; NVENC garde le mode CQ existant. En cas d’erreur d’encodage récupérable, l’export repart sur CPU. Ce mécanisme ne protège pas contre un blocage système dû à un pilote. L’encodage matériel ne change ni le décodage Qt ni le rendu du mapping sur CPU.

Selon le FFmpeg transmis au builder, un encodeur peut ne pas être compilé dans le paquet. Utiliser un build embarquable incluant les encodeurs souhaités sur la cible ; vérifier d’abord avec ffmpeg -encoders puis avec un export réel. Le test FFprobe ne garantit ni la qualité perceptuelle, ni chaque instant du débit, ni la lecture sur BrightSign physique.

## Recette native avant publication
1. Extraire dans un chemin déplacé avec espaces et accents, sur une machine sans Python ni FFmpeg dans PATH. Démarrer via le lanceur distribué. Ouvrir un projet et son média de test depuis un dossier déplacé ; essayer aussi la relocalisation d’un média externe.
2. Lire le clip de démonstration. Contrôler image et son sur la vraie sortie audio de la machine, choix de piste, pause, In/Out et boucle. L’essai automatique ne vérifie pas le son entendu.
3. Brancher un second écran/projecteur. Choisir chaque sortie, vérifier plein écran, résolution et mise à l’échelle, absence de poignées, Blackout sans arrêt de lecture, Échap et branchement/débranchement. Sous GNOME/Sway, confirmer QT_QPA_PLATFORM=wayland, puis vérifier l’écran réellement choisi par le compositeur, pas uniquement celui annoncé dans le menu.
4. Exporter une plage H.264 + AAC, un HEVC BrightSign sur CPU et un PNG mappé. Lire les MP4 depuis leur destination avec le son ; tester un vrai BrightSign si le paquet doit être livré pour cette installation.
5. Avec les pilotes adéquats et après avoir sauvegardé, tester chaque famille GPU séparément en VBR ; comparer le résultat avec l’export CPU. Consigner matériel, pilote, build FFmpeg, écran et mode de session. Aucun succès simulé ou statut « détecté » n’est un résultat matériel.

Le constructeur et ses entrées sont dans packaging/README.md. Les tests de logique des encodeurs sont dans test_encoder_routes.py, ceux des chemins dans test_portable_paths.py. Le script de recette automatique présent dans la distribution se lance en passant le dossier extrait à son Python embarqué, par exemple sous Windows depuis la racine : python\\python.exe -I -B recette_portable.py . ; sous Linux/macOS : ./python/bin/python3 -I -B recette_portable.py .
