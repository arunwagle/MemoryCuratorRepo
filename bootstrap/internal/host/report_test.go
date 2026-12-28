package host

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

func TestCatalogMatchesReviewedLocks(t *testing.T) {
	base := "../../../deploy/local"
	read := func(name string) []byte {
		t.Helper()
		data, err := os.ReadFile(filepath.Join(base, name))
		if err != nil {
			t.Fatal(err)
		}
		return data
	}
	var expected, got map[string]Target
	if err := json.Unmarshal(read("targets.json"), &expected); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(catalog, &got); err != nil {
		t.Fatal(err)
	}
	if len(got) != len(expected) || len(got) != 2 {
		t.Fatal("target inventory drift")
	}
	for id, want := range expected {
		raw := read(want.Lock)
		var lock struct {
			Target    string
			Artifacts []struct{ Bytes uint64 }
		}
		if err := json.Unmarshal(raw, &lock); err != nil {
			t.Fatal(err)
		}
		if lock.Target != id {
			t.Fatal("wrong lock", id)
		}
		for _, a := range lock.Artifacts {
			want.InputBytes += a.Bytes
		}
		want.Digest = fmt.Sprintf("%x", sha256.Sum256(raw))
		if got[id] != want {
			t.Fatalf("%s catalog drift: want %+v", id, want)
		}
	}
}

func ptr[T any](v T) *T { return &v }

func TestDecision(t *testing.T) {
	good := Facts{OS: "darwin", Process: "arm64", Native: "arm64", Translation: "native", Version: "14.0", CPUs: 8, Disk: ptr(uint64(1 << 30)), Writable: ptr(true), Installation: "absent"}
	for _, tc := range []struct {
		name           string
		change         func(*Facts)
		status, reason string
	}{
		{"native", func(f *Facts) {}, "candidate", "target_match"},
		{"translated", func(f *Facts) { f.Process = "x86_64"; f.Translation = "translated" }, "blocked", "translated_process"},
		{"intel", func(f *Facts) { f.Process = "x86_64"; f.Native = f.Process }, "blocked", "unsupported_host"},
		{"unknown_arch", func(f *Facts) { f.Native = "unknown" }, "blocked", "unknown_architecture"},
		{"old", func(f *Facts) { f.Version = "13.6.1" }, "blocked", "below_candidate_floor"},
		{"unknown_version", func(f *Facts) { f.Version = "" }, "blocked", "unknown_os_version"},
		{"linux_candidate", func(f *Facts) { f.OS = "linux"; f.Process = "x86_64" }, "unverified", "linux_execution_unverified"},
		{"other", func(f *Facts) { f.OS = "windows" }, "blocked", "unsupported_host"},
		{"low_space", func(f *Facts) { f.Disk = ptr(uint64(1)) }, "blocked", "insufficient_space"},
		{"access_denied", func(f *Facts) { f.Writable = ptr(false) }, "blocked", "storage_not_writable"},
		{"no_disk_info", func(f *Facts) { f.Disk = nil }, "blocked", "storage_unknown"},
		{"unsafe", func(f *Facts) { f.Installation = "unsafe" }, "blocked", "state_requires_review"},
		{"missing", func(f *Facts) { f.Installation = "incomplete" }, "blocked", "state_requires_review"},
		{"unknown", func(f *Facts) { f.Installation = "unknown" }, "blocked", "state_unavailable"},
		{"existing", func(f *Facts) { f.Installation = "present_unverified" }, "unverified", "existing_state"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := good
			tc.change(&f)
			got := evaluate(f)
			if got.Status != tc.status || got.Reason != tc.reason || (got.Next == "acquire_runtime") != (tc.status == "candidate") {
				t.Fatalf("%+v", got)
			}
			if f.OS == "linux" && got.TargetID != "linux-x86_64" {
				t.Fatal("wrong candidate")
			}
		})
	}
}
