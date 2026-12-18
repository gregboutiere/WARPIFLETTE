<p align="center">
  <img src="readme-media/warpiflette.svg" width="410" alt="WARPIFLETTE">
</p>

<p align="center"><strong>Map it. Bake it. Play it.</strong></p>
<p align="center">
  <a href="https://github.com/gregboutiere/WARPIFLETTE/releases">Downloads</a> ·
  <a href="#install">Install</a> ·
  <a href="#brightsign-export-profiles">BrightSign presets</a> ·
  <a href="#keyboard-and-mouse">Shortcuts</a>
</p>

WARPIFLETTE is a desktop projection-mapping tool for exhibitions, installations, and audiovisual work. Align a video or still image on a projector, then render the calibrated image into an MP4 or PNG. The finished file plays without WARPIFLETTE. It is rendered from the source, not recorded from the preview.

![WARPIFLETTE screenshot: adjust a four-corner mapping on the calibration grid](readme-media/mapping.png)

*Align the four corners of the picture to the real surface. Then export the mapped result as a standalone video or image.*

## From a first grid to a finished file

1. **Map it.** Start with the demo grid or import a video or still. Adjust the Quad, Mesh Warp and masks on the canvas. Check the result in a clean full-screen projector view.
2. **Bake it.** Export the whole video, an In/Out range, a ten-second test from the playhead, or a full-resolution PNG. Export resolution is independent of canvas size and preserves its proportions.
3. **Play it.** Use the rendered file in your playback setup. Check it on the actual player and projector before an installation.

| Mapping | Calibration | Playback and export |
| --- | --- | --- |
| Four-corner Quad, Mesh Warp, polygon masks, snapping, point edits, undo/redo | Clean projector output, Blackout, eight built-in patterns, named identification grid, portable calibration JSON | Frame stepping and timecode, In/Out loop, H.264 / H.265 MP4, PNG, FFprobe report |
| Pan and zoom without changing the map | Reuse a calibration with a different video or still image | Custom output size, CPU encoding, optional hardware encoding after a local test |

## Downloads

**[Open the GitHub Releases page](https://github.com/gregboutiere/WARPIFLETTE/releases).** The first public release is pending. The table lists the planned packages, not downloadable builds. When a release is published, use its `SHA256SUMS.txt` to verify your archive. The portable packages include Python and FFmpeg.

## Install

Extract the full archive into a writable folder before launching. Do not run the app from inside the archive.

| Platform | Planned download | Launch from the extracted folder |
| --- | --- | --- |
| Windows 10/11 x64 | `WARPIFLETTE-Windows-x64.zip` | Double-click **Lancer WARPIFLETTE.cmd**. |
| Linux x64; Fedora GNOME or Sway is the target | `WARPIFLETTE-Linux-x64.tar.gz` | Run `./lancer-warpiflette` in a terminal. Give it a Wayland session for a native Fedora test. |
| macOS Intel | `WARPIFLETTE-macOS-Intel.zip` | Use the Intel archive, then **Lancer WARPIFLETTE.command**. |
| macOS Apple Silicon | `WARPIFLETTE-macOS-AppleSilicon.zip` | Use the Apple Silicon archive, then **Lancer WARPIFLETTE.command**. |

Windows, Linux and both Mac architectures have passed automated build and export checks. Windows 11 x64 and Debian 13 x64 have also passed local portable tests. Windows 10, Fedora GNOME/Sway and Mac desktop operation still need hands-on validation. macOS packages are not Developer ID signed or notarized; Gatekeeper may block them. Use a properly signed and notarized release for general distribution. For development builds, see [packaging/README.md](packaging/README.md).

## BrightSign export profiles

![WARPIFLETTE showing the BrightSign Full HD Safe preset and a synthetic colour-bars clip](readme-media/export.png)

| Preset | Resolution | Video | Audio |
| --- | --- | --- | --- |
| **BrightSign Full HD Safe** | 1920 × 1080 | MP4 · H.264 High · 20 Mb/s CBR target · 8-bit 4:2:0 | AAC-LC stereo · 48 kHz · 256 kb/s |
| **BrightSign UHD Safe** | 3840 × 2160 | MP4 · H.265/HEVC Main · 20 Mb/s CBR target · 8-bit 4:2:0 | AAC-LC stereo · 48 kHz · 256 kb/s |

The presets use CPU encoding when a new encode is needed and retain the source cadence when suitable. These are starting points, not a compatibility guarantee. Confirm playback, the intended refresh rate and audio on the specific BrightSign model and firmware. FFprobe verifies file properties, not how the file plays on a real installation.

## Keyboard and mouse

| Input | Action |
| --- | --- |
| `Space` | Play / pause |
| `M` | Mute / unmute preview audio |
| `L` / `Shift+L` | Loop the media / loop the In/Out range |
| `I` / `O` | Set In / Out at the playhead |
| `B` | Toggle projector Blackout without stopping playback |
| `Esc` | Close the projector window when it has focus |
| Arrow keys | Nudge the selected mapping point or surface |
| Mouse wheel | Zoom the editor around the pointer |
| Middle-button drag or `Space` + left drag | Pan the editor |
| Hold `Alt` while dragging a Quad corner | Temporarily bypass corner snapping |
| `Ctrl+Z` / `Ctrl+Y` / `Ctrl+S` | Undo / redo / save |

Use the previous/next frame buttons for precise stepping. The arrow keys stay reserved for mapping.

## Known limitations

- The current interface is in French. The application is designed around one source media item; V1 is not a multilayer editor or a live cue system.
- The renderer targets SDR. Convert HDR masters to SDR first. Variable-frame-rate sources use nominal timecode rather than a universal exact frame index.
- Hardware acceleration is optional **encoding only**. It does not accelerate the mapping preview. The engine can fall back to CPU if a validated hardware encode fails.
- Full-screen placement on Wayland depends on the compositor. Check the display that actually receives the picture, and check sound on the real output.
- Automated builds and technical file checks do not certify GPU drivers, external displays, audio monitoring or a physical BrightSign player.

## License and credits

Created by **GrG** / [gregboutiere](https://github.com/gregboutiere). The screenshots show the application with synthetic demo media; no private media is included.

**© 2026 Grégory Boutière / GregusLab.** WARPIFLETTE is free for personal and professional use, including paid work. The original code is not open source. The [WARPIFLETTE license](LICENSE) does not grant permission to redistribute the application or its original code. [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/), [FFmpeg](https://ffmpeg.org/), [OpenCV](https://opencv.org/), [NumPy](https://numpy.org/) and [Python](https://www.python.org/) are third-party projects under their respective licenses. See [CI dependency and redistribution notes](packaging/CI-DEPENDENCIES.md) for what must be verified before a public binary release.

[Build and release workflow](GITHUB-ACTIONS.md) · [Calibration format](CALIBRATIONS.md)
