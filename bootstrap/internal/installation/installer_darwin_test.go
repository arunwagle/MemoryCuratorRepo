package installation

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"

	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/acquisition"
)

func must(t *testing.T, e error) {
	t.Helper()
	if e != nil {
		t.Fatal(e)
	}
}
func sum(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }
func noop(string) error   { return nil }

type sample struct {
	root *os.Root
	file string
	m    acquisition.Manifest
}

func setup(t *testing.T) *sample {
	home, e := filepath.EvalSymlinks(t.TempDir())
	must(t, e)
	t.Setenv("HOME", home)
	root, e := Open()
	must(t, e)
	t.Cleanup(func() {
		root.Close()
		filepath.WalkDir(home, func(p string, d os.DirEntry, e error) error {
			if e == nil && d.IsDir() {
				os.Chmod(p, 0700)
			}
			return nil
		})
	})
	var b bytes.Buffer
	z := zip.NewWriter(&b)
	h := &zip.FileHeader{Name: "bin/tool"}
	h.SetMode(0755)
	w, e := z.CreateHeader(h)
	must(t, e)
	_, e = w.Write([]byte("fixture"))
	must(t, e)
	must(t, z.Close())
	file := filepath.Join(home, "fixture.zip")
	must(t, os.WriteFile(file, b.Bytes(), 0600))
	return &sample{root, file, acquisition.Manifest{Schema: 2, Release: 1, Bytes: int64(b.Len()), Expanded: 7, SHA256: sum(b.Bytes()), Requires: acquisition.Compatibility{Target: "macos-arm64"}, Files: map[string]acquisition.File{"bin/tool": {Mode: "0755", Size: 7, SHA256: sum([]byte("fixture"))}}}}
}
func (x *sample) open(context.Context) (*os.File, acquisition.Manifest, error) {
	f, e := os.Open(x.file)
	return f, x.m, e
}
func (x *sample) run(t *testing.T, hook boundary, want error) Journal {
	t.Helper()
	s, e := stage(t.Context(), x.root, x.open, hook)
	if !errors.Is(e, want) {
		t.Fatalf("got %v want %v", e, want)
	}
	if s == nil {
		return Journal{}
	}
	defer s.Close()
	return s.Journal()
}
func (x *sample) state(t *testing.T) *os.Root {
	state, e := child(x.root, "state", false, true)
	must(t, e)
	t.Cleanup(func() { state.Close() })
	return state
}
func failAt(point string) boundary {
	return func(at string) error {
		if at == point {
			return ErrStorage
		}
		return nil
	}
}

func TestI01_I02_I03_I04_I05_I26_I27(t *testing.T) {
	x := setup(t)
	t.Setenv("PATH", "")
	a := x.run(t, noop, nil)
	b := x.run(t, noop, nil)
	if a != b || a.Phase != "staged" || a.Active != "" || !strings.Contains(x.root.Name(), "Application Support") {
		t.Fatal(a, b)
	}
	st, e := x.root.Stat("runtimes/" + a.Candidate + "/bin/tool")
	must(t, e)
	if st.Mode() != 0500 {
		t.Fatal(st.Mode())
	}
	if _, e := Stage(t.Context(), x.root, acquisition.Result{}); e == nil {
		t.Fatal("empty grant")
	}
}

