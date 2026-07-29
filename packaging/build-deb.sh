#!/usr/bin/env bash
# Builds clipboard-history_<version>_all.deb using only dpkg-deb, so the
# package can be produced without build-essential/debhelper or root.
set -euo pipefail

VERSION="${VERSION:-1.0.0}"
ARCH="all"
PKG="clipboard-history"
APP_ID="io.github.ahadd3v_sys.ClipboardHistory"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
OUT="$ROOT/dist"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

echo "==> Staging $PKG $VERSION"

# The Python package goes to dist-packages so it is importable with no
# sys.path manipulation from the launcher.
install -d "$STAGE/usr/lib/python3/dist-packages/clipboard_manager"
install -m644 "$ROOT"/clipboard_manager/*.py \
    "$STAGE/usr/lib/python3/dist-packages/clipboard_manager/"

install -d "$STAGE/usr/bin"
cat > "$STAGE/usr/bin/clipboard-history" <<'EOF'
#!/usr/bin/env python3
import sys
from clipboard_manager.cli import main
sys.exit(main() or 0)
EOF
chmod 755 "$STAGE/usr/bin/clipboard-history"

install -Dm644 "$ROOT/data/$APP_ID.desktop"      "$STAGE/usr/share/applications/$APP_ID.desktop"
install -Dm644 "$ROOT/data/$APP_ID.metainfo.xml" "$STAGE/usr/share/metainfo/$APP_ID.metainfo.xml"
install -Dm644 "$ROOT/data/icons/hicolor/scalable/apps/$APP_ID.svg" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg"
install -Dm644 "$HERE/clipboard-history.service" \
    "$STAGE/usr/lib/systemd/user/clipboard-manager.service"
install -Dm644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/$PKG/copyright"

INSTALLED_KB="$(du -ks "$STAGE" | cut -f1)"

install -d "$STAGE/DEBIAN"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Depends: python3, python3-gi, gir1.2-gtk-3.0, gir1.2-keybinder-3.0, xdotool
Installed-Size: $INSTALLED_KB
Maintainer: ahad <ahad.d3v@gmail.com>
Homepage: https://github.com/ahadd3v-sys/clipboard-history
Description: Windows-style clipboard history
 A clipboard manager that brings the Windows Win+V experience to Linux.
 A background daemon records everything you copy, and a global hotkey
 opens a searchable popup; picking an entry pastes it straight into
 whatever window you were working in.
 .
 Supports pinning entries, copied images with thumbnails, and skips
 content that password managers mark as secret. Requires an X11 session.
EOF

# systemctl --global enable puts the symlink in /etc/systemd/user, so the
# service starts for every user on next login without per-user setup.
cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    systemctl --global enable clipboard-manager.service >/dev/null 2>&1 || true
    update-desktop-database -q /usr/share/applications 2>/dev/null || true
    gtk-update-icon-cache -fq /usr/share/icons/hicolor 2>/dev/null || true
    echo "clipboard-history: log out and back in to start the daemon, or run:"
    echo "  systemctl --user start clipboard-manager.service"
fi
exit 0
EOF

cat > "$STAGE/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ]; then
    systemctl --global disable clipboard-manager.service >/dev/null 2>&1 || true
fi
exit 0
EOF

cat > "$STAGE/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "purge" ] || [ "$1" = "remove" ]; then
    update-desktop-database -q /usr/share/applications 2>/dev/null || true
    gtk-update-icon-cache -fq /usr/share/icons/hicolor 2>/dev/null || true
fi
exit 0
EOF

chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/prerm" "$STAGE/DEBIAN/postrm"

mkdir -p "$OUT"
DEB="$OUT/${PKG}_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$DEB" >/dev/null
echo "==> Built $DEB"
dpkg-deb --info "$DEB" | sed 's/^/    /'
