#!/bin/bash
# Gera dist/telaextra_<versão>_all.deb a partir do código-fonte.
# Uso: scripts/build-deb.sh   (não precisa de root)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '$ROOT/src'); import telaextra; print(telaextra.__version__)")"
STAGE="$ROOT/build/deb/telaextra_${VERSION}_all"
OUT="$ROOT/dist/telaextra_${VERSION}_all.deb"

rm -rf "$STAGE"
install -d "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/libexec/telaextra" \
    "$STAGE/usr/lib/python3/dist-packages" "$STAGE/usr/share/applications" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps" "$STAGE/usr/share/icons/hicolor/symbolic/apps" \
    "$STAGE/usr/lib/systemd/user" \
    "$STAGE/usr/share/dbus-1/services" "$STAGE/usr/share/polkit-1/actions" \
    "$STAGE/usr/share/doc/telaextra" "$STAGE/usr/lib/udev/rules.d"

# código Python (sem caches nem utilitários de depuração)
rsync -a --exclude '__pycache__' --exclude '*.pyc' "$ROOT/src/telaextra" "$STAGE/usr/lib/python3/dist-packages/"

cat > "$STAGE/usr/bin/telaextra" <<'PY'
#!/usr/bin/python3
import sys
from telaextra.gui.app import main
sys.exit(main())
PY
cat > "$STAGE/usr/bin/telaextra-server" <<'PY'
#!/usr/bin/python3
import sys
from telaextra.cli import main
sys.exit(main())
PY
chmod 755 "$STAGE/usr/bin/telaextra" "$STAGE/usr/bin/telaextra-server"
install -m 755 "$ROOT/helper/vdisplay-helper" "$STAGE/usr/libexec/telaextra/vdisplay-helper"
install -m 755 "$ROOT/helper/install-codecs" "$STAGE/usr/libexec/telaextra/install-codecs"
install -m 755 "$ROOT/helper/install-update" "$STAGE/usr/libexec/telaextra/install-update"
install -m 644 "$ROOT/data/br.telaextra.TelaExtra.desktop" "$STAGE/usr/share/applications/"
install -m 644 "$ROOT/data/icons/br.telaextra.TelaExtra.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/"
install -m 644 "$ROOT/data/icons/symbolic/"*.svg "$STAGE/usr/share/icons/hicolor/symbolic/apps/"
install -m 644 "$ROOT/data/telaextra.service" "$STAGE/usr/lib/systemd/user/"
install -m 644 "$ROOT/data/br.telaextra.Server1.service" "$STAGE/usr/share/dbus-1/services/"
install -m 644 "$ROOT/data/70-telaextra-usb.rules" "$STAGE/usr/lib/udev/rules.d/"
install -m 644 "$ROOT/data/br.telaextra.helper.policy" "$STAGE/usr/share/polkit-1/actions/"
for f in MANUAL.pt-BR.md MANUAL.en.md MANUAL.es.md MANUAL.zh-CN.md RELATORIO-COMPATIBILIDADE.md RELATORIO-DESEMPENHO.md PROTOCOLO.md; do
    [ -f "$ROOT/docs/$f" ] && install -m 644 "$ROOT/docs/$f" "$STAGE/usr/share/doc/telaextra/"
done
install -m 644 "$ROOT/packaging/deb/copyright" "$STAGE/usr/share/doc/telaextra/copyright"

SIZE=$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" "$ROOT/packaging/deb/control.in" > "$STAGE/DEBIAN/control"
install -m 755 "$ROOT/packaging/deb/postinst" "$ROOT/packaging/deb/prerm" "$ROOT/packaging/deb/postrm" "$STAGE/DEBIAN/"
(cd "$STAGE" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)

mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group -Zxz --build "$STAGE" "$OUT" >/dev/null
echo "pacote gerado: $OUT"
dpkg-deb --info "$OUT" | sed -n '1,12p'
