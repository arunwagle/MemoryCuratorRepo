package installation

import (
	"bytes"
	"context"
	"encoding/json"
	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/acquisition"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
)

// Launch transfers only the two coordinator descriptors and the manifest.
// The supervisor runs in a separate session and replies once after probing.
func Launch(ctx context.Context, root *os.Root, result acquisition.Result) ([]byte, error) {
	session, err := Stage(ctx, root, result)
	if err != nil {
		return nil, err
	}
	defer session.Close()
	path := filepath.Join(root.Name(), "runtimes", session.journal.Candidate)
	exe := "python/bin/python3.12"
	if result.Manifest.Files[exe].Mode != "0755" {
		return nil, ErrHold
	}
	manifest, err := json.Marshal(result.Manifest)
	if err != nil {
		return nil, ErrHold
	}
	cmd := exec.Command(filepath.Join(path, exe), "-I", "-B", "-m", "memory_curator_engine.operations.lifecycle", root.Name())
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
	cmd.Dir = path
	cmd.Env = []string{"PATH=/usr/bin:/bin", "LC_ALL=C", "HOME=" + os.Getenv("HOME")}
	cmd.Stdin = bytes.NewReader(manifest)
	r, w, err := os.Pipe()
	if err != nil {
		return nil, ErrStorage
	}
	defer r.Close()
	cmd.Stdout = w
	err = session.handoff(root, cmd)
	w.Close()
	if err != nil {
		return nil, err
	}
	go func() { _ = cmd.Wait() }()
	if d, ok := ctx.Deadline(); ok {
		if r.SetReadDeadline(d) != nil {
			return nil, ErrHold
		}
	}
	var event json.RawMessage
	if json.NewDecoder(io.LimitReader(r, 8192)).Decode(&event) != nil {
		return nil, ErrHold
	}
	return event, nil
}