func TestI09_I10_I11_I12_I18(t *testing.T) {
	for _, point := range []string{"journal-preparing", "journal-staging", "extract", "extracted", "journal-validating", "sealed", "renamed", "journal-staged"} {
		t.Run(point, func(t *testing.T) {
			x := setup(t)
			x.run(t, failAt(point), ErrStorage)
			j := x.run(t, noop, nil)
			entries, e := fsNames(x.root, "runtimes")
			must(t, e)
			if len(entries) != 1 || entries[0] != j.Candidate || j.Phase != "staged" {
				t.Fatal(entries, j)
			}
		})
	}
}
func fsNames(r *os.Root, n string) ([]string, error) {
	f, e := r.Open(n)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	return f.Readdirnames(-1)
}
func TestI06_I07(t *testing.T) {
	x := setup(t)
	first, e := stage(t.Context(), x.root, x.open, noop)
	must(t, e)
	ctx, cancel := context.WithTimeout(t.Context(), 30*time.Millisecond)
	defer cancel()
	if _, e = stage(ctx, x.root, x.open, noop); e != ErrBusy {
		t.Fatal(e)
	}
	must(t, first.Close())
	type outcome struct {
		j Journal
		e error
	}
	done := make(chan outcome, 4)
	for range 4 {
		go func() {
			s, e := stage(t.Context(), x.root, x.open, noop)
			if e != nil {
				done <- outcome{e: e}
				return
			}
			j := s.Journal()
			done <- outcome{j, s.Close()}
		}()
	}
	for range 4 {
		r := <-done
		must(t, r.e)
		if r.j != first.journal {
			t.Fatal("two owners")
		}
	}
}
func TestI13_I14_I16_I17_I22_I25(t *testing.T) {
	for _, name := range []string{"public", "symlink", "digest", "space", "schema", "unknown", "corrupt", "data", "traversal"} {
		t.Run(name, func(t *testing.T) {
			x := setup(t)
			switch name {
			case "public":
				must(t, x.root.Chmod(".", 0755))
			case "symlink":
				must(t, x.root.Symlink("other", "staging"))
			case "space":
				x.run(t, func(point string) error {
					if point == "capacity" {
						return ErrSpace
					}
					return nil
				}, ErrSpace)
				return
			case "digest":
				item := x.m.Files["bin/tool"]
				item.SHA256 = sum(nil)
				x.m.Files["bin/tool"] = item
				x.run(t, noop, ErrIntegrity)
				return
			case "traversal":
				for _, p := range []string{"../a", "/dev/null", "../../", "generation.json", "a\\b"} {
					if safe(p) {
						t.Fatal(p)
					}
				}
				return
			case "schema":
				x.run(t, noop, nil)
				must(t, x.state(t).WriteFile(journalName, []byte(`{"schema_version":99}`), 0600))
			case "unknown":
				x.run(t, failAt("extract"), ErrStorage)
				j, e := load(x.state(t))
				must(t, e)
				p := "staging/" + j.Candidate + "/unmanaged"
				must(t, x.root.WriteFile(p, []byte("keep"), 0600))
				x.run(t, noop, ErrHold)
				if !exists(x.root, p) {
					t.Fatal("removed unknown")
				}
				return
			case "corrupt":
				j := x.run(t, noop, nil)
				p := "runtimes/" + j.Candidate + "/bin/tool"
				must(t, x.root.Chmod(p, 0700))
				must(t, x.root.WriteFile(p, []byte("changed"), 0700))
				must(t, x.root.Chmod(p, 0500))
				x.run(t, noop, ErrIntegrity)
				return
			case "data":
				must(t, x.root.Mkdir("data", 0700))
			}
			x.run(t, noop, ErrHold)
		})
	}
}
func TestI19_I20_I21_I24(t *testing.T) {
	x := setup(t)
	listener, e := net.Listen("tcp", "127.0.0.1:0")
	must(t, e)
	defer listener.Close()
	x.run(t, failAt("extract"), ErrStorage)
	state := x.state(t)
	j, e := load(state)
	must(t, e)
	j.Active = nonce()
	j.Previous = nonce()
	must(t, j.save(state, j.Phase, noop))
	must(t, state.WriteFile("services.json", []byte("stale pid"), 0600))
	for _, d := range []string{"data", "runtimes/" + j.Active, "runtimes/" + j.Previous} {
		must(t, x.root.Mkdir(d, 0700))
		must(t, x.root.WriteFile(d+"/keep", []byte("keep"), 0600))
	}
	home := os.Getenv("HOME")
	for _, p := range []string{"originals", ".hikes"} {
		must(t, os.WriteFile(filepath.Join(home, p), []byte("keep"), 0600))
	}
	x.run(t, failAt("sealed"), ErrStorage)
	got := x.run(t, noop, nil)
	if got.Active != j.Active || got.Previous != j.Previous {
		t.Fatal("selection changed")
	}
	for _, p := range []string{"data", "runtimes/" + j.Active, "runtimes/" + j.Previous} {
		b, e := x.root.ReadFile(p + "/keep")
		must(t, e)
		if string(b) != "keep" {
			t.Fatal(p)
		}
	}
	for _, p := range []string{"originals", ".hikes"} {
		b, e := os.ReadFile(filepath.Join(home, p))
		must(t, e)
		if string(b) != "keep" {
			t.Fatal(p)
		}
	}
	c, e := net.DialTimeout("tcp", listener.Addr().String(), time.Second)
	must(t, e)
	c.Close()
}

