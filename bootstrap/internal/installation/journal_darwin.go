package installation

import (
	"bytes"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"io"
	"os"
	"regexp"
	"syscall"
)

const journalName = "installation.json"

type Journal struct {
	Schema    int    `json:"schema_version"`
	ID        string `json:"installation_id"`
	Revision  int64  `json:"revision"`
	Active    string `json:"active_generation"`
	Previous  string `json:"previous_generation"`
	Candidate string `json:"candidate_generation"`
	Phase     string `json:"phase"`
	Digest    string `json:"artifact_sha256"`
	Inventory string `json:"manifest_sha256"`
	Release   int64  `json:"release"`
}

func nonce() string {
	var b [16]byte
	rand.Read(b[:])
	return hex.EncodeToString(b[:])
}

var id = regexp.MustCompile("^[0-9a-f]{32}$")
var hash = regexp.MustCompile("^[0-9a-f]{64}$")

func (j Journal) valid() bool {
	if j.Schema != 1 || j.Revision <= 0 || j.Release <= 0 || !id.MatchString(j.ID) || !id.MatchString(j.Candidate) || !hash.MatchString(j.Digest) || !hash.MatchString(j.Inventory) {
		return false
	}
	if j.Active != "" && (!id.MatchString(j.Active) || j.Active == j.Candidate) {
		return false
	}
	if j.Previous != "" && (!id.MatchString(j.Previous) || j.Active == "" || j.Previous == j.Active || j.Previous == j.Candidate) {
		return false
	}
	switch j.Phase {
	case "preparing", "staging", "validating", "staged":
		return true
	}
	return false
}

func readPrivate(dir *os.Root, name string) ([]byte, error) {
	st, e := dir.Lstat(name)
	if os.IsNotExist(e) {
		return nil, os.ErrNotExist
	}
	if e != nil || !regular(st) || st.Size() > 8192 {
		return nil, ErrHold
	}
	f, e := dir.OpenFile(name, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if e != nil {
		return nil, ErrHold
	}
	defer f.Close()
	actual, e := f.Stat()
	if e != nil || !os.SameFile(st, actual) {
		return nil, ErrHold
	}
	b, e := io.ReadAll(io.LimitReader(f, 8193))
	if e != nil || len(b) > 8192 {
		return nil, ErrHold
	}
	return b, nil
}
func load(dir *os.Root) (Journal, error) {
	var j Journal
	b, e := readPrivate(dir, journalName)
	if e != nil {
		return j, e
	}
	if json.Unmarshal(b, &j) != nil || !j.valid() {
		return Journal{}, ErrHold
	}
	canonical, _ := json.Marshal(j)
	if !bytes.Equal(canonical, b) {
		return Journal{}, ErrHold
	}
	return j, nil
}

func (j *Journal) save(dir *os.Root, phase string, hook boundary) error {
	old, e := load(dir)
	if j.Revision == 0 {
		if e != os.ErrNotExist {
			return ErrHold
		}
	} else if e != nil || old.Revision != j.Revision || old.ID != j.ID {
		return ErrHold
	}
	j.Phase = phase
	j.Revision++
	if !j.valid() {
		return ErrHold
	}
	b, _ := json.Marshal(j)
	// A killed writer can leave a fully synced next revision behind. Only
	// reclaim a private file whose bytes exactly match this transition.
	name := ".journal-" + j.ID
	if exists(dir, name) {
		pending, err := readPrivate(dir, name)
		if err != nil || !bytes.Equal(pending, b) {
			return ErrHold
		}
		if dir.Remove(name) != nil {
			return ErrStorage
		}
	}
	f, e := dir.OpenFile(name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if e != nil {
		return ErrStorage
	}
	defer dir.Remove(name)
	_, e = f.Write(b)
	if e == nil {
		e = f.Sync()
	}
	closed := f.Close()
	if e != nil || closed != nil {
		return ErrStorage
	}
	if e = hook("journal-" + phase); e != nil {
		return e
	}
	if dir.Rename(name, journalName) != nil {
		return ErrStorage
	}
	return syncDir(dir)
}
