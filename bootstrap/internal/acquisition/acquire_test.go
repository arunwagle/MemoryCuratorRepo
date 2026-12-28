package acquisition

import (
	"archive/zip"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

type fixture struct {
	c     Controller
	q     Request
	a     authority
	m     Manifest
	files map[string][]byte
}

func directory(t *testing.T) *os.Root {
	dir := t.TempDir()
	must(t, os.Chmod(dir, 0700))
	d, e := os.OpenRoot(dir)
	must(t, e)
	t.Cleanup(func() { d.Close() })
	return d
}

func archive(t *testing.T, name string, mode os.FileMode) []byte {
	var buf bytes.Buffer
	z := zip.NewWriter(&buf)
	h := &zip.FileHeader{Name: name}
	h.SetMode(mode)
	w, e := z.CreateHeader(h)
	must(t, e)
	_, e = w.Write([]byte("fixture"))
	must(t, e)
	must(t, z.Close())
	return buf.Bytes()
}

func setup(t *testing.T) *fixture {
	a := keys(t)
	c := Compatibility{"macos-arm64", digest([]byte("lock")), "14", "0.1.0", "3.12", "17", "vector", "server", "sdk", "sql", "temporal", "visibility", "worker", "workflow", "reader"}
	x := &fixture{a: a, c: Controller{policy{root: a.root(t, 1), build: "fixture", release: 2, compat: c}}, q: Request{Cache: directory(t), Kit: directory(t)}}
	x.m = Manifest{Schema: 2, Release: 2, MinimumSafe: 1, Build: "fixture", Requires: c, Artifact: "runtime.zip", SBOMDigest: digest([]byte("sbom")), Files: map[string]File{"bin/tool": {"0755", 7, digest([]byte("fixture"))}}, Expanded: 7}
	x.issue(t, 2, time.Now().Add(time.Hour), archive(t, "bin/tool", 0755))
	return x
}

func (x *fixture) issue(t *testing.T, v int64, expiry time.Time, body []byte) {
	x.m.SHA256 = digest(body)
	x.m.Bytes = int64(len(body))
	b, e := json.Marshal(x.m)
	must(t, e)
	x.files = x.a.release(t, v, expiry, b, body)
}

func (x *fixture) run(t *testing.T, want error) {
	if x.q.Kit != nil {
		for n, b := range x.files {
			must(t, x.q.Kit.WriteFile(n, b, 0600))
		}
	}
	got, e := x.c.Acquire(t.Context(), x.q)
	if !errors.Is(e, want) {
		t.Fatalf("got %v want %v", e, want)
	}
	if e == nil && !got.Reused && got.Digest != x.m.SHA256 {
		t.Fatal("wrong digest")
	}
	if e != nil && got.Digest != "" {
		t.Fatal("unsafe handoff")
	}
}

func TestOffline(t *testing.T) {
	// Block the transport before it can resolve even one hostname.
	var attempts atomic.Int32
	forbidden := &remote{base: "https://blocked.invalid", transport: &http.Transport{DialContext: func(context.Context, string, string) (net.Conn, error) {
		attempts.Add(1)
		return nil, denied
	}}}
	t.Cleanup(func() {
		if attempts.Load() != 0 {
			t.Error("offline transport attempted")
		}
	})
	t.Run("A02_A03", func(t *testing.T) {
		x := setup(t)
		x.c.p.network = forbidden
		x.run(t, nil)
		x.q.Kit = nil
		x.q.Offline = true
		x.run(t, nil)
		must(t, x.q.Cache.Remove(x.m.SHA256))
		x.run(t, missing)
	})
	t.Run("A09", func(t *testing.T) {
		x := setup(t)
		x.run(t, nil)
		x.issue(t, 1, time.Now().Add(time.Hour), x.files["runtime.zip"])
		x.run(t, invalid)
	})
	t.Run("A11", func(t *testing.T) {
		x := setup(t)
		x.run(t, nil)
		old := x.a
		x.a = keys(t)
		x.issue(t, 3, time.Now().Add(time.Hour), x.files["runtime.zip"])
		x.files["2.root.json"] = x.a.root(t, 2, old["root"])
		delete(x.files, "runtime.zip")
		must(t, x.q.Kit.Remove("runtime.zip"))
		x.run(t, nil)
		x.q.Kit = nil
		x.q.Offline = true
		x.run(t, nil)
	})
	t.Run("A20", func(t *testing.T) {
		x := setup(t)
		x.q.Kit = nil
		x.q.Offline = true
		x.c.p.network = forbidden
		x.run(t, missing)
	})
	t.Run("A21", func(t *testing.T) {
		x := setup(t)
		x.q.Kit = nil
		x.q.Healthy = true
		x.run(t, nil)
		if _, e := x.q.Cache.Stat("history.json"); !os.IsNotExist(e) {
			t.Fatal("checked updates")
		}
	})
	t.Run("A22", func(t *testing.T) {
		x := setup(t)
		x.q.Upgrade = true
		x.q.Installed = 1
		must(t, x.q.Cache.WriteFile("active", []byte("original"), 0600))
		x.files["runtime.zip"][0] ^= 1
		x.run(t, invalid)
		b, e := x.q.Cache.ReadFile("active")
		must(t, e)
		if string(b) != "original" {
			t.Fatal("changed active")
		}
	})
}

func TestReject(t *testing.T) {
	for _, id := range []string{"A04", "A05", "A06", "A07", "A08", "A10", "A12", "A13", "A16", "A17", "A18", "link", "permissions", "unknown", "downgrade", "clock", "symlink", "cache", "oversize"} {
		t.Run(id, func(t *testing.T) {
			x := setup(t)
			want := invalid
			switch id {
			case "A04":
				x.files["runtime.zip"][0] ^= 1
			case "A05":
				x.files["timestamp.json"] = bytes.Replace(x.files["timestamp.json"], []byte(`"sig":"`), []byte(`"sig":"00`), 1)
			case "A06":
				x.c.p.root = keys(t).root(t, 1)
			case "A07":
				x.c = Controller{}
				want = denied
			case "A08":
				x.issue(t, 2, time.Now().Add(-time.Hour), x.files["runtime.zip"])
			case "A10":
				x.files["snapshot.json"] = setup(t).files["snapshot.json"]
			case "A12":
				x.m.Requires.Target = "linux-x86_64"
				x.issue(t, 2, time.Now().Add(time.Hour), x.files["runtime.zip"])
			case "A13":
				x.q.Kit = nil
				want = denied
			case "A16":
				x.c.p.reserve = ^uint64(0)
				want = storage
			case "A17", "link", "permissions":
				name := "bin/tool"
				mode := os.FileMode(0755)
				if id == "A17" {
					name = "../tool"
				} else if id == "link" {
					mode |= os.ModeSymlink
				} else {
					mode = 0777
				}
				x.m.Files = map[string]File{name: x.m.Files["bin/tool"]}
				x.issue(t, 2, time.Now().Add(time.Hour), archive(t, name, mode))
			case "A18":
				x.m.Expanded = 1
				x.issue(t, 2, time.Now().Add(time.Hour), x.files["runtime.zip"])
			case "unknown":
				x.m.Schema++
				x.issue(t, 2, time.Now().Add(time.Hour), x.files["runtime.zip"])
			case "downgrade":
				x.q.Installed = 3
				x.q.Upgrade = true
				want = denied
			case "clock":
				x.run(t, nil)
				h, e := load(t.Context(), x.q.Cache, x.c.p)
				must(t, e)
				h.Checked += 100
				b, e := json.Marshal(h)
				must(t, e)
				must(t, x.q.Cache.WriteFile("history.json", b, 0600))
			case "symlink":
				delete(x.files, "runtime.zip")
				must(t, x.q.Kit.Symlink("manifest.json", "runtime.zip"))
			case "cache":
				x.run(t, nil)
				must(t, x.q.Cache.Remove(x.m.SHA256))
				must(t, x.q.Cache.WriteFile(x.m.SHA256, []byte("bad"), 0600))
				x.q.Kit = nil
			case "oversize":
				x.files["timestamp.json"] = make([]byte, maxMetadata+1)
			}
			x.run(t, want)
		})
	}
}

func TestConnected(t *testing.T) {
	t.Setenv("GITHUB_TOKEN", "CANARY")
	t.Setenv("HTTPS_PROXY", "https://CANARY.invalid")

	for _, id := range []string{"A01_A03_A23", "A14", "A15", "A19", "offline", "truncated"} {
		t.Run(id, func(t *testing.T) {
			x := setup(t)
			var requests, downloads atomic.Int32
			server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				requests.Add(1)
				name := strings.TrimPrefix(r.URL.Path, "/stable/macos-arm64/")
				if r.URL.RawQuery != "" || r.Header.Get("Authorization") != "" || strings.Contains(fmt.Sprint(r.Header), "CANARY") {
					t.Error("unexpected request")
				}
				if id == "A14" {
					http.Redirect(w, r, "https://denied.invalid/CANARY", 302)
					return
				}
				body, ok := x.files[name]
				if !ok {
					if name != "2.root.json" {
						t.Error("unexpected request path")
					}
					http.NotFound(w, r)
					return
				}
				if name == "runtime.zip" {
					n := downloads.Add(1)
					if id == "truncated" || id == "A15" && n == 1 {
						body = body[:10]
					}
				}
				w.Write(body)
			}))
			defer server.Close()
			tr := server.Client().Transport.(*http.Transport).Clone()
			tr.Proxy = nil
			defer tr.CloseIdleConnections()
			x.c.p.network = &remote{base: server.URL + "/stable/macos-arm64", transport: tr}
			if id == "offline" {
				x.run(t, nil)
				if requests.Load() != 0 {
					t.Fatal("connected")
				}
				return
			}
			x.q.Kit = nil
			switch id {
			case "A14":
				x.run(t, denied)
				if requests.Load() != 1 {
					t.Fatal("redirect followed")
				}
			case "A15":
				x.run(t, nil)
				if downloads.Load() != 2 {
					t.Fatal("no restart")
				}
			case "truncated":
				x.run(t, interrupted)
				if _, e := x.q.Cache.Stat(x.m.SHA256); !os.IsNotExist(e) {
					t.Fatal("partial promoted")
				}
			case "A19":
				done := make(chan error, 4)
				for range 4 {
					go func() { _, e := x.c.Acquire(context.Background(), x.q); done <- e }()
				}
				for range 4 {
					must(t, <-done)
				}
				if downloads.Load() != 1 {
					t.Fatal("duplicate acquisition")
				}
			default:
				x.run(t, nil)
				n := requests.Load()
				x.run(t, nil)
				if requests.Load() != n {
					t.Fatal("cold cache")
				}
			}
		})
	}
}

func TestReopenAfterAcquisition(t *testing.T) {
	x := setup(t)
	x.run(t, nil)
	x.q.Kit = nil
	x.q.Offline = true
	r, e := x.c.Acquire(t.Context(), x.q)
	must(t, e)
	f, _, e := r.OpenVerified(t.Context())
	must(t, e)
	f.Close()
	forged := r
	forged.Manifest.Release++
	if _, _, e = forged.OpenVerified(t.Context()); e != invalid {
		t.Fatal("changed manifest accepted")
	}
	must(t, x.q.Cache.Remove(r.Digest))
	must(t, x.q.Cache.WriteFile(r.Digest, []byte("changed"), 0600))
	if _, _, e = r.OpenVerified(t.Context()); e != invalid {
		t.Fatal("changed cache accepted")
	}
}
