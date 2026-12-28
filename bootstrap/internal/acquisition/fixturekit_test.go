package acquisition

import (
	"os"
	"testing"
	"time"
)

// Test-only fixture. All signing keys remain in memory and expire with this run.
func TestMacKitFixture(t *testing.T) {
	path := os.Getenv("MC_DISPOSABLE_KIT")
	if path == "" {
		return
	}
	root, e := os.OpenRoot(path)
	must(t, e)
	defer root.Close()
	raw, e := root.ReadFile("manifest.json")
	must(t, e)
	var manifest Manifest
	if !decode(raw, &manifest) || manifest.Build != "0000000000000000000000000000000000000000" {
		t.Fatal("test artifacts only")
	}
	body, e := root.ReadFile("runtime.zip")
	must(t, e)
	a := keys(t)
	files := a.release(t, 1, time.Now().Add(40*time.Minute), raw, body)
	files["fixture-anchor.json"] = a.root(t, 1)
	for name, data := range files {
		if name == "runtime.zip" || name == "manifest.json" {
			continue
		}
		f, e := root.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		must(t, e)
		_, e = f.Write(data)
		must(t, e)
		must(t, f.Close())
	}
}
