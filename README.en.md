<div align="center">

<img src="data/icons/br.extrascreen.ExtraScreen.svg" width="112" alt="ExtraScreen icon">

# ExtraScreen

**Use a phone or tablet as a second screen for your Linux computer.**

[![Tests](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml/badge.svg)](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/GleisonAF/extrascreen?label=release)](https://github.com/GleisonAF/extrascreen/releases/latest)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Português](README.md) · **English** · [Español](README.es.md) · [简体中文](README.zh-CN.md)

</div>

spacedesk turns a device into a monitor, but its server is made for Windows. ExtraScreen is an
independent server for Linux that works with the **official spacedesk apps** for Android and
iPhone/iPad.

> ExtraScreen was called **TelaExtra** up to version 0.2.0. See [how to upgrade](docs/MANUAL.en.md#coming-from-telaextra).

<div align="center">
<img src="docs/imagens/inicio-en.png" width="48%" alt="Home tab, with the server on and a tablet connected over the USB cable">
<img src="docs/imagens/opcoes-en.png" width="48%" alt="Options tab, with the language setting and the image profiles">
<br><sub>Real interface, with sample data.</sub>
</div>

## Features

- **Extend or mirror** the desktop.
- **Wi-Fi or USB cable.** Android connects over the cable with no network; iPhone uses Personal
  Hotspot.
- **Touch as a mouse**: click, drag, right click and two-finger scrolling.
- **H.264 video**, by hardware (VA-API) or software (x264), or JPEG.
- **Approval of each new device**, with access restricted to local networks.
- **Interface in English, Spanish, Simplified Chinese and Portuguese.** It follows the system
  language and can be changed in Options.

## Installation

Requires **Ubuntu 24.04** (or a derivative) with **GNOME**, on Wayland or X11.

1. Download the `.deb` file from the [latest release](https://github.com/GleisonAF/extrascreen/releases/latest).
2. Double-click it and choose **Install**, or use the terminal in the folder of the file:

   ```bash
   sudo apt install ./extrascreen_*_all.deb
   ```

3. Install the **spacedesk** app on the device, from Google Play or the App Store.

## How to use

**Over Wi-Fi:** open ExtraScreen, open spacedesk on the device and tap the name of the computer.

**Android over the USB cable:** with ExtraScreen open and the device unlocked, plug in the cable.
Android asks whether to open spacedesk; accept. The app has no button for this.

**iPhone over the cable:** turn on Personal Hotspot, plug in the cable and tap the name of the
computer.

The first time, approve the device on the computer. The [manual](docs/MANUAL.en.md) covers the
options and troubleshooting.

> [!NOTE]
> While **Connect Android over USB cable** is on, Android does not show its files on the
> computer. Turn it off to copy files.

## Compatibility

| Scenario | Status |
|---|---|
| Android over Wi-Fi and USB cable | Tested on a Galaxy Tab A9+, with JPEG video |
| iPhone over Wi-Fi and cable | Tested, with H.264 and JPEG |
| Additional screen on Wayland (GNOME) | Tested |
| Additional screen on X11 | Tested; needs a free video output on the graphics card |
| Browser, without the app | Experimental |
| Other distributions and desktop environments | Not tested |

**Limitations:** there is no audio, and video is **not encrypted**, so avoid public networks.

## Development

```bash
git clone https://github.com/GleisonAF/extrascreen.git
cd extrascreen
sudo scripts/install-deps.sh   # dependencies
scripts/run-dev.sh             # open the interface without installing
scripts/test.sh                # tests
scripts/build-deb.sh           # build the package in dist/
```

The code comments and the technical documents
([architecture](docs/ARQUITETURA.md), [protocol](docs/PROTOCOLO.md),
[compatibility](docs/RELATORIO-COMPATIBILIDADE.md), [performance](docs/RELATORIO-DESEMPENHO.md),
[tests](docs/TESTES.md)) are in Portuguese. Issues and pull requests in English are welcome.

The translations have not been reviewed by native speakers yet. Corrections are welcome in
[`src/extrascreen/locale/`](src/extrascreen/locale/).

## Disclaimer

A personal, independent project, not affiliated with datronicsoft or any other company or
institution. "spacedesk" is a trademark of datronicsoft, mentioned only to describe
compatibility. The protocol was studied for interoperability, and this repository contains no
spacedesk code, binaries or assets.

## License

[MIT](LICENSE) © 2026 [GleisonAF](https://github.com/GleisonAF)
