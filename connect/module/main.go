// Command sintratec-kit ist ein Treiber-Modul für Prusa Connect Local: es zeigt einen Sintratec Kit
// mit Kit Control als Gerät „Sintratec Kit“ (mit Bild), mit Zustand, Fortschritt und Anhalten.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log/slog"
	"os"
	"os/signal"

	"github.com/prusa3d/prusa-connect/sdk/connectorapi"
	"github.com/prusa3d/prusa-connect/sdk/driverwire"
	"github.com/prusa3d/prusa-connect/sdk/wirerpc"
)

func build(settings json.RawMessage, _ wirerpc.Grants, _ *slog.Logger) (connectorapi.Driver, error) {
	var cfg struct {
		KitKey string `json:"kit_key"`
	}
	if len(settings) > 0 {
		if err := json.Unmarshal(settings, &cfg); err != nil {
			return nil, fmt.Errorf("Einstellungen nicht lesbar: %w", err)
		}
	}
	k, err := parseKey(cfg.KitKey)
	if err != nil {
		return nil, err
	}
	return &driver{key: k}, nil
}

func main() {
	if len(os.Args) > 1 && os.Args[1] == "-manifest" { // für den Build: module.yaml ausgeben
		m, err := moduleYAML()
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		os.Stdout.Write(append(m, '\n'))
		return
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	if err := driverwire.Run(ctx, driverwire.Options{Name: name, Version: version, Build: build}); err != nil {
		fmt.Fprintf(os.Stderr, "%s: %v\n", name, err)
		os.Exit(1)
	}
}
