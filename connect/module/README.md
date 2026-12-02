# Sintratec Kit für Prusa Connect Local

Treiber-Modul: Connect Local zeigt den Kit als Gerät **Sintratec Kit** (mit Bild), mit Zustand,
Fortschritt, Temperaturen und **Anhalten**. Starten geht nur am Kit.

Connect wählt sich beim Kit Control auf dem Pi ein (HTTP, Port 8080) und unterschreibt jede Anfrage mit
einem eigenen Schlüssel. Der Schlüssel darf nur den Zustand lesen und anhalten.

## Installieren

1. Das Archiv `sintratec-kit-<Version>.tar.gz` aus den GitHub-Releases (`connect-modul-v…`) holen.
2. Auf dem Rechner mit Connect Local:
   `prusa-connect module add github.com/martinronz2684/sintratec-kit@0.1.0 -from sintratec-kit-0.1.0.tar.gz -approve`
   (oder den entpackten Ordner unter `core.modules_local` eintragen und auf der Seite *Extensions* installieren).
3. Kit Control am PC → Einstellungen → Prusa Connect → **Schlüssel erzeugen** → kopieren.
4. In Connect beim Modul unter *Settings* den Schlüssel bei **Kit key** einfügen.
5. Drucker hinzufügen → Sintratec Kit → Adresse des Pi (z. B. `10.0.0.50`, Port 8080 ist Standard).

Ein neuer Schlüssel ersetzt den alten. Entfernen am Kit unter *Geräte* („Prusa Connect“).
„Anhalten“ aus Connect geht nur, wenn am Kit „Bedienung vom PC“ eingeschaltet ist.

## Bauen

GitHub Actions (`connect-module.yml`) baut für Linux, Windows und macOS. Lokal: prusa3d/prusa-connect nach
`.core` klonen, Go 1.26.11, dann `go test ./...` und `go run . -manifest > module.yaml`.
