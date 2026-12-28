package acquisition

import (
	"crypto"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"testing"
	"time"

	"github.com/sigstore/sigstore/pkg/signature"
	m "github.com/theupdateframework/go-tuf/v2/metadata"
	tm "github.com/theupdateframework/go-tuf/v2/metadata/trustedmetadata"
)

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

type authority map[string]ed25519.PrivateKey

func keys(t *testing.T) authority {
	a := authority{}
	for _, r := range []string{"root", "targets", "snapshot", "timestamp"} {
		_, k, e := ed25519.GenerateKey(rand.Reader)
		must(t, e)
		a[r] = k
	}
	return a
}

func sign[R m.Roles](t *testing.T, x *m.Metadata[R], ks ...ed25519.PrivateKey) []byte {

	for _, k := range ks {
		s, e := signature.LoadSigner(k, crypto.Hash(0))
		must(t, e)
		_, e = x.Sign(s)
		must(t, e)
	}
	b, e := x.ToBytes(false)
	must(t, e)
	return b
}

func (a authority) root(t *testing.T, v int64, old ...ed25519.PrivateKey) []byte {
	r := m.Root(time.Now().Add(time.Hour))
	r.Signed.Version = v
	for role, k := range a {
		key, e := m.KeyFromPublicKey(k.Public())
		must(t, e)
		must(t, r.Signed.AddKey(key, role))
	}
	return sign(t, r, append(old, a["root"])...)
}

func link(b []byte, v int64) *m.MetaFiles {
	h := sha256.Sum256(b)
	return &m.MetaFiles{Version: v, Length: int64(len(b)), Hashes: m.Hashes{"sha256": h[:]}}
}

func (a authority) release(t *testing.T, v int64, expiry time.Time, manifest, body []byte) map[string][]byte {
	files := map[string][]byte{"manifest.json": manifest, "runtime.zip": body}
	targets := m.Targets(expiry)
	targets.Signed.Version = v
	for name, b := range files {
		f, e := m.TargetFile().FromBytes(name, b, "sha256")
		must(t, e)
		targets.Signed.Targets[name] = f
	}
	files["targets.json"] = sign(t, targets, a["targets"])
	snap := m.Snapshot(expiry)
	snap.Signed.Version = v
	snap.Signed.Meta["targets.json"] = link(files["targets.json"], v)
	files["snapshot.json"] = sign(t, snap, a["snapshot"])
	stamp := m.Timestamp(expiry)
	stamp.Signed.Version = v
	stamp.Signed.Meta["snapshot.json"] = link(files["snapshot.json"], v)
	files["timestamp.json"] = sign(t, stamp, a["timestamp"])
	return files
}

func TestOfflineChain(t *testing.T) {
	a, b := keys(t), keys(t)
	root := a.root(t, 1)
	r, e := tm.New(root)
	must(t, e)
	if _, e = r.UpdateRoot(b.root(t, 2)); e == nil {
		t.Fatal("unsigned rotation")
	}
	_, e = r.UpdateRoot(b.root(t, 2, a["root"]))
	must(t, e)
	expiry := time.Now().Add(time.Hour)
	f := b.release(t, 2, expiry, []byte("manifest"), []byte("body"))
	_, e = r.UpdateTimestamp(f["timestamp.json"])
	must(t, e)
	if _, e = r.UpdateTimestamp(b.release(t, 1, expiry, nil, nil)["timestamp.json"]); e == nil {
		t.Fatal("rollback")
	}
	_, e = r.UpdateSnapshot(f["snapshot.json"], false)
	must(t, e)
	x, e := r.UpdateTargets(f["targets.json"])
	must(t, e)
	if x.Signed.Targets["runtime.zip"].VerifyLengthHashes([]byte("fake")) == nil {
		t.Fatal("tamper")
	}
	r, e = tm.New(root)
	must(t, e)
	if _, e = r.UpdateTimestamp(a.release(t, 1, time.Now().Add(-time.Hour), nil, nil)["timestamp.json"]); e == nil {
		t.Fatal("expired")
	}
}
