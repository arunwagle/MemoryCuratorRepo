//go:build darwin && arm64

package main

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestAppleSiliconPreflight(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	t.Setenv("PATH", "/nonexistent")
	t.Setenv("PROBE_CANARY", "must-never-appear")
	var stdout, stderr bytes.Buffer
	probe := func(exit int, reason string) {
		t.Helper()
		stdout.Reset()
		code := run([]string{"probe"}, &stdout, &stderr)
		var r struct {
			Target string
			Reason string `json:"reason_code"`
			Native string `json:"native_arch"`
		}
		if err := json.Unmarshal(stdout.Bytes(), &r); err != nil {
			t.Fatal(err)
		}
		if code != exit || r.Reason != reason || r.Target != "macos-arm64" || r.Native != "arm64" || stderr.Len() != 0 {
			t.Fatalf("unexpected result: %s", stdout.String())
		}
		for _, secret := range []string{home, "must-never-appear"} {
			if strings.Contains(stdout.String(), secret) {
				t.Fatal("private data in report")
			}
		}
	}
	probe(0, "target_match")
	if items, err := os.ReadDir(home); err != nil || len(items) != 0 {
		t.Fatal("probe wrote to empty home")
	}
	state := filepath.Join(home, "Library", "Application Support", "MemoryCurator", "state")
	if err := os.MkdirAll(state, 0700); err != nil {
		t.Fatal(err)
	}
	probe(3, "state_requires_review")
	marker := filepath.Join(state, "installation.json")
	if err := os.WriteFile(marker, []byte("must-never-appear"), 0600); err != nil {
		t.Fatal(err)
	}
	probe(3, "existing_state")
	if data, err := os.ReadFile(marker); err != nil || string(data) != "must-never-appear" {
		t.Fatal("changed marker")
	}
}
