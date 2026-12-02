package main

import (
	"bytes"
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"hash/crc32"
	"io"
	"net"
	"net/http"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/prusa3d/prusa-connect/sdk/connectorapi"
)

const (
	kitPort  = "8080"
	pollEach = 2 * time.Second
	callWait = 8 * time.Second
	refused  = "core.printer/COMMAND_REFUSED" // Weigerung mit Grund in MachineReason
	maxFails = 5                              // so viele Abfragen in Folge ohne Antwort, dann endet die Sitzung und Connect wählt neu
)

// key ist der Schlüssel aus Kit Control („Nummer.Schlüssel“, wie kitctl/auth.py unterschreibt).
type key struct {
	client string
	secret []byte
}

func parseKey(s string) (key, error) {
	cid, hx, ok := strings.Cut(strings.TrimSpace(s), ".")
	secret, err := hex.DecodeString(hx)
	if !ok || cid == "" || err != nil || len(secret) < 16 {
		return key{}, errors.New("kit_key hat nicht die Form Nummer.Schlüssel – in Kit Control neu erzeugen und einfügen")
	}
	return key{client: cid, secret: secret}, nil
}

// kit spricht HTTP mit kitd und unterschreibt jede Anfrage (siehe kitctl/auth.py).
type kit struct {
	base   string
	key    key
	client *http.Client
	offset time.Duration // Uhr des Pi minus eigene Uhr, aus /api/pair/hello
}

func baseURL(address string) (string, error) {
	a := strings.TrimSuffix(strings.TrimSpace(address), "/")
	a = strings.TrimPrefix(strings.TrimPrefix(a, "http://"), "https://")
	if a == "" || strings.ContainsAny(a, "/?#") {
		return "", fmt.Errorf("Adresse %q: nur IP oder Name des Kits, z. B. 10.0.0.50", address)
	}
	if _, _, err := net.SplitHostPort(a); err != nil {
		a = net.JoinHostPort(strings.Trim(a, "[]"), kitPort)
	}
	return "http://" + a, nil
}

func (k *kit) call(ctx context.Context, method, path string, body []byte, out any) (int, error) {
	ctx, cancel := context.WithTimeout(ctx, callWait)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, method, k.base+path, bytes.NewReader(body))
	if err != nil {
		return 0, err
	}
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	nonce := make([]byte, 12)
	_, _ = rand.Read(nonce)
	ts := strconv.FormatInt(time.Now().Add(k.offset).Unix(), 10)
	req.Header.Set("X-Kit-Client", k.key.client)
	req.Header.Set("X-Kit-Time", ts)
	req.Header.Set("X-Kit-Nonce", hex.EncodeToString(nonce))
	req.Header.Set("X-Kit-Sig", sign(k.key.secret, method, path, ts, hex.EncodeToString(nonce), body))
	resp, err := k.client.Do(req)
	if err != nil {
		return 0, err
	}
	defer resp.Body.Close()
	data, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil {
		return resp.StatusCode, err
	}
	if resp.StatusCode == http.StatusUnauthorized {
		return resp.StatusCode, errors.New("der Kit kennt den Schlüssel nicht – in Kit Control neu erzeugen und eintragen")
	}
	if out != nil && json.Unmarshal(data, out) != nil {
		return resp.StatusCode, fmt.Errorf("%s %s: keine JSON-Antwort (HTTP %d)", method, path, resp.StatusCode)
	}
	return resp.StatusCode, nil
}

// sign wie kitctl/auth.sign: HMAC-SHA256(Schlüssel, Methode\nPfad\nZeit\nEinmalnummer\nSHA-256(Rumpf)).
func sign(secret []byte, method, path, ts, nonce string, body []byte) string {
	bh := sha256.Sum256(body)
	mac := hmac.New(sha256.New, secret)
	fmt.Fprintf(mac, "%s\n%s\n%s\n%s\n%s", method, path, ts, nonce, hex.EncodeToString(bh[:]))
	return hex.EncodeToString(mac.Sum(nil))
}

