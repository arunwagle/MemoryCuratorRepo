// Package host provides a read-only C03 preflight. A match grants no authority.
package host

import (
	_ "embed"
	"encoding/json"
	"runtime"
	"strconv"
	"strings"
)

//go:embed catalog.json
var catalog []byte

type Target struct {
	System     string `json:"system"`
	Machine    string `json:"machine"`
	Floor      string `json:"proposed_floor"`
	Python     string `json:"python"`
	Lock       string `json:"lock"`
	Digest     string `json:"lock_sha256"`
	InputBytes uint64 `json:"input_bytes"`
}

type Facts struct {
	OS           string  `json:"os"`
	Version      string  `json:"os_version"`
	Process      string  `json:"process_arch"`
	Native       string  `json:"native_arch"`
	Translation  string  `json:"translation"`
	CPUs         int     `json:"logical_cpus"`
	RAM          *uint64 `json:"physical_memory_bytes"`
	Available    *uint64 `json:"estimated_available_memory_bytes"`
	Disk         *uint64 `json:"free_disk_bytes"`
	Writable     *bool   `json:"parent_writable"`
	Installation string  `json:"installation"`
}

type Report struct {
	Schema    int    `json:"schema_version"`
	Bootstrap string `json:"bootstrap_version"`
	Facts
	TargetID  string  `json:"target"`
	Candidate *Target `json:"candidate"`
	Status    string  `json:"status"`
	Reason    string  `json:"reason_code"`
	Next      string  `json:"next_action"`
}

func Probe() Report {
	arch := runtime.GOARCH
	if arch == "amd64" {
		arch = "x86_64"
	}
	f := Facts{OS: runtime.GOOS, Process: arch, Native: "unknown", Translation: "unknown", CPUs: runtime.NumCPU(), Installation: "unknown"}
	observe(&f)
	return evaluate(f)
}

func evaluate(f Facts) Report {
	r := Report{Schema: 1, Bootstrap: "0.1.0", Facts: f, Status: "blocked", Reason: "unsupported_host", Next: "hold"}
	var targets map[string]Target
	if err := json.Unmarshal(catalog, &targets); err != nil {
		r.Reason = "invalid_catalog"
		return r
	}
	switch {
	case f.OS == "linux" && f.Process == "x86_64":
		r.TargetID = "linux-x86_64"
	case f.OS == "darwin" && f.Native == "arm64":
		r.TargetID = "macos-arm64"
	case f.OS == "darwin" && f.Native == "unknown":
		r.Reason = "unknown_architecture"
		return r
	default:
		return r
	}
	target, ok := targets[r.TargetID]
	if !ok || target.InputBytes == 0 || len(target.Digest) != 64 {
		r.Reason = "invalid_catalog"
		return r
	}
	r.Candidate = &target
	if f.OS == "linux" {
		r.Status = "unverified"
		r.Reason = "linux_execution_unverified"
		return r
	}
	if f.Translation == "translated" {
		r.Reason = "translated_process"
		r.Next = "use_native_arm64"
		return r
	}
	if f.Process != "arm64" || f.Translation != "native" {
		r.Reason = "unknown_architecture"
		return r
	}
	floor, err := strconv.Atoi(strings.TrimPrefix(target.Floor, "macOS "))
	if err != nil || floor <= 0 {
		r.Reason = "invalid_catalog"
		return r
	}
	major, err := strconv.Atoi(strings.SplitN(f.Version, ".", 2)[0])
	switch {
	case err != nil || major <= 0:
		r.Reason = "unknown_os_version"
	case major < floor:
		r.Reason = "below_candidate_floor"
	case f.Installation == "unsafe" || f.Installation == "incomplete":
		r.Reason = "state_requires_review"
	case f.Installation != "absent" && f.Installation != "present_unverified":
		r.Reason = "state_unavailable"
	case f.Installation == "present_unverified":
		r.Status = "unverified"
		r.Reason = "existing_state"
		r.Next = "verify_existing_installation"
	case f.Writable == nil || f.Disk == nil:
		r.Reason = "storage_unknown"
	case !*f.Writable:
		r.Reason = "storage_not_writable"
	case *f.Disk < target.InputBytes:
		// A lower bound only. Actual unpacking and upgrade headroom belong to C04/C05.
		r.Reason = "insufficient_space"
	default:
		r.Status = "candidate"
		r.Reason = "target_match"
		r.Next = "acquire_runtime"
	}
	return r
}
