<div align="center">

<img src="data/icons/br.extrascreen.ExtraScreen.svg" width="112" alt="Icono de ExtraScreen">

# ExtraScreen

**Usa un móvil o una tableta como segunda pantalla de tu Linux.**

[![Pruebas](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml/badge.svg)](https://github.com/GleisonAF/extrascreen/actions/workflows/ci.yml)
[![Versión](https://img.shields.io/github/v/release/GleisonAF/extrascreen?label=versi%C3%B3n)](https://github.com/GleisonAF/extrascreen/releases/latest)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-blue)](LICENSE)

[Português](README.md) · [English](README.en.md) · **Español** · [简体中文](README.zh-CN.md)

</div>

spacedesk convierte un dispositivo en monitor, pero su servidor está hecho para Windows.
ExtraScreen es un servidor independiente para Linux que funciona con las **apps oficiales de
spacedesk** para Android y iPhone/iPad.

> ExtraScreen se llamaba **TelaExtra** hasta la versión 0.2.0. Mira [cómo actualizar](docs/MANUAL.es.md#si-vienes-de-telaextra).

<div align="center">
<img src="docs/imagens/inicio-es.png" width="48%" alt="Pestaña Inicio, con el servidor encendido y una tableta conectada por cable USB">
<img src="docs/imagens/opcoes-es.png" width="48%" alt="Pestaña Opciones, con el idioma y los perfiles de imagen">
<br><sub>Interfaz real, con datos de ejemplo.</sub>
</div>

## Funciones

- **Extender o duplicar** el escritorio.
- **Wi-Fi o cable USB.** Android se conecta por cable sin red; el iPhone, con Compartir Internet.
- **El toque como ratón**: clic, arrastre, clic derecho y desplazamiento con dos dedos.
- **Vídeo H.264**, por hardware (VA-API) o software (x264), o JPEG.
- **Aprobación de cada dispositivo nuevo** y acceso limitado a redes locales.
- **Interfaz en español, inglés, chino simplificado y portugués.** Sigue el idioma del sistema y
  se puede cambiar en Opciones.

## Instalación

Requiere **Ubuntu 24.04** (o un derivado) con **GNOME**, en Wayland o X11.

1. Descarga el archivo `.deb` de la [última versión](https://github.com/GleisonAF/extrascreen/releases/latest).
2. Haz doble clic en él y elige **Instalar**, o usa la terminal en la carpeta del archivo:

   ```bash
   sudo apt install ./extrascreen_*_all.deb
   ```

3. Instala la app **spacedesk** en el dispositivo, desde Google Play o App Store.

## Cómo se usa

**Por Wi-Fi:** abre ExtraScreen, abre spacedesk en el dispositivo y toca el nombre del ordenador.

**Android por cable USB:** con ExtraScreen abierto y el dispositivo desbloqueado, conecta el
cable. Android pregunta si quieres abrir spacedesk; acepta. La app no tiene un botón para esto.

**iPhone por cable:** activa Compartir Internet, conecta el cable y toca el nombre del ordenador.

La primera vez, aprueba el dispositivo en el ordenador. El [manual](docs/MANUAL.es.md) explica
las opciones y la solución de problemas.

> [!NOTE]
> Mientras **Conectar Android por cable USB** esté activado, Android no muestra sus archivos en
> el ordenador. Desactívalo para copiar archivos.

## Compatibilidad

| Caso | Estado |
|---|---|
| Android por Wi-Fi y cable USB | Probado en un Galaxy Tab A9+, con vídeo JPEG |
| iPhone por Wi-Fi y cable | Probado, con H.264 y JPEG |
| Pantalla adicional en Wayland (GNOME) | Probado |
| Pantalla adicional en X11 | Probado; necesita una salida de vídeo libre en la tarjeta gráfica |
| Navegador, sin la app | Experimental |
| Otras distribuciones y entornos de escritorio | Sin probar |

**Limitaciones:** no hay audio y el vídeo **no está cifrado**, así que evita las redes públicas.

## Desarrollo

```bash
git clone https://github.com/GleisonAF/extrascreen.git
cd extrascreen
sudo scripts/install-deps.sh   # dependencias
scripts/run-dev.sh             # abre la interfaz sin instalar
scripts/test.sh                # pruebas
scripts/build-deb.sh           # genera el paquete en dist/
```

Los comentarios del código y los documentos técnicos
([arquitectura](docs/ARQUITETURA.md), [protocolo](docs/PROTOCOLO.md),
[compatibilidad](docs/RELATORIO-COMPATIBILIDADE.md), [rendimiento](docs/RELATORIO-DESEMPENHO.md),
[pruebas](docs/TESTES.md)) están en portugués. También puedes escribir issues y pull requests en
español.

Las traducciones aún no han sido revisadas por hablantes nativos. Se agradecen correcciones en
[`src/extrascreen/locale/`](src/extrascreen/locale/).

## Aviso

Proyecto personal e independiente, sin relación con datronicsoft ni con ninguna otra empresa o
institución. "spacedesk" es una marca de datronicsoft, citada solo para indicar compatibilidad.
El protocolo se estudió con fines de interoperabilidad, y este repositorio no contiene código,
binarios ni recursos de spacedesk.

## Licencia

[MIT](LICENSE) © 2026 [GleisonAF](https://github.com/GleisonAF)
