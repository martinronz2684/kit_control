#!/bin/bash
# Kit Controller einrichten – auf frischem Raspberry Pi OS Lite (64-bit, Trixie) als root:
#   sudo ./install.sh
# Danach: sudo reboot
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "Bitte mit sudo starten: sudo ./install.sh"; exit 1; }
SRC="$(cd "$(dirname "$0")" && pwd)"
DST=/opt/kit-controller
BOOT=/boot/firmware
[ -f /etc/kit/kitd.env ] && . /etc/kit/kitd.env
ROTATION="${KIT_ROTATION:-90}"   # 90 oder 270, je nachdem wie das Display eingebaut ist

echo "== Pakete"
apt-get update
apt-get install -y --no-install-recommends \
  python3 python3-usb network-manager dnsmasq-base \
  plymouth plymouth-themes fonts-inter fonts-dejavu-core \
  qml-qt6 qml6-module-qtquick qml6-module-qtquick-window qml6-module-qtqml-workerscript
# Qt-Plattform für die direkte Ausgabe aufs Display (Paketname je nach Qt-Version)
for p in qt6-qpa-plugins libqt6opengl6 qml6-module-qtqml-models; do apt-get install -y --no-install-recommends "$p" || true; done

echo "== Benutzer kit"
id kit >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin kit
usermod -aG plugdev,video,render,input,systemd-journal kit

echo "== Programm nach $DST"
rm -rf "$DST"
mkdir -p "$DST"
# Vorige Oberfläche als Rückfallebene aufheben (kit-app.sh startet sie, falls die neue abstürzt)
# Nur eine Oberfläche sichern, die nachweislich gelaufen ist (kit-app.sh merkt sich ihren Fingerabdruck).
if [ -f "$DST/app/Main.qml" ] && [ -f /var/lib/kit-app/good ] && \
   [ "$(cat "$DST"/app/*.qml | sha256sum | cut -d' ' -f1)" = "$(cat /var/lib/kit-app/good)" ]; then
  rm -rf "$DST/app.prev"
  cp -a "$DST/app" "$DST/app.prev"
fi
cp -r "$SRC/kitctl" "$SRC/kitd" "$SRC/ui" "$SRC/app" "$SRC/branding" "$SRC/system" "$DST/"
chmod +x "$DST/system/kit-app.sh" "$DST/system/kit-pclink.sh"
mkdir -p /etc/kit
[ -f /etc/kit/pc-link ] || echo wlan > /etc/kit/pc-link
mkdir -p /etc/kit
[ -f /etc/kit/kitd.env ] || cat > /etc/kit/kitd.env <<EOF
# KIT_DEMO=1 simuliert einen Kit (Oberfläche ohne Hardware testen)
# KIT_MOVE_SIGN=-1 dreht die Fahrrichtung um, falls ▲/▼ vertauscht sind
KIT_ROTATION=$ROTATION
EOF

echo "== USB-Rechte für den Kit"
cp "$SRC/system/99-sintratec-kit.rules" /etc/udev/rules.d/
udevadm control --reload 2>/dev/null || true

echo "== WLAN aus der Oberfläche einrichten erlauben"
mkdir -p /etc/polkit-1/rules.d
cat > /etc/polkit-1/rules.d/50-kit-wifi.rules <<'RULE'
polkit.addRule(function (action, subject) {
  if (subject.user == "kit" && action.id.indexOf("org.freedesktop.NetworkManager.") == 0) {
    return polkit.Result.YES;
  }
});
RULE
raspi-config nonint do_wifi_country "${KIT_WIFI_COUNTRY:-DE}" 2>/dev/null || true
rfkill unblock wifi 2>/dev/null || true

