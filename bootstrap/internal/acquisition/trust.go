package acquisition

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"time"

	tm "github.com/theupdateframework/go-tuf/v2/metadata/trustedmetadata"
)

// One private history per distribution channel. Never import this record from a kit.
type checkpoint struct {
	Anchor                  string
	Roots                   [][]byte
	Versions, References    [3]int64
	Digests                 [3]string
	Release, Floor, Checked int64
	Build                   string
	Cached                  map[string][]byte
}

func load(ctx context.Context, dir *os.Root, p policy) (checkpoint, error) {
	var h checkpoint
	b, e := read(ctx, local{dir}, "history.json", 32<<20)
	if e == missing {
		return checkpoint{Anchor: digest(p.root)}, nil
	}
	if e != nil || !decode(b, &h) || h.Anchor != digest(p.root) || len(h.Roots) > 16 || h.Checked > time.Now().Unix() {
		return h, invalid
	}
	return h, nil
}

func (h *checkpoint) save(dir *os.Root) error {
	h.Checked = time.Now().Unix()
	b, e := json.Marshal(h)
	if e != nil || len(b) > 32<<20 {
		return storage
	}
	const tmp = "history.tmp"
	if e = dir.Remove(tmp); e != nil && !os.IsNotExist(e) {
		return storage
	}
	f, e := dir.OpenFile(tmp, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if e != nil {
		return storage
	}
	_, e = f.Write(b)
	if e == nil {
		e = f.Sync()
	}
	closeErr := f.Close()
	if e != nil || closeErr != nil || dir.Rename(tmp, "history.json") != nil {
		return storage
	}
	return syncDir(dir)
}

type cached map[string][]byte

// The library owns trust transitions. All inputs are size-limited before parsing.
// Persist each accepted version before requesting the next role.
func verify(ctx context.Context, dir *os.Root, p policy, h *checkpoint, s source) (result Manifest, err error) {
	// Treat malformed third-party metadata parser failures as a hard stop.
	defer func() {
		if recover() != nil {
			result = Manifest{}
			err = invalid
		}
	}()
	chain, e := tm.New(p.root)
	if e != nil {
		return result, invalid
	}
	for _, b := range h.Roots {
		if _, e = chain.UpdateRoot(b); e != nil {
			return result, invalid
		}
	}
	if s != nil {
		for {
			name := fmt.Sprintf("%d.root.json", chain.Root.Signed.Version+1)
			b, e := read(ctx, s, name, maxMetadata)
			if e == missing {
				break
			}
			if e != nil {
				return result, e
			}
			if len(h.Roots) >= 16 {
				return result, invalid
			}
			if _, e = chain.UpdateRoot(b); e != nil {
				return result, invalid
			}
			h.Roots = append(h.Roots, b)
			h.Cached = nil
			if e = h.save(dir); e != nil {
				return result, e
			}
		}
	}
	files := cached{}
	for i, name := range []string{"timestamp.json", "snapshot.json", "targets.json", "manifest.json"} {
		b := h.Cached[name]
		if s != nil {
			b, e = read(ctx, s, name, maxMetadata)
			if e != nil {
				return result, e
			}
		}
		if len(b) == 0 || len(b) > maxMetadata {
			return result, invalid
		}
		files[name] = b
		var v int64
		switch i {
		case 0:
			x, e := chain.UpdateTimestamp(b)
			if e != nil {
				return result, invalid
			}
			v = x.Signed.Version
			ref := x.Signed.Meta["snapshot.json"]
			if ref == nil || ref.Version < 1 || ref.Version < max(h.Versions[1], h.References[1]) || len(ref.Hashes["sha256"]) != 32 || ref.Length <= 0 || ref.Length > maxMetadata {
				return result, invalid
			}
			h.References[1] = ref.Version
		case 1:
			x, e := chain.UpdateSnapshot(b, false)
			if e != nil {
				return result, invalid
			}
			v = x.Signed.Version
			ref := x.Signed.Meta["targets.json"]
			if ref == nil || ref.Version < 1 || ref.Version < max(h.Versions[2], h.References[2]) || len(ref.Hashes["sha256"]) != 32 || ref.Length <= 0 || ref.Length > maxMetadata {
				return result, invalid
			}
			h.References[2] = ref.Version
		case 2:
			x, e := chain.UpdateTargets(b)
			if e != nil || x.Signed.Delegations != nil {
				return result, invalid
			}
			v = x.Signed.Version
		case 3:
			targets := chain.Targets["targets"].Signed.Targets
			info := targets[name]
			if info == nil || len(info.Hashes["sha256"]) != 32 || info.VerifyLengthHashes(b) != nil || !decode(b, &result) || !result.valid(p) {
				return Manifest{}, invalid
			}
			artifact := targets[result.Artifact]
			if artifact == nil || artifact.Length != result.Bytes || fmt.Sprintf("%x", []byte(artifact.Hashes["sha256"])) != result.SHA256 {
				return Manifest{}, invalid
			}
			if result.Release < h.Release || result.Release < h.Floor || result.MinimumSafe < h.Floor || result.Release == h.Release && h.Build != digest(b) {
				return Manifest{}, invalid
			}
			h.Release, h.Floor, h.Build = result.Release, result.MinimumSafe, digest(b)
			h.Cached = files
			return result, h.save(dir)
		}
		if v < 1 || v < h.Versions[i] || v == h.Versions[i] && digest(b) != h.Digests[i] {
			return result, invalid
		}
		if v > h.Versions[i] {
			h.Versions[i], h.Digests[i] = v, digest(b)
			h.Cached = nil
			if e = h.save(dir); e != nil {
				return result, e
			}
		}
	}
	return result, invalid
}
