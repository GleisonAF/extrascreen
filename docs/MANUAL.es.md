# ExtraScreen — manual de usuario

[Português](MANUAL.pt-BR.md) · [English](MANUAL.en.md) · **Español** · [简体中文](MANUAL.zh-CN.md)

**ExtraScreen** convierte un móvil o una tableta en una **pantalla adicional** para tu ordenador
Linux. Funciona con las **apps oficiales de spacedesk** para Android y iPhone/iPad, y también con
un navegador moderno.

> ExtraScreen es un proyecto independiente, sin relación con datronicsoft (fabricante de
> spacedesk). La app spacedesk se usa solo como visor.

## 1. Requisitos

* Ubuntu 24.04 (o un derivado) con GNOME, en una sesión **Wayland** (predeterminada) o **X11**.
* Ordenador y dispositivo en la **misma red**, o un iPhone conectado por cable con **Compartir
  Internet** activado, o un Android conectado por **cable USB** (sin red).
* En el dispositivo: la app **spacedesk** (Google Play / App Store) o un navegador.

## 2. Instalación

Descarga `extrascreen_VERSIÓN_all.deb` de la
[página de versiones](https://github.com/GleisonAF/extrascreen/releases/latest) y haz **doble clic**
en él. Se abre el Centro de aplicaciones; haz clic en **Instalar** y escribe tu contraseña. En la
terminal, el equivalente es `sudo apt install ./extrascreen_VERSIÓN_all.deb`.

La instalación lo deja todo listo:

* si el cortafuegos (ufw) está activado, el puerto 28252 se abre **solo para redes locales**;
* el componente que crea la pantalla adicional en X11 queda autorizado para el usuario de la
  sesión.

Para desinstalarlo: `sudo apt remove extrascreen`.

### Si vienes de TelaExtra

ExtraScreen se llamaba TelaExtra hasta la versión 0.2.0. Cierra TelaExtra e instala el paquete nuevo
en la terminal, en la carpeta del archivo; sustituye al anterior y conserva tu configuración:

```bash
sudo apt install ./extrascreen_*_all.deb
```

## 3. Uso

1. Abre **ExtraScreen** desde el menú de aplicaciones. El servidor **se enciende solo**.
2. En el dispositivo, abre la app **spacedesk** y toca el nombre del ordenador. Si no aparece,
   toca **+** y escribe una de las direcciones que muestra ExtraScreen (por ejemplo,
   `192.168.0.10`).
3. La primera vez, el ordenador muestra **"Un dispositivo nuevo quiere usar esta pantalla"**:
   elige **Permitir siempre**.

Cerrar la ventana **no apaga** el servidor. Para apagarlo, abre ExtraScreen y haz clic en
**Apagar**.

### Android por cable USB

La app spacedesk **no tiene un botón "conectar por cable"**: la sesión se abre sola cuando el
ordenador se presenta a Android como un accesorio "spacedesk". ExtraScreen se encarga de eso.

1. Deja ExtraScreen encendido y la opción **Opciones → Conectar Android por cable USB** activada.
2. Con el dispositivo **desbloqueado**, conecta el cable (de datos, no solo de carga).
3. Android pregunta si quieres abrir **spacedesk** para el accesorio: acepta. La pantalla aparece
   sola.

Si saliste de la app con el cable conectado, basta con abrir spacedesk de nuevo. Mientras esta
opción esté activada, el dispositivo no muestra sus archivos en el ordenador; desactívala para
copiar archivos.

### Sin la app spacedesk (navegador)

En el navegador del dispositivo, abre `http://DIRECCIÓN-DEL-ORDENADOR:28252` (la dirección está en
la pestaña Inicio) y toca **Conectar**. Este modo es experimental.

### Idioma

ExtraScreen sigue el idioma del sistema. Para elegir otro, ve a **Opciones → Idioma**. El cambio es
inmediato.

## 4. Pantalla adicional o duplicada

En **Opciones → Pantalla → Modo**:

* **Automático** — crea una pantalla adicional cuando es posible; si no, duplica.
* **Extender** — el dispositivo es un monitor más, visible en *Configuración → Pantallas*.
* **Duplicar** — el dispositivo muestra el mismo contenido que un monitor del ordenador.

| Sesión | Cómo se crea la pantalla | Requisitos |
|---|---|---|
| Wayland (predeterminada en Ubuntu) | monitor virtual del propio GNOME | ninguno |
| X11 ("Ubuntu en Xorg") | una salida de vídeo libre de la tarjeta gráfica | tarjeta con una salida libre |

### Cambiar de X11 a Wayland

En X11, si hay un monitor físico conectado a la misma tarjeta gráfica, crear la pantalla adicional
puede dejarlo sin señal; en ese caso ExtraScreen duplica. En Wayland, GNOME crea el monitor virtual
por software.

1. Guarda tu trabajo y elige **Cerrar sesión** en el menú superior derecho.
2. En la pantalla de inicio de sesión, haz clic en tu nombre y, **antes de escribir la
   contraseña**, haz clic en el engranaje de la esquina inferior derecha.
3. Elige **Ubuntu** (Wayland). "Ubuntu en Xorg" es X11.
4. Escribe la contraseña. La elección queda guardada.

Si no aparece el engranaje, Wayland está desactivado en este ordenador.

## 5. Calidad y rendimiento

En **Opciones**, elige un perfil o ajusta los valores a mano:

* **Resolución**: *Automática* usa la del dispositivo. Una menor ahorra red; una mayor da más área
  de trabajo, con letra más pequeña.
* **Fotogramas por segundo**: 60 es lo más fluido; 30 ahorra batería y red.
* **Calidad**: más alta significa una imagen más nítida y más datos.
* **Codificador**: "Tarjeta gráfica" usa aceleración por hardware (VA-API); "Procesador" usa x264.

## 6. Toque, lápiz y teclado

Con **Usar el toque y el teclado del dispositivo** activado:

* tocar = clic; dos toques rápidos = doble clic;
* tocar y arrastrar = arrastrar;
* mantener pulsado unos 0,6 s = clic derecho;
* dos dedos = desplazarse;
* el teclado de la app spacedesk escribe en el ordenador.

**Opciones → Toque del dispositivo → Toque nativo** (solo en Wayland) envía toques reales a GNOME,
pero el cursor no aparece.

## 7. Seguridad

* El servidor solo acepta dispositivos de **redes locales** y del cable USB.
* Cada dispositivo nuevo debe ser **aprobado**. La lista está en **Opciones → Dispositivos
  permitidos**.
* El vídeo **no está cifrado**. Evita las redes públicas.

## 8. Cortafuegos

La instalación ya abre el puerto si ufw está activado. Si lo activas después, haz clic en
**Opciones → Abrir en el cortafuegos**, o ejecuta (ajusta la red a la tuya):

```bash
sudo ufw allow from 192.168.0.0/24 to any port 28252 proto tcp
sudo ufw allow from 192.168.0.0/24 to any port 28252 proto udp
```

## 9. Inicio automático

Activa **Opciones → Encender el servidor al iniciar sesión**.

## 10. Solución de problemas

| Problema | Qué hacer |
|---|---|
| El ordenador no aparece en la app | Comprueba que ambos estén en la misma red; las de invitados suelen aislar los dispositivos. Abre el puerto en el cortafuegos. Añade la IP a mano en la app. |
| Android no abre la sesión por cable | Desbloquea la pantalla y vuelve a conectar el cable. Mira la fila **Cable USB (Android)** en la pestaña Inicio. Desactiva el anclaje de red por USB. Si `lsusb` no muestra el dispositivo, el cable es solo de carga. |
| La pantalla de la app se queda en negro después de permitir el acceso USB | Es un fallo de la app en la primera petición. Cierra spacedesk y ábrela de nuevo con el cable conectado. |
| Se conecta y se cae | Mira **Ayuda → Mensajes recientes**. Baja la resolución o los fotogramas. |
| Imagen con retraso o entrecortada | Usa 720p o 1080p, 30 fotogramas por segundo y Wi-Fi de 5 GHz o cable USB. Instala los códecs H.264 si aparece el aviso. |
| Pantalla extendida no disponible en X11 | La tarjeta no tiene una salida libre: usa la sesión Wayland o el modo Duplicar. |
| Puerto 28252 en uso | Cierra el otro ExtraScreen o servidor. La app spacedesk solo usa este puerto. |

Comandos útiles:

```bash
extrascreen-server --self-test        # comprueba las dependencias
extrascreen-server --list-backends    # cómo se puede crear la pantalla en esta sesión
journalctl --user -u extrascreen -f   # registro del servicio (en portugués)
```

## 11. Limitaciones conocidas

* sin audio;
* sin cifrado por contraseña;
* por cable USB, Android no transfiere archivos al mismo tiempo;
* en X11, la pantalla extendida necesita una salida de vídeo libre.