echo "== Neustart/Ausschalten aus der Oberfläche erlauben"
cat > /etc/sudoers.d/kit-controller <<'EOF'
kit ALL=(root) NOPASSWD: /usr/bin/systemctl reboot, /usr/bin/systemctl poweroff, /usr/bin/systemctl start --no-block kit-update.service, /usr/local/sbin/kit-update --check, /opt/kit-controller/system/kit-pclink.sh wlan, /opt/kit-controller/system/kit-pclink.sh usb, /opt/kit-controller/system/kit-usb.sh
EOF
chmod 440 /etc/sudoers.d/kit-controller

echo "== Dienste"
systemctl disable --now kit-kiosk.service 2>/dev/null || true
rm -f /etc/systemd/system/kit-kiosk.service
cp "$SRC/system/kitd.service" "$SRC/system/kit-app.service" "$SRC/system/kit-update.service" "$SRC/system/kit-pclink.service" /etc/systemd/system/
systemctl daemon-reload 2>/dev/null || true
systemctl enable kitd.service kit-app.service kit-pclink.service
# ModemManager „probiert“ fremde USB-Geräte an und kann die Kit-Schnittstelle blockieren
if systemctl list-unit-files ModemManager.service >/dev/null 2>&1; then
  systemctl disable --now ModemManager.service 2>/dev/null || true
  systemctl mask ModemManager.service 2>/dev/null || true
fi
systemctl set-default multi-user.target
systemctl disable getty@tty1.service || true
systemctl disable NetworkManager-wait-online.service 2>/dev/null || true

echo "== Startbildschirm"
THEME=/usr/share/plymouth/themes/kit
mkdir -p "$THEME"
cp "$SRC/system/plymouth/"* "$THEME/"
if [ -f /etc/kit/logo.png ]; then cp /etc/kit/logo.png "$THEME/logo.png"; fi
plymouth-set-default-theme kit

echo "== config.txt (Display, kein Regenbogen)"
CFG="$BOOT/config.txt"
cp -n "$CFG" "$CFG.vor-kit" || true
grep -q '^# kit-controller' "$CFG" || cat >> "$CFG" <<'EOF'

# kit-controller
[all]
disable_splash=1
dtoverlay=vc4-kms-dsi-ili9881-5inch
EOF

# USB-C als Gerät (für "PC-Verbindung: USB"), auch bei bestehenden Installationen nachtragen
grep -q '^dtoverlay=dwc2' "$CFG" || printf '\n[all]\ndtoverlay=dwc2,dr_mode=peripheral\n' >> "$CFG"

echo "== cmdline.txt (stiller Boot)"
CMD="$BOOT/cmdline.txt"
cp -n "$CMD" "$CMD.vor-kit" || true
LINE="$(head -n1 "$CMD")"
# Displaydrehung für Startbildschirm und Konsole: der Kernel meldet sie als panel_orientation,
# Plymouth richtet sich danach. (rotate= wirkt nur auf die Textkonsole und wird hier entfernt.)
case "$ROTATION" in
  90)  ORIENT=right_side_up ;;
  270) ORIENT=left_side_up ;;
  180) ORIENT=upside_down ;;
  *)   ORIENT=normal ;;
esac
LINE="$(printf '%s\n' $LINE | grep -v '^video=DSI-' | tr '\n' ' ')"
LINE="${LINE% }"
for opt in quiet splash loglevel=0 logo.nologo vt.global_cursor_default=0 plymouth.ignore-serial-consoles \
           "video=DSI-1:panel_orientation=$ORIENT" "video=DSI-2:panel_orientation=$ORIENT"; do
  case " $LINE " in *" $opt "*) ;; *) LINE="$LINE $opt" ;; esac
done
LINE="${LINE//console=tty1/console=tty3}"
echo "$LINE" > "$CMD"

echo "== initramfs (für den Startbildschirm)"
update-initramfs -u || echo "Hinweis: initramfs nicht aktualisiert"

echo
echo "Fertig. Logo: weißes PNG mit transparentem Hintergrund nach /etc/kit/logo.png kopieren"
echo "und dieses Skript noch einmal starten. Jetzt: sudo reboot"
