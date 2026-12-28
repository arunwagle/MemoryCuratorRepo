package acquisition

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"io"
	"io/fs"
	"os"
	"regexp"
	"strings"
)

const (
	maxMetadata = 1 << 20
	maxPackage  = 2 << 30
	maxExpanded = 6 << 30
)

type Compatibility struct {
	Target, LockSHA256, MinOS, Launcher, Python, PostgreSQL, Extensions, Temporal, SDK, ApplicationSchema, TemporalSchema, VisibilitySchema, Worker, Workflow, PayloadReader string
}

type File struct {
	Mode   string
	Size   int64
	SHA256 string
}

type Manifest struct {
	Schema                              int
	Release, MinimumSafe                int64
	Build, Artifact, SHA256, SBOMDigest string
	Bytes, Expanded                     int64
	Requires                            Compatibility
	Files                               map[string]File
}

func digest(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }

func hashOK(s string) bool {
	b, e := hex.DecodeString(s)
	return e == nil && len(b) == 32 && strings.ToLower(s) == s
}

// Require the single canonical Go JSON representation. Unknown, duplicate,
// missing and case-aliased fields cannot survive a round trip.
func decode(b []byte, v any) bool {
	if json.Unmarshal(b, v) != nil {
		return false
	}
	out, e := json.Marshal(v)
	return e == nil && bytes.Equal(out, b)
}

func (m Manifest) valid(p policy) bool {
	c := m.Requires
	for _, s := range []string{c.MinOS, c.Launcher, c.Python, c.PostgreSQL, c.Extensions, c.Temporal, c.SDK, c.ApplicationSchema, c.TemporalSchema, c.VisibilitySchema, c.Worker, c.Workflow, c.PayloadReader, m.Build} {
		if s == "" || len(s) > 128 {
			return false
		}
	}
	var total int64
	for _, file := range m.Files {
		if file.Size < 0 || file.Size > maxExpanded-total || !hashOK(file.SHA256) {
			return false
		}
		total += file.Size
	}
	return m.Schema == 2 && total == m.Expanded && m.Release == p.release && m.Build == p.build && m.MinimumSafe > 0 && m.MinimumSafe <= m.Release &&
		c == p.compat && c.Target == "macos-arm64" && hashOK(c.LockSHA256) && hashOK(m.SBOMDigest) &&
		m.Artifact == "runtime.zip" && hashOK(m.SHA256) && m.Bytes > 0 && m.Bytes <= maxPackage && m.Expanded > 0 && m.Expanded <= maxExpanded && len(m.Files) > 0 && len(m.Files) <= 10000
}

var portable = regexp.MustCompile("^[a-zA-Z0-9_+.@/-]+$")

func inspect(ctx context.Context, f *os.File, m Manifest) error {
	// Limit the central directory before the ZIP reader allocates entries.
	// Only a single-disk, comment-free ZIP32 runtime is supported.
	var end [22]byte
	if _, e := f.ReadAt(end[:], m.Bytes-22); e != nil {
		return invalid
	}
	le := binary.LittleEndian
	size, offset := le.Uint32(end[12:]), le.Uint32(end[16:])
	if le.Uint32(end[:]) != 0x06054b50 || le.Uint32(end[4:]) != 0 ||
		int(le.Uint16(end[8:])) != len(m.Files) || int(le.Uint16(end[10:])) != len(m.Files) ||
		size > 8<<20 || int64(offset)+int64(size) != m.Bytes-22 || le.Uint16(end[20:]) != 0 {
		return invalid
	}
	z, e := zip.NewReader(f, m.Bytes)
	if e != nil || len(z.File) != len(m.Files) {
		return invalid
	}
	seen := map[string]bool{}
	var total int64
	for _, entry := range z.File {
		name := entry.Name
		key := strings.ToLower(name)
		mode := entry.Mode()
		if !fs.ValidPath(name) || name == "." || len(name) > 512 || !portable.MatchString(name) || seen[key] || !mode.IsRegular() || entry.Flags&1 != 0 {
			return invalid
		}
		item := m.Files[name]
		if uint64(item.Size) != entry.UncompressedSize64 || !(mode == 0644 && item.Mode == "0644" || mode == 0755 && item.Mode == "0755") {
			return invalid
		}
		seen[key] = true
		if entry.UncompressedSize64 > uint64(m.Expanded-total) {
			return invalid
		}
		total += int64(entry.UncompressedSize64)
		if ctx.Err() != nil {
			return interrupted
		}
		r, e := entry.Open()
		if e != nil {
			return invalid
		}
		h := sha256.New()
		n, e := io.Copy(h, io.LimitReader(limitedReader{ctx, r}, int64(entry.UncompressedSize64)+1))
		r.Close()
		if e != nil || hex.EncodeToString(h.Sum(nil)) != item.SHA256 || uint64(n) != entry.UncompressedSize64 {
			return invalid
		}
	}
	for name := range seen {
		for i, c := range name {
			if c == '/' && seen[name[:i]] {
				return invalid
			}
		}
	}
	if total != m.Expanded {
		return invalid
	}
	return nil
}
