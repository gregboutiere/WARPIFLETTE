# Dépendances natives de la CI

Depuis le dépôt, avec Python 3.12 natif, exécuter :

    python packaging/ci_toolchain.py --target linux-x64 --output .ci-toolchain

Cibles : windows-x64, linux-x64, macos-x64, macos-arm64. Sortie neuve seulement ; aucune installation système. Binaire FFmpeg et FFprobe dans ffmpeg/bin, licence ffmpeg/LICENSE.txt et URL, empreintes et configuration dans provenance.json. Sur Unix, Python autonome 3.12.16 sous python/. Sous Windows, employer le CPython 3.12 natif de setup-python et ne pas passer --runtime au constructeur (3.12.10 si la version 3.12.16 n’est pas disponible).

[FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds) Windows/Linux : archives GPL figées par SHA-256. Le tag amont autobuild-2026-12-17-12-44 et la révision 989534991c sont épinglés. Un changement de contenu fait échouer le téléchargement, jamais une mise à niveau silencieuse. [ffmpeg-static](https://github.com/eugeneware/ffmpeg-static/releases/tag/b6.1.1) macOS : binaires et licence figés séparément ; le tag identifie la distribution, pas la version FFmpeg réelle (inscrite par chaque binaire dans provenance.json). [Python Build Standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) : distribution 3.12.16 et empreintes séparées par cible.

Les jobs vérifient les exécutables natifs, GPL activée et nonfree désactivé, encodeurs CPU H.264/H.265, AAC, PNG et ProRes. macOS vérifie en plus l’architecture et l’absence de dépendance de type Homebrew. Cette liste ne constitue pas un audit de sécurité ni de redistribution. Notices et provenance seules ne fournissent pas les sources correspondantes de tous les composants. Garder les paquets en recette, ne pas publier avant examen des obligations, fourniture des sources exactes nécessaires et validation réelle des systèmes cibles (dont signature/notarisation macOS selon diffusion).

Provisionnement complet vérifié sous Debian 13 x64. Windows et macOS natifs restent à vérifier chez GitHub ; ne pas assimiler Ubuntu CI à une recette Fedora GNOME/Sway.

### Apple Silicon : construction depuis les sources

Le binaire ARM64 précompilé est remplacé par une construction native de FFmpeg
8.0.1, x264 et x265 statiques. Les trois archives exactes et empreintes sont
dans `ARM_SOURCES`, et le journal expose les options. Il faut les outils
Apple, make, CMake et pkg-config (outils de compilation seulement, pas de
dépendance Homebrew au lancement). Cible macOS 13 minimum pour cette chaîne ;
les exigences des roues Qt peuvent être plus hautes. Le contrôle
`--enable-gpl` / absence de `--enable-nonfree`, otool et les encodeurs reste
inchangé. La version Intel conserve son binaire épinglé. La compilation et
la recette Apple Silicon doivent encore être confirmées sur un runner natif.
