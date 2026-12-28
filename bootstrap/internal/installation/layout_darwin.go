// Package installation stages a verified private runtime without activating it.
package installation

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"runtime"
	"syscall"
	"time"

	"golang.org/x/sys/unix"
)

var (
	ErrHold      = errors.New("installation_requires_review")
	ErrBusy      = errors.New("installation_busy")
	ErrSpace     = errors.New("insufficient_staging_space")
	ErrIntegrity = errors.New("runtime_integrity_failed")
	ErrStorage   = errors.New("installation_storage_failed")
)

func owned(st os.FileInfo) bool {
	return st.Sys().(*syscall.Stat_t).Uid == uint32(os.Geteuid())
}
func private(st os.FileInfo) bool { return owned(st) && st.Mode().Perm()&0077 == 0 }
func regular(st os.FileInfo) bool {
	return private(st) && st.Mode().IsRegular() && st.Sys().(*syscall.Stat_t).Nlink == 1
}

// Walk one component at a time, including symlink checks before and after open.
func child(parent *os.Root, name string, create, managed bool) (*os.Root, error) {
	if create {
		if e := parent.Mkdir(name, 0700); e != nil && !os.IsExist(e) {
			return nil, ErrStorage
		}
	}
	st, e := parent.Lstat(name)
	if e != nil || !st.IsDir() || !owned(st) || st.Mode().Perm()&0022 != 0 || managed && !private(st) {
		return nil, ErrHold
	}
	sub, e := parent.OpenRoot(name)
	if e != nil {
		return nil, ErrHold
	}
	actual, e := sub.Stat(".")
	if e != nil || !os.SameFile(st, actual) {
		sub.Close()
		return nil, ErrHold
	}
	return sub, nil
}

// Open resolves the native location without a user-provided installation path.
func Open() (*os.Root, error) {
	home, e := os.UserHomeDir()
	if e != nil || runtime.GOARCH != "arm64" || !filepath.IsAbs(home) || filepath.Clean(home) != home || home == "/" {
		return nil, ErrHold
	}
	resolved, e := filepath.EvalSymlinks(home)
	if e != nil || resolved != home {
		return nil, ErrHold
	}
	r, e := os.OpenRoot(home)
	if e != nil {
		return nil, ErrHold
	}
	st, e := r.Stat(".")
	if e != nil || !owned(st) {
		r.Close()
		return nil, ErrHold
	}
	for i, name := range []string{"Library", "Application Support", "MemoryCurator"} {
		sub, e := child(r, name, true, i == 2)
		r.Close()
		if e != nil {
			return nil, e
		}
		r = sub
	}
	return r, nil
}

// Cache is opened before C04. Never run acquisition while holding the installation lock.
func Cache(root *os.Root) (*os.Root, error) {
	b, e := child(root, "bootstrap", true, true)
	if e != nil {
		return nil, e
	}
	defer b.Close()
	return child(b, "acquisition", true, true)
}

func lock(ctx context.Context, state *os.Root) (*os.File, error) {
	const name = "installation.lock"
	f, e := state.OpenFile(name, os.O_CREATE|os.O_RDWR|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0600)
	if e != nil {
		return nil, ErrHold
	}
	st, e := f.Stat()
	if e != nil || !regular(st) {
		f.Close()
		return nil, ErrHold
	}
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	for ctx.Err() == nil {
		e = unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB)
		if e == nil {
			now, e := state.Lstat(name)
			if e != nil || !os.SameFile(st, now) {
				f.Close()
				return nil, ErrHold
			}
			return f, nil
		}
		if e != syscall.EWOULDBLOCK {
			f.Close()
			return nil, ErrStorage
		}
		select {
		case <-ctx.Done():
		case <-time.After(15 * time.Millisecond):
		}
	}
	f.Close()
	return nil, ErrBusy
}

func syncDir(r *os.Root) error {
	f, e := r.Open(".")
	if e != nil {
		return ErrStorage
	}
	defer f.Close()
	if f.Sync() != nil {
		return ErrStorage
	}
	return nil
}

func promote(src, dst *os.Root, name string) error {
	a, e := src.Open(".")
	if e != nil {
		return ErrStorage
	}
	defer a.Close()
	b, e := dst.Open(".")
	if e != nil {
		return ErrStorage
	}
	defer b.Close()
	if unix.RenameatxNp(int(a.Fd()), name, int(b.Fd()), name, unix.RENAME_EXCL) != nil || b.Sync() != nil || a.Sync() != nil {
		return ErrStorage
	}
	return nil
}

func enough(dir *os.Root, size int64) bool {
	f, e := dir.Open(".")
	if e != nil {
		return false
	}
	defer f.Close()
	var st syscall.Statfs_t
	// Existing archives already occupy their bytes. Reserve additional staging headroom.
	return syscall.Fstatfs(int(f.Fd()), &st) == nil && uint64(st.Bavail)*uint64(st.Bsize) >= uint64(size)+(256<<20)
}