// snapshot sind die Felder aus kitd /api/state, die Connect zeigt.
type snapshot struct {
	State               int      `json:"state"`
	Printing            bool     `json:"printing"`
	Percent             float64  `json:"percent"`
	ElapsedS            float64  `json:"elapsed_s"`
	Layer               int      `json:"layer"`
	Surface             *float64 `json:"surface"`
	TargetSurfacePrint  float64  `json:"target_surface_print"`
	TargetSurfaceWarmup float64  `json:"target_surface_warmup"`
	Chamber             *float64 `json:"chamber"`
	TargetChamberPrint  float64  `json:"target_chamber_print"`
	TargetChamberWarmup float64  `json:"target_chamber_warmup"`
	CurrentJob          *struct {
		ID      any     `json:"id"`
		Name    string  `json:"name"`
		LayerMM float64 `json:"layer_mm"`
	} `json:"current_job"`
}

// values sind die Pfade im Zustandsbaum von Connect (dieselben wie beim xBuddy, wo es sie gibt).
func (s snapshot) values() map[string]any {
	st, ok := kitStates[s.State]
	if !ok {
		st = stBusy
	}
	heating := s.State >= 4 && s.State <= 8
	v := map[string]any{"/state": st, "/temperature/bed": nil, "/temperature/bed_target": nil,
		"/temperature/chamber": nil, "/temperature/chamber_target": nil}
	if s.Surface != nil {
		v["/temperature/bed"] = round1(*s.Surface)
		v["/temperature/bed_target"] = target(heating, s.Printing, s.TargetSurfacePrint, s.TargetSurfaceWarmup)
	}
	if s.Chamber != nil {
		v["/temperature/chamber"] = round1(*s.Chamber)
		v["/temperature/chamber_target"] = target(heating, s.Printing, s.TargetChamberPrint, s.TargetChamberWarmup)
	}
	for _, p := range []string{connectorapi.JobIDPath, connectorapi.JobPathPath, connectorapi.JobProgressPath,
		connectorapi.JobTimePrintingPath, connectorapi.JobTimeRemainingPath, "/axis/z"} {
		v[p] = nil
	}
	if s.Printing && s.CurrentJob != nil && s.CurrentJob.Name != "" {
		v[connectorapi.JobIDPath] = strconv.FormatUint(uint64(crc32.ChecksumIEEE([]byte(fmt.Sprint(s.CurrentJob.ID)))&0x7fffffff), 10)
		v[connectorapi.JobPathPath] = "/kit/" + s.CurrentJob.Name
		v[connectorapi.JobProgressPath] = int(s.Percent)
		v[connectorapi.JobTimePrintingPath] = int(s.ElapsedS)
		if s.Percent > 0 && s.Percent < 100 && s.State == 8 {
			v[connectorapi.JobTimeRemainingPath] = int(s.ElapsedS * (100 - s.Percent) / s.Percent)
		}
		if s.Layer > 0 && s.CurrentJob.LayerMM > 0 {
			v["/axis/z"] = float64(int(float64(s.Layer)*s.CurrentJob.LayerMM*100+0.5)) / 100
		}
	}
	return v
}

func round1(f float64) float64 { return float64(int(f*10+0.5)) / 10 }

func target(heating, printing bool, print, warmup float64) float64 {
	switch {
	case !heating:
		return 0
	case printing:
		return print
	default:
		return warmup
	}
}

// driver: Connect wählt die Adresse des Kits; Schlüssel aus den Moduleinstellungen.
type driver struct {
	key key
}

func (d *driver) Baseline() connectorapi.Set { return baseline() }

func (d *driver) Connect(ctx context.Context, ep connectorapi.Endpoint, profile connectorapi.Set) (connectorapi.Session, error) {
	base, err := baseURL(ep.Address)
	if err != nil {
		return nil, err
	}
	k := &kit{base: base, key: d.key, client: &http.Client{}}
	var hello struct {
		DeviceID string  `json:"device_id"`
		Time     float64 `json:"time"`
	}
	t0 := time.Now()
	if _, err := k.call(ctx, http.MethodGet, "/api/pair/hello", nil, &hello); err != nil {
		return nil, fmt.Errorf("Kit unter %s nicht erreichbar: %w", base, err)
	}
	if hello.DeviceID == "" {
		return nil, fmt.Errorf("unter %s antwortet kein Kit Control", base)
	}
	mid := t0.Add(time.Since(t0) / 2)
	k.offset = time.Unix(0, int64(hello.Time*1e9)).Sub(mid)
	var snap snapshot
	if _, err := k.call(ctx, http.MethodGet, "/api/state", nil, &snap); err != nil {
		return nil, err
	}
	s := &session{
		kit: k, caps: baseline().Intersect(profile), patches: make(chan connectorapi.StatePatch, 64),
		done: make(chan struct{}), sent: map[string]string{},
		id: connectorapi.Identity{Vendor: vendor, Model: model, Firmware: connectorapi.NewFirmwareLabel("Kit Control"),
			Serial: "KIT-" + hello.DeviceID, UnitUID: hello.DeviceID},
	}
	s.push(snap)
	go s.poll()
	return s, nil
}

