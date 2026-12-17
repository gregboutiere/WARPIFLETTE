# Chaîne GitHub Actions WARPIFLETTE

Le workflow ".github/workflows/portable.yml" construit quatre paquets à partir des mêmes sources. Les runners Windows 2022 x64, Ubuntu 24.04 x64, macOS 15 Intel et macOS 15 arm64 exécutent les tests natifs, puis extraient le paquet et relancent son propre runtime depuis un chemin avec accents. Cette recette couvre les chemins, la lecture vidéo Qt, la détection de piste audio, les exports MP4/PNG et les fonctions vérifiées par les tests existants. Elle ne remplace pas une validation sur projecteur ou la vérification d'une vraie sortie audio.

### Premier lancement
1. Ajouter uniquement les fichiers versionnés de ce kit, sans les sauvegardes, fichiers personnels ni binaires locaux. Rien à configurer pour lancer les tests d'une branche ou d'une pull request.
2. Sur un dépôt privé, les paquets vérifiés sont disponibles dans l'exécution Actions. Une pull request ne reçoit aucun paquet téléchargeable ni permission d'écriture. Sur un dépôt public, les paquets binaires ne sont téléversés qu'au moment d'un tag approuvé.
3. Avant de pousser un tag, choisir explicitement une licence pour WARPIFLETTE (fichier LICENSE) et vérifier les obligations des composants réellement intégrés. Les sources correspondantes de FFmpeg + composants GPL, CPython, Qt/PySide6, OpenCV, NumPy et leurs bibliothèques liées doivent être identifiées et les offres/notices remises selon leurs licences. Ne pas prendre un lien vers la branche principale d'un projet pour les sources exactes d'un binaire.
4. Le propriétaire du dépôt renseigne packaging/redistribution-reviewed.json (copier le fichier .example), avec le tag exact, le nom du responsable de la revue et les liens publics vers les sources et notices vérifiées pour chacun des quatre paquets. Configurer ensuite la variable GitHub Actions WARPIFLETTE_REDISTRIBUTION_REVIEWED à true. Cette signature humaine n'est ni une analyse juridique automatisée ni un bouton d'obtention de licence. Relire l'inventaire à chaque changement de dépendances.
5. Le tag v1.0.0 (ou v1.0.0-rc.1) lance les quatre builds. Si un test, une extraction, la vérification d'un SHA-256 ou la revue échoue, aucune release n'est créée. Si tout réussit, le workflow crée un **brouillon**. L'autorisation de publier ce brouillon appartient au mainteneur. Un brouillon existant n'est pas écrasé par une relance.

### Noms et contrôles
- WARPIFLETTE-Windows-x64.zip
- WARPIFLETTE-Linux-x64.tar.gz
- WARPIFLETTE-macOS-Intel.zip
- WARPIFLETTE-macOS-AppleSilicon.zip

Chaque archive a un .sha256 et un rapport .provenance.json. Les quatre paires sont à nouveau contrôlées avant le brouillon, qui inclut SHA256SUMS.txt et la revue des sources. macOS utilise ditto pour préserver les liens et droits d'exécution. Aucun paquet n'est signé Developer ID ni notarisé ; ne pas désactiver Gatekeeper pour le distribuer.

Si un binaire matériel FFmpeg est absent du build de la cible, le logiciel continue en CPU. Un encodeur présent dans la liste n'est pas un GPU validé. La CI n'essaie pas NVENC, Quick Sync, AMD ni VideoToolbox sur du matériel.

Références : [runners Github](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [licence et distribution FFmpeg](https://ffmpeg.org/legal.html), [documentation du kit](packaging/README.md), [dépendances CI](packaging/CI-DEPENDENCIES.md).
