package main

import (
	_ "embed"
	"encoding/json"

	"github.com/prusa3d/prusa-connect/sdk/connectorapi"
)

const (
	name    = "sintratec-kit"
	version = "0.1.0"
	model   = "SintratecKit"
	vendor  = "Sintratec"
)

// Was Connect vom Kit will: Zustand lesen (send_state_info) und anhalten. Starten geht nur am Kit.
const (
	verbState = connectorapi.Capability("core.command.send_state_info")
	verbStop  = connectorapi.Capability("core.command.stop_print")
)

const (
	stIdle      connectorapi.StateName = "IDLE"
	stBusy      connectorapi.StateName = "BUSY"
	stPrinting  connectorapi.StateName = "PRINTING"
	stFinished  connectorapi.StateName = "FINISHED"
	stAttention connectorapi.StateName = "ATTENTION"
	stError     connectorapi.StateName = "ERROR"
)

// kitStates: Zustandsnummer des Kits (kitd /api/state "state") → Connect-Zustand.
// 3–5 Aufheizen/Vorheizen, 6–8 Druck (Übertragen, Aufheizen, Sintern), 9 Abkühlen.
var kitStates = map[int]connectorapi.StateName{
	1: stIdle, 2: stError, 3: stBusy, 4: stBusy, 5: stBusy, 6: stPrinting, 7: stPrinting, 8: stPrinting,
	9: stFinished, 10: stAttention, 11: stIdle, 200: stAttention,
}

//go:embed artwork.svg
var artwork []byte

func baseline() connectorapi.Set {
	return connectorapi.Set{verbState: {Flag: true}, verbStop: {Flag: true}}
}

func dialect() connectorapi.Dialect {
	read := []connectorapi.Capability{verbState}
	stop := []connectorapi.Capability{verbState, verbStop}
	var moves []connectorapi.Transition
	all := []connectorapi.StateName{stIdle, stBusy, stPrinting, stFinished, stAttention, stError}
	for _, from := range all { // der Kit wechselt von selbst; nur PRINTING → IDLE kommt auch vom Anhalten
		for _, to := range all {
			if from != to {
				moves = append(moves, connectorapi.Transition{From: from, To: to})
			}
		}
	}
	moves = append(moves, connectorapi.Transition{From: stPrinting, To: stIdle, Verb: verbStop})

	return connectorapi.Dialect{
		Brands: []string{vendor},
		Needs:  connectorapi.NeedsAddress,
		Models: []connectorapi.DeviceModel{{
			Model: model, DisplayName: "Sintratec Kit", Vendor: vendor,
			Artwork: connectorapi.Artwork{MediaType: "image/svg+xml", Bytes: artwork},
		}},
		States: connectorapi.StateSet{
			States: []connectorapi.DeviceState{
				{Name: stIdle, DisplayName: "Bereit", Accepts: read},
				{Name: stBusy, DisplayName: "Heizt auf", Accepts: read},
				{Name: stPrinting, DisplayName: "Druckt", Accepts: stop},
				{Name: stFinished, DisplayName: "Kühlt ab", Accepts: read},
				{Name: stAttention, DisplayName: "Braucht Aufmerksamkeit", Accepts: read},
				{Name: stError, DisplayName: "Fehler", Accepts: read},
			},
			Transitions: moves,
		},
	}
}

// moduleYAML ist module.yaml (JSON ist gültiges YAML). Der Build schreibt sie mit `-manifest`.
func moduleYAML() ([]byte, error) {
	return json.MarshalIndent(map[string]any{
		"name": name, "kind": "driver", "version": version, "license": "proprietary",
		"contract_major": 1,
		"title":          "Sintratec Kit",
		"summary":        "Zeigt einen Sintratec Kit mit Kit Control (Raspberry Pi) in Prusa Connect: Zustand, Fortschritt, Temperatur, Anhalten.",
		"codeowner":      "Rat3d",
		"require": map[string]string{
			"core-driver.state": "*", "core-driver.capabilities": "*", "core-driver.ended": "*",
		},
		"options": []map[string]any{{
			"key": "kit_key", "type": "secret", "required": true,
			"summary": "Schlüssel aus Kit Control am PC (Einstellungen → Prusa Connect → Schlüssel erzeugen), Form Nummer.Schlüssel.",
		}},
		"platforms": []string{"linux_amd64", "linux_arm64", "windows_amd64", "darwin_amd64", "darwin_arm64"},
		"driver":    map[string]any{"dialect": dialect(), "baseline": baseline()},
	}, "", "  ")
}