type session struct {
	kit     *kit
	id      connectorapi.Identity
	caps    connectorapi.Set
	patches chan connectorapi.StatePatch
	done    chan struct{}
	once    sync.Once
	mu      sync.Mutex
	sent    map[string]string // zuletzt gemeldete Werte, damit nur Änderungen rausgehen
	state   int
}

func (s *session) Identity() connectorapi.Identity          { return s.id }
func (s *session) Capabilities() (connectorapi.Set, uint64) { return s.caps.Clone(), 1 }
func (s *session) State() <-chan connectorapi.StatePatch    { return s.patches }
func (s *session) Close() error                             { s.once.Do(func() { close(s.done) }); return nil }

func (s *session) Do(ctx context.Context, cmd connectorapi.Command) (connectorapi.Result, error) {
	switch cmd.Verb {
	case verbState:
		var snap snapshot
		if _, err := s.kit.call(ctx, http.MethodGet, "/api/state", nil, &snap); err != nil {
			return connectorapi.Result{}, err
		}
		s.mu.Lock()
		clear(s.sent) // alles neu melden
		s.mu.Unlock()
		s.push(snap)
		return connectorapi.Result{OK: true}, nil
	case verbStop:
		s.mu.Lock()
		st := s.state
		s.mu.Unlock()
		name := map[int]string{6: "abort_print", 7: "abort_print", 8: "stop_sintering"}[st]
		if name == "" {
			return connectorapi.Result{OK: false, FaultCode: refused, MachineReason: "Der Kit druckt gerade nicht"}, nil
		}
		var r struct {
			OK    bool   `json:"ok"`
			Error string `json:"error"`
		}
		body, _ := json.Marshal(map[string]string{"cmd": name})
		if _, err := s.kit.call(ctx, http.MethodPost, "/api/cmd", body, &r); err != nil {
			return connectorapi.Result{}, err
		}
		if !r.OK {
			return connectorapi.Result{OK: false, FaultCode: refused, MachineReason: r.Error}, nil
		}
		return connectorapi.Result{OK: true}, nil
	}
	return connectorapi.Result{OK: false, FaultCode: refused, MachineReason: "Der Kit kann das nicht"}, nil
}

// push meldet geänderte Werte. Ist der Puffer voll, fällt der älteste Wert raus (Connect liest zu langsam).
func (s *session) push(snap snapshot) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.state = snap.State
	for path, val := range snap.values() {
		raw, _ := json.Marshal(val)
		if s.sent[path] == string(raw) {
			continue
		}
		if _, known := s.sent[path]; !known && val == nil {
			s.sent[path] = "null" // nie gemeldet und leer: nichts zu löschen
			continue
		}
		s.sent[path] = string(raw)
		p := connectorapi.StatePatch{Path: path, Value: raw}
		select {
		case s.patches <- p:
		default:
			select {
			case <-s.patches:
			default:
			}
			select {
			case s.patches <- p:
			default:
			}
		}
	}
}

func (s *session) poll() {
	defer close(s.patches)
	tick := time.NewTicker(pollEach)
	defer tick.Stop()
	fails := 0
	for {
		select {
		case <-s.done:
			return
		case <-tick.C:
		}
		var snap snapshot
		code, err := s.kit.call(context.Background(), http.MethodGet, "/api/state", nil, &snap)
		if err != nil || code != http.StatusOK {
			if fails++; fails >= maxFails || code == http.StatusUnauthorized {
				return
			}
			continue
		}
		fails = 0
		s.push(snap)
	}
}
