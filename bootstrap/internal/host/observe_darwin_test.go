package host

import (
	"os"
	"path/filepath"
	"testing"
)

func TestMemoryEstimate(t *testing.T) {
	text := "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 2.\nPages inactive: 3."
	if got := memoryEstimate(text); got == nil || *got != 5*16384 {
		t.Fatal(got)
	}
	if memoryEstimate("unknown") != nil || memoryEstimate(text+"\nPages free: bad.") != nil {
		t.Fatal("malformed output")
	}
}

func TestPrivateState(t *testing.T) {
	home := t.TempDir()
	root := filepath.Join(home, "Library", "Application Support", "MemoryCurator")
	state := filepath.Join(root, "state")
	marker := filepath.Join(state, "installation.json")
	check := func(want string) {
		t.Helper()
		f := Facts{Installation: "unknown"}
		inspectState(&f, home)
		if f.Installation != want {
			t.Fatalf("want %s, got %s", want, f.Installation)
		}
	}
	check("absent")
	if items, err := os.ReadDir(home); err != nil || len(items) != 0 {
		t.Fatal("changed empty home")
	}
	if err := os.MkdirAll(state, 0700); err != nil {
		t.Fatal(err)
	}
	check("incomplete")
	if err := os.WriteFile(marker, []byte("private canary"), 0600); err != nil {
		t.Fatal(err)
	}
	check("present_unverified")
	if err := os.Chmod(marker, 0644); err != nil {
		t.Fatal(err)
	}
	check("unsafe")
	if err := os.Remove(marker); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(filepath.Join(home, "nonexistent"), marker); err != nil {
		t.Fatal(err)
	}
	check("unsafe")
	if err := os.Rename(root, root+".old"); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(root+".old", root); err != nil {
		t.Fatal(err)
	}
	check("unsafe")
}
