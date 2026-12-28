// Package acquisition verifies a pinned runtime. It never extracts or executes it.
// The release authority is internal. No CLI flag, environment variable or kit
// can supply trust or enable networking.
package acquisition

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"os"
	"runtime"
	"syscall"
	"time"
)

type policy struct {
	root    []byte
	release int64
	build   string
	compat  Compatibility
	network *remote
	reserve uint64
}

// Controller has no production authority until release provisioning.
// A zero controller denies acquisition.
type Controller struct{ p policy }

// Request is supplied by trusted lifecycle code. Cache is a separate,
// already private directory. Kit always disables outbound requests.
type Request struct {
	Cache, Kit                         *os.Root
	Offline, Healthy, Upgrade, Refresh bool
	Installed                          int64
}

type Result struct {
	seal     string
	cache    *os.Root
	Reused   bool
	Digest   string
	Manifest Manifest
}

func syncDir(dir *os.Root) error {
	d, e := dir.Open(".")
	if e != nil {
		return storage
	}
	defer d.Close()
	if d.Sync() != nil {
		return storage
	}
	return nil
}

func lock(ctx context.Context, dir *os.Root) (*os.File, error) {
	f, e := dir.Open(".")
	if e != nil {
		return nil, storage
	}
	var st syscall.Stat_t
	if syscall.Fstat(int(f.Fd()), &st) != nil || st.Uid != uint32(os.Geteuid()) || st.Mode&077 != 0 {
		f.Close()
		return nil, storage
	}
	for {
		e = syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB)
		if e == nil {
			return f, nil
		}
		if e != syscall.EWOULDBLOCK {
			f.Close()
			return nil, storage
		}
		select {
		case <-ctx.Done():
			f.Close()
			return nil, interrupted
		case <-time.After(10 * time.Millisecond):
		}
	}
}

func (c Controller) Acquire(ctx context.Context, q Request) (Result, error) {
	p := c.p
	if runtime.GOOS != "darwin" || runtime.GOARCH != "arm64" || q.Installed < 0 || len(p.root) == 0 || q.Cache == nil || p.compat.Target != "macos-arm64" || p.release < 1 {
		return Result{}, denied
	}
	if q.Healthy && !q.Upgrade {
		return Result{Reused: true}, nil
	}
	if q.Installed > p.release || q.Installed > 0 && q.Installed != p.release && !q.Upgrade {
		return Result{}, denied
	}
	ctx, cancel := context.WithTimeout(ctx, 15*time.Minute)
	defer cancel()
	if ctx.Err() != nil {
		return Result{}, interrupted
	}
	dir := q.Cache
	guard, e := lock(ctx, dir)
	if e != nil {
		return Result{}, e
	}
	defer guard.Close()
	h, e := load(ctx, dir, p)
	if e != nil {
		return Result{}, e
	}
	var s source
	switch {
	case q.Kit != nil:
		s = local{q.Kit}
	case h.Cached != nil && p.release == h.Release && !q.Refresh:
	// Verify the cached chain before any attempt to contact the network.
	case q.Offline:
		return Result{}, missing
	case p.network == nil:
		return Result{}, denied
	default:
		s = *p.network
	}
	m, e := verify(ctx, dir, p, &h, s)
	if e != nil {
		return Result{}, e
	}
	raw, _ := json.Marshal(m)
	out := Result{Digest: m.SHA256, Manifest: m, seal: digest(raw), cache: dir}
	f, e := (local{dir}).open(ctx, m.SHA256)
	if e == nil {
		defer f.Close()
		if e = check(ctx, f.(*os.File), m); e != nil {
			return Result{}, e
		}
		return out, nil
	}
	if e != missing {
		return Result{}, e
	}
	if s == nil {
		if q.Offline {
			return Result{}, missing
		}
		if p.network == nil {
			return Result{}, denied
		}
		s = *p.network
	}
	var st syscall.Statfs_t
	if syscall.Fstatfs(int(guard.Fd()), &st) != nil {
		return Result{}, storage
	}
	free := uint64(st.Bavail) * uint64(st.Bsize)
	if free < p.reserve || free-p.reserve < uint64(m.Bytes)+uint64(m.Expanded) {
		return Result{}, storage
	}
	for attempt := 0; attempt < 2; attempt++ {
		if ctx.Err() != nil {
			return Result{}, interrupted
		}
		e = transfer(ctx, s, dir, m)
		if e == nil {
			return out, nil
		}
		if e != interrupted {
			break
		}
	}
	return Result{}, e
}

func check(ctx context.Context, f *os.File, m Manifest) error {
	h := sha256.New()
	n, e := io.Copy(h, io.LimitReader(limitedReader{ctx, f}, m.Bytes+1))
	if e != nil || n != m.Bytes || hex.EncodeToString(h.Sum(nil)) != m.SHA256 {
		return invalid
	}
	return inspect(ctx, f, m)
}

func transfer(ctx context.Context, s source, dir *os.Root, m Manifest) error {
	// Restart interrupted transfers from byte zero. Never append untrusted bytes.
	tmp := m.SHA256 + ".partial"
	if e := dir.Remove(tmp); e != nil && !os.IsNotExist(e) {
		return storage
	}
	src, e := s.open(ctx, m.Artifact)
	if e != nil {
		return e
	}
	defer src.Close()
	f, e := dir.OpenFile(tmp, os.O_RDWR|os.O_CREATE|os.O_EXCL, 0600)
	if e != nil {
		return storage
	}
	defer dir.Remove(tmp)
	defer f.Close()
	n, e := io.Copy(f, io.LimitReader(limitedReader{ctx, src}, m.Bytes+1))
	if n > m.Bytes {
		return invalid
	}
	if e != nil || n != m.Bytes {
		return interrupted
	}
	if _, e = f.Seek(0, 0); e != nil {
		return storage
	}
	if e = check(ctx, f, m); e != nil {
		return e
	}
	if ctx.Err() != nil {
		return interrupted
	}
	if f.Chmod(0400) != nil || f.Sync() != nil || dir.Rename(tmp, m.SHA256) != nil {
		return storage
	}
	return syncDir(dir)
}

// OpenVerified rechecks the exact descriptor handed to staging after acquisition
// released its lock. The caller keeps the cache root open and closes the file.
func (r Result) OpenVerified(ctx context.Context) (*os.File, Manifest, error) {
	raw, e := json.Marshal(r.Manifest)
	var m Manifest
	if e != nil || r.cache == nil || r.Reused || digest(raw) != r.seal || !decode(raw, &m) || m.SHA256 != r.Digest {
		return nil, m, invalid
	}
	src, e := (local{r.cache}).open(ctx, m.SHA256)
	if e != nil {
		return nil, m, e
	}
	f := src.(*os.File)
	if e = check(ctx, f, m); e != nil {
		f.Close()
		return nil, m, e
	}
	return f, m, nil
}
