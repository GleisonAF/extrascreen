#!/bin/bash
# Instala as dependências de execução e de desenvolvimento (Ubuntu 24.04).
# Uso: sudo scripts/install-deps.sh
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
    echo "execute com sudo: sudo $0" >&2
    exit 1
fi
apt-get update
apt-get install -y --no-install-recommends \
    python3 python3-gi gir1.2-glib-2.0 gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-graphene-1.0 \
    gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-ugly gstreamer1.0-plugins-bad gstreamer1.0-pipewire gstreamer1.0-vaapi \
    x11-xserver-utils xcvt libxtst6 pkexec iproute2 ufw \
    python3-pytest rsync dpkg-dev desktop-file-utils
echo "dependências instaladas"
