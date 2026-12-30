# ExtraScreen — user manual

[Português](MANUAL.pt-BR.md) · **English** · [Español](MANUAL.es.md) · [简体中文](MANUAL.zh-CN.md)

**ExtraScreen** turns a phone or tablet into an **additional screen** for your Linux computer. It
works with the **official spacedesk apps** for Android and iPhone/iPad, and also with a modern
browser.

> ExtraScreen is an independent project, not affiliated with datronicsoft (the maker of
> spacedesk). The spacedesk app is used only as the viewer.

## 1. Requirements

* Ubuntu 24.04 (or a derivative) with GNOME, in a **Wayland** (default) or **X11** session.
* Computer and device on the **same network**, or an iPhone connected by cable with **Personal
  Hotspot** on, or an Android device connected by **USB cable** (no network needed).
* On the device: the **spacedesk** app (Google Play / App Store) or a browser.

## 2. Installation

Download `extrascreen_VERSION_all.deb` from the
[releases page](https://github.com/GleisonAF/extrascreen/releases/latest) and **double-click** it.
App Center opens; click **Install** and type your password. In the terminal, the equivalent is
`sudo apt install ./extrascreen_VERSION_all.deb`.

The installation leaves everything ready:

* if the firewall (ufw) is on, port 28252 is opened **for local networks only**;
* the component that creates the additional screen on X11 is authorized for the logged-in user.

To remove it: `sudo apt remove extrascreen`.

### Coming from TelaExtra

ExtraScreen was called TelaExtra up to version 0.2.0. Close TelaExtra and install the new package in
the terminal, in the folder of the file; it replaces the old one and keeps your settings:

```bash
sudo apt install ./extrascreen_*_all.deb
```

## 3. Use

1. Open **ExtraScreen** from the applications menu. The server **starts by itself**.
2. On the device, open the **spacedesk** app and tap the name of the computer. If it does not
   appear, tap **+** and enter one of the addresses shown in ExtraScreen (for example
   `192.168.0.10`).
3. The first time, the computer shows **"New device wants to use this screen"**: choose **Always
   allow**.

Closing the window **does not turn off** the server. To stop it, open ExtraScreen and click **Turn
off**.

### Android over the USB cable

The spacedesk app **has no "connect over cable" button**: the session opens by itself when the
computer presents itself to Android as a "spacedesk" accessory. ExtraScreen does that.

1. Keep ExtraScreen on and **Options → Connect Android over USB cable** enabled.
2. With the device **unlocked**, plug in the cable (a data cable, not a charge-only one).
3. Android asks whether to open **spacedesk** for the accessory: accept. The screen appears by
   itself.

If you left the app with the cable plugged in, just open spacedesk again. While this option is
on, the device does not show its files on the computer; turn it off to copy files.

### Without the spacedesk app (browser)

In the device browser, open `http://COMPUTER-ADDRESS:28252` (the address is on the Home tab) and
tap **Connect**. This mode is experimental.

### Language

ExtraScreen follows the system language. To choose another one, go to **Options → Language**. The
change is immediate.

## 4. Additional screen or mirror

In **Options → Screen → Mode**:

* **Automatic** — creates an additional screen when possible; otherwise, mirrors.
* **Extend** — the device becomes one more monitor, listed in *Settings → Displays*.
* **Mirror** — the device shows the same content as one of the computer's monitors.

| Session | How the screen is created | Requirements |
|---|---|---|
| Wayland (Ubuntu default) | GNOME's own virtual monitor | none |
| X11 ("Ubuntu on Xorg") | a free video output on the graphics card | a card with a free output |

### Switching from X11 to Wayland

On X11, if a physical monitor is connected to the same graphics card, creating the additional
screen can leave that monitor without signal; in this case ExtraScreen mirrors. On Wayland, GNOME
creates the virtual monitor in software.

1. Save your work and choose **Log Out** in the top-right menu.
2. On the login screen, click your name and, **before typing your password**, click the gear in
   the bottom-right corner.
3. Choose **Ubuntu** (Wayland). "Ubuntu on Xorg" is X11.
4. Type your password. The choice is remembered.

If the gear does not appear, Wayland is disabled on this computer.

## 5. Quality and performance

In **Options**, choose a profile or adjust manually:

* **Resolution**: *Automatic* uses the device resolution. A lower one saves network; a higher one
  gives more workspace, with smaller text.
* **Frames per second**: 60 is the smoothest; 30 saves battery and network.
* **Quality**: higher means a sharper image and more data.
* **Encoder**: "Graphics card" uses hardware acceleration (VA-API); "Processor" uses x264.

## 6. Touch, pen and keyboard

With **Use touch and keyboard from the device** on:

* tap = click; two quick taps = double click;
* touch and drag = drag;
* hold still for about 0.6 s = right click;
* two fingers = scroll;
* the keyboard of the spacedesk app types on the computer.

**Options → Device touch → Native touch** (Wayland only) sends real touches to GNOME, but the
cursor does not appear.

## 7. Security

* The server only accepts devices from **local networks** and the USB cable.
* Each new device must be **approved**. The list is in **Options → Allowed devices**.
* Video is **not encrypted**. Avoid public networks.

## 8. Firewall

The installation already opens the port if ufw is on. If you turn ufw on later, click **Options →
Open in firewall**, or run (adjust the network to yours):

```bash
sudo ufw allow from 192.168.0.0/24 to any port 28252 proto tcp
sudo ufw allow from 192.168.0.0/24 to any port 28252 proto udp
```

## 9. Start automatically

Turn on **Options → Start the server when you log in**.

## 10. Troubleshooting

| Problem | What to do |
|---|---|
| The computer does not appear in the app | Check that both are on the same network; guest networks often isolate devices. Open the port in the firewall. Add the IP manually in the app. |
| Android does not open the session over the cable | Unlock the screen and plug the cable in again. See the **USB cable (Android)** row on the Home tab. Turn off USB tethering. If `lsusb` does not list the device, the cable is charge-only. |
| The app screen stays black after allowing USB access | This is a fault in the app on the first request. Close spacedesk and open it again with the cable plugged in. |
| It connects and drops | See **Help → Recent messages**. Lower the resolution or the frame rate. |
| Delayed or stuttering image | Use 720p or 1080p, 30 frames per second, and 5 GHz Wi-Fi or the USB cable. Install the H.264 codecs if the notice appears. |
| Extended screen unavailable on X11 | The card has no free output: use the Wayland session or Mirror mode. |
| Port 28252 in use | Close the other ExtraScreen or server. The spacedesk app only uses this port. |

Useful commands:

```bash
extrascreen-server --self-test        # check dependencies
extrascreen-server --list-backends    # how the screen can be created in this session
journalctl --user -u extrascreen -f   # service log (in Portuguese)
```

## 11. Known limitations

* no audio;
* no password encryption;
* over the USB cable, Android does not transfer files at the same time;
* on X11, the extended screen needs a free video output.
