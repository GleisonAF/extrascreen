# TelaExtra

**Use a phone or tablet as a second screen for your Linux computer.** ([Português](README.md))

TelaExtra is an independent Linux server that works with the **official spacedesk apps** for
Android and iPhone/iPad. The interface and the full documentation are in Brazilian Portuguese.

## Features

- Extend or mirror the desktop, on GNOME Wayland or X11.
- Wi-Fi or USB cable. Android connects over the cable with no network (Android Open
  Accessory); iPhone uses Personal Hotspot.
- Touch works as a mouse: click, drag, right click and two-finger scrolling.
- H.264 (VA-API or x264) or JPEG video.
- Every new device must be approved; only local networks are accepted.

## Install

Requires Ubuntu 24.04 (or a derivative) with GNOME. Download the `.deb` from the
[latest release](https://github.com/GleisonAF/telaextra/releases/latest), then run:

```bash
sudo apt install ./telaextra_*_all.deb
```

Open TelaExtra, open the spacedesk app on the device and tap your computer's name. For Android
over USB, unlock the device, plug in the cable and accept the prompt to open spacedesk.

## Status

Tested with a Galaxy Tab A9+ (JPEG video) and an iPhone (H.264 and JPEG) on Ubuntu 24.04. There
is no audio, and video is **not encrypted**, so avoid public networks. On X11, extending needs
a free video output. Issues in English are welcome.

## Disclaimer

A personal, independent project, not affiliated with datronicsoft or any other company or
institution. "spacedesk" is a trademark of datronicsoft, mentioned only to describe
compatibility. The protocol was studied for interoperability, and this repository contains no
spacedesk code, binaries or assets.

[MIT](LICENSE) © 2026 [GleisonAF](https://github.com/GleisonAF)
