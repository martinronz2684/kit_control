#!/bin/sh
# Prusa-Connect-Dateien vom USB-Stick holen (wie beim Prusa-Drucker: prusa_printer_settings.ini und connect.der).
# Läuft per sudo, weil nur root einhängen darf: Stick nur lesend einhängen, die zwei Dateien nach
# /var/lib/kitd/connect-usb kopieren, wieder aushängen. Prüfen und übernehmen macht kitd.
set -eu
DEST=/var/lib/kitd/connect-usb
MNT=/run/kit-usb
rm -rf "$DEST"; mkdir -p "$DEST" "$MNT"
found=0
for dev in $(lsblk -rpno NAME,TRAN,TYPE | awk '$2=="usb" && $3=="disk"{print $1}'); do
  for part in $(lsblk -rpno NAME "$dev"); do
    mountpoint -q "$MNT" && umount "$MNT"
    mount -o ro "$part" "$MNT" 2>/dev/null || continue
    for name in prusa_printer_settings.ini connect.der; do
      f=$(find "$MNT" -maxdepth 2 -type f -iname "$name" 2>/dev/null | head -n1)
      if [ -n "$f" ]; then cp "$f" "$DEST/$name"; found=1; fi
    done
    umount "$MNT"
    [ "$found" = 1 ] && break 2
  done
done
chown -R kit:kit "$DEST"
[ "$found" = 1 ] || { echo "Kein USB-Stick mit prusa_printer_settings.ini gefunden" >&2; exit 2; }
