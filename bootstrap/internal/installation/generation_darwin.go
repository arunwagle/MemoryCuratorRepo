package installation

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"io/fs"
	"os"
	"path"
	"strings"
	"syscall"

	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/acquisition"
)

const marker = "generation.json"

func identity(j Journal) []byte {
	b, _ := json.Marshal([]string{j.ID, j.Candidate, j.Inventory, j.Digest})
	return b
}
func mode(item acquisition.File) os.FileMode {
	if item.Mode == "0755" {
		return 0500
	}
	return 0400
}

func safe(name string) bool {
	if !fs.ValidPath(name) || name == "." || len(name) > 512 || strings.EqualFold(strings.Split(name, "/")[0], marker) {
		return false
	}
	for _, c := range name {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || strings.ContainsRune("_+.@/-", c)) {
			return false
		}
	}
	return true
}

func parent(dir *os.Root, name string) (*os.Root, error) {
	sub, e := dir.OpenRoot(".")
	if e != nil {
		return nil, ErrStorage
	}
	parts := strings.Split(name, "/")
	for _, p := range parts[:len(parts)-1] {
		next, e := child(sub, p, true, true)
		sub.Close()
		if e != nil {
			return nil, e
		}
		sub = next
	}
	return sub, nil
}

type reader struct {
	ctx context.Context
	r   io.Reader
}

func (r reader) Read(b []byte) (int, error) {
	if e := r.ctx.Err(); e != nil {
		return 0, e
	}
	return r.r.Read(b)
}

func copyChecked(ctx context.Context, dst io.Writer, src io.Reader, item acquisition.File) error {
	h := sha256.New()
	n, e := io.Copy(io.MultiWriter(dst, h), io.LimitReader(reader{ctx, src}, item.Size+1))
	if e != nil {
		return ErrStorage
	}
	if n != item.Size || hex.EncodeToString(h.Sum(nil)) != item.SHA256 {
		return ErrIntegrity
	}
	return nil
}

func extract(ctx context.Context, dir *os.Root, archive *os.File, m acquisition.Manifest, hook boundary) error {
	z, e := zip.NewReader(archive, m.Bytes)
	if e != nil || len(z.File) != len(m.Files) {
		return ErrIntegrity
	}
	seen := map[string]bool{}
	for _, entry := range z.File {
		item, ok := m.Files[entry.Name]
		key := strings.ToLower(entry.Name)
		if !ok || !safe(entry.Name) || seen[key] || !entry.Mode().IsRegular() || entry.UncompressedSize64 != uint64(item.Size) ||
			!(item.Mode == "0644" && entry.Mode() == 0644 || item.Mode == "0755" && entry.Mode() == 0755) {
			return ErrIntegrity
		}
		seen[key] = true
		if e = writeEntry(ctx, dir, entry, item, hook); e != nil {
			return e
		}
	}
	return nil
}

func writeEntry(ctx context.Context, dir *os.Root, entry *zip.File, item acquisition.File, hook boundary) error {
	sub, e := parent(dir, entry.Name)
	if e != nil {
		return e
	}
	defer sub.Close()
	src, e := entry.Open()
	if e != nil {
		return ErrIntegrity
	}
	defer src.Close()
	f, e := sub.OpenFile(path.Base(entry.Name), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if e != nil {
		return ErrStorage
	}
	defer f.Close()
	if e = hook("extract"); e != nil {
		return e
	}
	if e = copyChecked(ctx, f, src, item); e != nil {
		return e
	}
	if f.Chmod(mode(item)) != nil || f.Sync() != nil {
		return ErrStorage
	}
	return nil
}

// A partial tree may contain only directories and files from this operation.
// Never recurse into an unknown subtree or remove it based solely on its name.
func scan(ctx context.Context, dir *os.Root, m acquisition.Manifest, j Journal, partial bool) ([]string, error) {
	dirs := map[string]bool{".": true}
	for name := range m.Files {
		if !safe(name) {
			return nil, ErrIntegrity
		}
		for p := path.Dir(name); p != "."; p = path.Dir(p) {
			dirs[p] = true
		}
	}
	var paths []string
	e := fs.WalkDir(dir.FS(), ".", func(name string, d fs.DirEntry, err error) error {
		if err != nil || ctx.Err() != nil {
			return ErrHold
		}
		st, e := dir.Lstat(name)
		if e != nil || !private(st) {
			return ErrHold
		}
		paths = append(paths, name)
		if st.IsDir() {
			if !dirs[name] {
				return ErrHold
			}
			return nil
		}
		if !regular(st) {
			return ErrHold
		}
		if name == marker {
			b, e := readPrivate(dir, name)
			if e != nil || st.Mode() != 0400 || !bytes.Equal(b, identity(j)) {
				return ErrHold
			}
			return nil
		}
		item, ok := m.Files[name]
		if !ok {
			return ErrHold
		}
		if partial {
			return nil
		}
		if st.Size() != item.Size || st.Mode() != mode(item) {
			return ErrIntegrity
		}
		f, e := dir.OpenFile(name, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
		if e != nil {
			return ErrIntegrity
		}
		defer f.Close()
		actual, e := f.Stat()
		if e != nil || !os.SameFile(st, actual) {
			return ErrHold
		}
		return copyChecked(ctx, io.Discard, f, item)
	})
	if e != nil {
		return nil, e
	}
	if !partial && len(paths) != len(m.Files)+len(dirs)+1 {
		return nil, ErrIntegrity
	}
	return paths, nil
}

func seal(ctx context.Context, dir *os.Root, m acquisition.Manifest, j Journal, already, pendingMove bool) error {
	paths, e := scan(ctx, dir, m, j, false)
	if e != nil {
		return e
	}
	for i := len(paths) - 1; i >= 0; i-- {
		name := paths[i]
		st, e := dir.Lstat(name)
		if e != nil {
			return ErrHold
		}
		if !st.IsDir() {
			continue
		}
		// Darwin needs write permission on the moved directory to change its parent.
		// Its contents are sealed first. Seal the top after the exclusive rename.
		if pendingMove && name == "." {
			continue
		}
		if already && st.Mode().Perm() != 0500 {
			return ErrIntegrity
		}
		if already {
			continue
		}
		f, e := dir.Open(name)
		if e != nil {
			return ErrStorage
		}
		if f.Chmod(0500) != nil || f.Sync() != nil {
			f.Close()
			return ErrStorage
		}
		f.Close()
	}
	return nil
}

func discardPartial(ctx context.Context, staging, dir *os.Root, m acquisition.Manifest, j Journal) error {
	paths, e := scan(ctx, dir, m, j, true)
	if e != nil {
		return e
	}
	for i := len(paths) - 1; i > 0; i-- {
		// Retain the identity marker until all payload files are gone.
		if paths[i] == marker {
			continue
		}
		if dir.Remove(paths[i]) != nil {
			return ErrStorage
		}
	}
	if dir.Remove(marker) != nil || staging.Remove(j.Candidate) != nil {
		return ErrStorage
	}
	return syncDir(staging)
}
