package main

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/prusa3d/prusa-connect/sdk/connectorapi"
	"github.com/prusa3d/prusa-connect/sdk/manifest"
	"github.com/prusa3d/prusa-connect/sdk/wirerpc"
)

// Gleiche Werte wie kitctl/auth.sign in Python.
func TestSignMatchesKitd(t *testing.T) {
	k := []byte{0x00, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88, 0x99, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff}
	if got := sign(k, "GET", "/api/state", "1700000000", "aabbccddeeff00112233aabb", nil); got != "a5b235a7acaef0f9f9058dfe292355245bd1b19ec0e5c81af07a2677b3719cb4" {
		t.Fatalf("GET: %s", got)
	}
	if got := sign(k, "POST", "/api/cmd", "1700000000", "aabbccddeeff00112233aabb", []byte(`{"cmd":"abort_print"}`)); got != "19c9e50a37863c2cc25b930816eac53e29f238adaaae96b1dd0de0de9674ee06" {
		t.Fatalf("POST: %s", got)
	}
}

func TestManifestAndDialectAreValid(t *testing.T) {
	if err := connectorapi.ValidateDialect(dialect()); err != nil {
		t.Fatal(err)
	}
	m, err := moduleYAML()
	if err != nil {
		t.Fatal(err)
	}
	held, err := manifest.Parse("module.yaml", m, json.Unmarshal)
	if err != nil {
		t.Fatal(err)
	}
	if held.Name != name || held.Driver == nil || !strings.Contains(string(held.Driver.Dialect), `"SintratecKit"`) {
		t.Fatalf("manifest: %+v", held)
	}
	if len(artwork) == 0 || len(artwork) > connectorapi.MaxArtworkBytes {
		t.Fatalf("artwork %d bytes", len(artwork))
	}
}

func TestBadKeyIsRefused(t *testing.T) {
	for _, s := range []string{"", "abc", "id.xyz", "id.00"} {
		if _, err := build(json.RawMessage(`{"kit_key":"`+s+`"}`), wirerpc.Grants{}, nil); err == nil {
			t.Errorf("%q accepted", s)
		}
	}
}

// fakeKit prüft die Unterschrift wie kitd und spielt einen Druck.
type fakeKit struct {
	mu    sync.Mutex
	state map[string]any
	cmds  []string
}

func (f *fakeKit) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path == "/api/pair/hello" {
		json.NewEncoder(w).Encode(map[string]any{"device_id": "abcd1234", "time": float64(time.Now().Unix())})
		return
	}
	body, _ := io.ReadAll(r.Body)
	want := sign([]byte("0123456789abcdef"), r.Method, r.URL.Path, r.Header.Get("X-Kit-Time"), r.Header.Get("X-Kit-Nonce"), body)
	if r.Header.Get("X-Kit-Client") != "c1" || r.Header.Get("X-Kit-Sig") != want {
		w.WriteHeader(http.StatusUnauthorized)
		w.Write([]byte(`{"ok":false}`))
		return
	}
	f.mu.Lock()
	defer f.mu.Unlock()
	if r.Method == http.MethodPost {
		var c map[string]string
		json.Unmarshal(body, &c)
		f.cmds = append(f.cmds, c["cmd"])
		w.Write([]byte(`{"ok":true}`))
		return
	}
	json.NewEncoder(w).Encode(f.state)
}

func TestSessionReportsPrintAndStops(t *testing.T) {
	fk := &fakeKit{state: map[string]any{"state": 8, "printing": true, "percent": 40.0, "elapsed_s": 600.0,
		"layer": 20, "surface": 171.24, "target_surface_print": 172.0, "chamber": 150.0,
		"current_job": map[string]any{"id": "j1", "name": "teil.kit", "layer_mm": 0.1}}}
	srv := httptest.NewServer(fk)
	defer srv.Close()
	d, err := build(json.RawMessage(`{"kit_key":"c1.30313233343536373839616263646566"}`), wirerpc.Grants{}, nil)
	if err != nil {
		t.Fatal(err)
	}
	out := d.(*driver)
	sess, err := out.Connect(context.Background(), connectorapi.Endpoint{Address: strings.TrimPrefix(srv.URL, "http://")}, baseline())
	if err != nil {
		t.Fatal(err)
	}
	defer sess.Close()
	if id := sess.Identity(); id.Model != model || id.Serial != "KIT-abcd1234" {
		t.Fatalf("identity %+v", id)
	}
	got := map[string]string{}
	for len(sess.State()) > 0 {
		p := <-sess.State()
		got[p.Path] = string(p.Value)
	}
	for path, want := range map[string]string{"/state": `"PRINTING"`, "/job/progress": "40", "/temperature/bed": "171.2",
		"/temperature/bed_target": "172", "/job/time_remaining": "900", "/axis/z": "2", "/job/path": `"/kit/teil.kit"`} {
		if got[path] != want {
			t.Errorf("%s = %s, want %s", path, got[path], want)
		}
	}
	r, err := sess.Do(context.Background(), connectorapi.Command{Verb: verbStop})
	if err != nil || !r.OK || len(fk.cmds) != 1 || fk.cmds[0] != "stop_sintering" {
		t.Fatalf("stop: %+v %v %v", r, err, fk.cmds)
	}
}

func TestWrongKeyFailsConnect(t *testing.T) {
	srv := httptest.NewServer(&fakeKit{})
	defer srv.Close()
	d, _ := build(json.RawMessage(`{"kit_key":"c1.00000000000000000000000000000000"}`), wirerpc.Grants{}, nil)
	if _, err := d.(*driver).Connect(context.Background(), connectorapi.Endpoint{Address: srv.URL}, baseline()); err == nil ||
		!strings.Contains(err.Error(), "Schlüssel") {
		t.Fatalf("got %v", err)
	}
}
