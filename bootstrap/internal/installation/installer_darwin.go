package installation

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"os"
	"runtime"

	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/acquisition"
)

type boundary func(string) error
type opener func(context.Context) (*os.File, acquisition.Manifest, error)

// Session retains the single installation lock until Close or coordinator handoff.
type Session struct {
	lock    *os.File
	journal Journal
}

func (s *Session) Journal() Journal { return s.journal }
func (s *Session) Close() error {
	if s.lock == nil {
		return nil
	}
	e := s.lock.Close()
	s.lock = nil
	return e
}

func Stage(ctx context.Context, root *os.Root, verified acquisition.Result) (*Session, error) {
	return stage(ctx, root, verified.OpenVerified, func(string) error { return nil })
}

func exists(dir *os.Root, name string) bool {
	_, e := dir.Lstat(name)
	return !os.IsNotExist(e)
}

func empty(dir *os.Root) bool {
	f, e := dir.Open(".")
	if e != nil {
		return false
	}
	defer f.Close()
	names, e := f.Readdirnames(-1)
	return e == nil && len(names) == 0
}

func stage(ctx context.Context, root *os.Root, open opener, hook boundary) (*Session, error) {
	st, e := root.Stat(".")
	if runtime.GOARCH != "arm64" || e != nil || !private(st) {
		return nil, ErrHold
	}
	state, e := child(root, "state", true, true)
	if e != nil {
		return nil, e
	}
	defer state.Close()
	guard, e := lock(ctx, state)
	if e != nil {
		return nil, e
	}
	session := &Session{lock: guard}
	if e = session.prepare(ctx, root, state, open, hook); e != nil {
		session.Close()
		return nil, e
	}
	return session, nil
}

func (s *Session) prepare(ctx context.Context, root, state *os.Root, open opener, hook boundary) error {
	j, e := load(state)
	fresh := e == os.ErrNotExist
	if !fresh && e != nil {
		return e
	}
	if fresh && (exists(root, "data") || exists(state, "services.json") || exists(state, "repair.json")) {
		return ErrHold
	}
	f, m, e := open(ctx)
	if e != nil {
		return e
	}
	defer f.Close()
	if m.Requires.Target != "macos-arm64" || m.Schema != 2 {
		return ErrHold
	}
	raw, _ := json.Marshal(m)
	h := sha256.Sum256(raw)
	inventory := hex.EncodeToString(h[:])
	staging, e := child(root, "staging", true, true)
	if e != nil {
		return e
	}
	defer staging.Close()
	runtimes, e := child(root, "runtimes", true, true)
	if e != nil {
		return e
	}
	defer runtimes.Close()
	if fresh {
		if !empty(staging) || !empty(runtimes) {
			return ErrHold
		}
		j = Journal{Schema: 1, ID: nonce(), Candidate: nonce(), Release: m.Release, Digest: m.SHA256, Inventory: inventory}
		if e = j.save(state, "preparing", hook); e != nil {
			return e
		}
	}
	if j.Inventory != inventory || j.Digest != m.SHA256 || j.Release != m.Release {
		return ErrHold
	}
	name := j.Candidate
	if exists(runtimes, name) {
		if exists(staging, name) || j.Phase != "validating" && j.Phase != "staged" {
			return ErrHold
		}
		dir, e := child(runtimes, name, false, true)
		if e != nil {
			return e
		}
		defer dir.Close()
		if e = seal(ctx, dir, m, j, j.Phase == "staged", false); e != nil {
			return e
		}
	} else {
		if j.Phase == "staged" {
			return ErrHold
		}
		if j.Phase != "validating" && !enough(staging, m.Expanded) {
			return ErrSpace
		}
		if e = hook("capacity"); e != nil {
			return e
		}
		if e = prepareTree(ctx, state, staging, &j, f, m, hook); e != nil {
			return e
		}
		if ctx.Err() != nil {
			return ctx.Err()
		}
		if e = promote(staging, runtimes, name); e != nil {
			return e
		}
		if e = hook("renamed"); e != nil {
			return e
		}
		final, e := child(runtimes, name, false, true)
		if e != nil {
			return e
		}
		defer final.Close()
		if e = seal(ctx, final, m, j, false, false); e != nil {
			return e
		}
	}
	if j.Phase != "staged" {
		if e = j.save(state, "staged", hook); e != nil {
			return e
		}
	}
	s.journal = j
	return nil
}

func prepareTree(ctx context.Context, state, staging *os.Root, j *Journal, f *os.File, m acquisition.Manifest, hook boundary) error {
	name := j.Candidate
	if j.Phase == "validating" {
		dir, e := child(staging, name, false, true)
		if e != nil {
			return e
		}
		defer dir.Close()
		return seal(ctx, dir, m, *j, false, true)
	}
	if exists(staging, name) {
		dir, e := child(staging, name, false, true)
		if e != nil {
			return e
		}
		defer dir.Close()
		if !empty(dir) {
			if !exists(dir, marker) {
				return ErrHold
			}
			if e = discardPartial(ctx, staging, dir, m, *j); e != nil {
				return e
			}
		} else if staging.Remove(name) != nil {
			return ErrStorage
		}
	}
	if j.Phase != "staging" {
		if e := j.save(state, "staging", hook); e != nil {
			return e
		}
	}
	if staging.Mkdir(name, 0700) != nil {
		return ErrStorage
	}
	dir, e := child(staging, name, false, true)
	if e != nil {
		return e
	}
	defer dir.Close()
	mark, e := dir.OpenFile(marker, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0400)
	if e != nil {
		return ErrStorage
	}
	_, e = mark.Write(identity(*j))
	if e != nil || mark.Sync() != nil {
		mark.Close()
		return ErrStorage
	}
	mark.Close()
	if syncDir(dir) != nil || syncDir(staging) != nil {
		return ErrStorage
	}
	if e = extract(ctx, dir, f, m, hook); e != nil {
		return e
	}
	if e = hook("extracted"); e != nil {
		return e
	}
	if e = j.save(state, "validating", hook); e != nil {
		return e
	}
	if e = seal(ctx, dir, m, *j, false, true); e != nil {
		return e
	}
	return hook("sealed")
}
