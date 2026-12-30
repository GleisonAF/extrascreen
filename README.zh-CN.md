<div align="center">

<img src="data/icons/br.extrascreen.ExtraScreen.svg" width="112" alt="ExtraScreen 图标">

# ExtraScreen

**将手机或平板用作 Linux 电脑的第二块屏幕。**

[![测试](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml/badge.svg)](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml)
[![版本](https://img.shields.io/github/v/release/GleisonAF/extrascreen?label=%E7%89%88%E6%9C%AC)](https://github.com/GleisonAF/extrascreen/releases/latest)
[![MIT 许可证](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-MIT-blue)](LICENSE)

[Português](README.md) · [English](README.en.md) · [Español](README.es.md) · **简体中文**

</div>

spacedesk 可以把设备变成显示器，但它的服务器是为 Windows 开发的。ExtraScreen 是一个独立的 Linux 服务器，可与 Android 和 iPhone/iPad 上的 **spacedesk 官方应用**配合使用。

> 在 0.2.0 及之前的版本中，ExtraScreen 名为 **TelaExtra**。请参阅[升级方法](docs/MANUAL.zh-CN.md#从-telaextra-升级)。

<div align="center">
<img src="docs/imagens/inicio-zh_CN.png" width="48%" alt="“主页”标签：服务器已开启，一台平板通过 USB 线连接">
<img src="docs/imagens/opcoes-zh_CN.png" width="48%" alt="“选项”标签：语言设置和画面配置">
<br><sub>真实界面，使用示例数据。</sub>
</div>

## 功能

- **扩展或镜像**桌面。
- **Wi-Fi 或 USB 线**。Android 通过数据线连接时无需网络；iPhone 使用个人热点。
- **触摸作为鼠标**：单击、拖动、右键单击和双指滚动。
- **H.264 视频**，支持硬件（VA-API）或软件（x264）编码，也可使用 JPEG。
- **每台新设备都需批准**，并且仅限本地网络访问。
- **界面支持简体中文、英语、西班牙语和葡萄牙语**。默认使用系统语言，可在“选项”中更改。

## 安装

需要使用 **GNOME** 的 **Ubuntu 24.04**（或其衍生版），支持 Wayland 或 X11。

1. 从[最新版本](https://github.com/GleisonAF/extrascreen/releases/latest)下载 `.deb` 文件。
2. 双击该文件并选择**安装**，或在文件所在文件夹中使用终端：

   ```bash
   sudo apt install ./extrascreen_*_all.deb
   ```

3. 在设备上通过 Google Play 或 App Store 安装 **spacedesk** 应用。

## 使用方法

**通过 Wi-Fi**：打开 ExtraScreen，在设备上打开 spacedesk，然后点按电脑名称。

**Android 通过 USB 线**：打开 ExtraScreen 并解锁设备，然后插上数据线。Android 会询问是否打开 spacedesk，请同意。应用中没有相应按钮。

**iPhone 通过数据线**：开启个人热点，插上数据线，然后点按电脑名称。

首次使用时，请在电脑上批准该设备。[使用手册](docs/MANUAL.zh-CN.md)介绍了各个选项和故障排除方法。

> [!NOTE]
> **通过 USB 线连接 Android** 开启期间，Android 不会在电脑上显示其文件。如需复制文件，请关闭此项。

## 兼容性

| 场景 | 状态 |
|---|---|
| Android，Wi-Fi 和 USB 线 | 已在 Galaxy Tab A9+ 上测试，使用 JPEG 视频 |
| iPhone，Wi-Fi 和数据线 | 已测试，使用 H.264 和 JPEG |
| Wayland（GNOME）上的额外屏幕 | 已测试 |
| X11 上的额外屏幕 | 已测试；显卡需要有空闲的视频输出 |
| 浏览器，无需应用 | 实验性 |
| 其他发行版和桌面环境 | 未测试 |

**限制**：不支持音频，而且视频**未加密**，请避免在公共网络中使用。

## 开发

```bash
git clone https://github.com/GleisonAF/extrascreen.git
cd extrascreen
sudo scripts/install-deps.sh   # 依赖项
scripts/run-dev.sh             # 不安装直接打开界面
scripts/test.sh                # 测试
scripts/build-deb.sh           # 在 dist/ 中生成软件包
```

代码注释和技术文档（[架构](docs/ARQUITETURA.md)、[协议](docs/PROTOCOLO.md)、[兼容性](docs/RELATORIO-COMPATIBILIDADE.md)、[性能](docs/RELATORIO-DESEMPENHO.md)、[测试](docs/TESTES.md)）均为葡萄牙语。欢迎使用中文或英语提交 issue 和 pull request。

翻译尚未经母语者审校，欢迎在 [`src/extrascreen/locale/`](src/extrascreen/locale/) 中提出修正。

## 声明

这是一个独立的个人项目，与 datronicsoft 及任何其他公司或机构无关。“spacedesk”是 datronicsoft 的商标，此处仅用于说明兼容性。对协议的研究仅出于互操作性目的，本仓库不包含 spacedesk 的任何代码、二进制文件或资源。

## 许可证

[MIT](LICENSE) © 2026 [GleisonAF](https://github.com/GleisonAF)
