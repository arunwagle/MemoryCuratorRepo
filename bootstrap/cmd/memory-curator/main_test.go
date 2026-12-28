package main

import (
	"bytes"
	"encoding/json"
	"os"
	"strings"
	"testing"
)

func TestUsage(t *testing.T) {
	for _, args := range [][]string{nil, {"setup"}, {"probe", "--install"}, {"probe", "--json", "private-filename"}} {
		var out, err bytes.Buffer
		if run(args, &out, &err) != 2 || out.Len() != 0 || err.String() != usage+"\n" {
			t.Fatal(args)
		}
	}
}

func TestProbeOutput(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("HOME", dir)
	t.Setenv("PATH", "")
	var out, err bytes.Buffer
	code := run([]string{"probe", "--json"}, &out, &err)
	if code != 0 && code != 3 {
		t.Fatal(code)
	}
	var record map[string]any
	if e := json.Unmarshal(out.Bytes(), &record); e != nil {
		t.Fatal(e)
	}
	if err.Len() != 0 || strings.Contains(out.String(), dir) || record["schema_version"] != float64(1) || record["reason_code"] == nil || (code == 0) != (record["status"] == "candidate") {
		t.Fatal(out.String())
	}
}

func TestNoEmbeddedAuthority(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	for _, action := range []string{"setup", "start"} {
		var out, err bytes.Buffer
		if run([]string{"local", action, "--json"}, &out, &err) != 3 || !strings.Contains(out.String(), "release_unavailable") {
			t.Fatal("an unprovisioned build must hold")
		}
	}
	if items, e := os.ReadDir(home); e != nil || len(items) != 0 {
		t.Fatal("development startup mutated the home directory")
	}
}