func TestI08_I23(t *testing.T) {
	x := setup(t)
	python, e := exec.LookPath("python3")
	must(t, e)
	repo, e := filepath.Abs("../../..")
	must(t, e)
	script := `import os,sys
sys.path.insert(0,sys.argv[1])
from memory_curator_engine.operations.locking import coordinator
with coordinator(3,4,sys.argv[2],int(sys.argv[3])) as j:
 assert not os.get_inheritable(3) and not os.get_inheritable(4)
 print("R",flush=True)
 sys.stdin.read()
`
	ctx, cancel := context.WithTimeout(t.Context(), 10*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, python, "-I", "-B", "-c", script, repo)
	cmd.Stderr = os.Stderr
	out, e := cmd.StdoutPipe()
	must(t, e)
	in, e := cmd.StdinPipe()
	must(t, e)
	defer in.Close()
	s, e := stage(ctx, x.root, x.open, noop)
	must(t, e)
	defer s.Close()
	must(t, s.handoff(x.root, cmd))
	check := func() {
		state := x.state(t)
		f, e := state.OpenFile("installation.lock", os.O_RDWR, 0)
		must(t, e)
		defer f.Close()
		if syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB) != syscall.EWOULDBLOCK {
			t.Fatal("ownership gap")
		}
	}
	check()
	b := make([]byte, 1)
	_, e = io.ReadFull(out, b)
	must(t, e)
	check()
	must(t, cmd.Process.Kill())
	if cmd.Wait() == nil {
		t.Fatal("expected exit")
	}
	if x.run(t, noop, nil) != s.journal {
		t.Fatal("state changed")
	}
}

// Simulate abrupt termination without cleanup or deferred descriptor closes.
func TestInstallerExit(t *testing.T) {
	if point := os.Getenv("MC_C05_TEST_EXIT"); point != "" {
		root, e := Open()
		must(t, e)
		x := &sample{root: root, file: filepath.Join(os.Getenv("HOME"), "fixture.zip")}
		must(t, json.Unmarshal([]byte(os.Getenv("MC_C05_FIXTURE")), &x.m))
		_, e = stage(t.Context(), root, x.open, func(at string) error {
			if point == at {
				os.Exit(41)
			}
			return nil
		})
		t.Fatal("fault not reached", e)
	}
	for _, point := range []string{"extract", "renamed", "journal-staged"} {
		t.Run(point, func(t *testing.T) {
			x := setup(t)
			raw, e := json.Marshal(x.m)
			must(t, e)
			cmd := exec.CommandContext(t.Context(), os.Args[0], "-test.run=^TestInstallerExit$")
			cmd.Env = []string{"HOME=" + os.Getenv("HOME"), "MC_C05_TEST_EXIT=" + point, "MC_C05_FIXTURE=" + string(raw)}
			b, e := cmd.CombinedOutput()
			if exit, ok := e.(*exec.ExitError); !ok || exit.ExitCode() != 41 {
				t.Fatalf("%v %s", e, b)
			}
			old, e := load(x.state(t))
			must(t, e)
			recovered := x.run(t, noop, nil)
			if exists(x.state(t), ".journal-"+old.ID) {
				t.Fatal("left pending journal")
			}
			if recovered.Candidate != old.Candidate || recovered.ID != old.ID || recovered.Phase != "staged" {
				t.Fatal("failed to reconcile")
			}
		})
	}
}

func TestCacheAndContainment(t *testing.T) {
	x := setup(t)
	cache, e := Cache(x.root)
	must(t, e)
	cache.Close()
	must(t, x.root.Mkdir("other", 0700))
	must(t, x.root.Symlink("other", "state"))
	x.run(t, noop, ErrHold)
	if exists(x.root, "other/installation.lock") {
		t.Fatal("followed state link")
	}
}
