package host

import (
	"context"
	"encoding/binary"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
)

func osOutput(path string, args ...string) string {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, path, args...)
	cmd.Env = []string{"LC_ALL=C", "PATH=/usr/bin:/bin"}
	out, err := cmd.Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(out))
}

func observe(f *Facts) {
	f.Version = osOutput("/usr/bin/sw_vers", "-productVersion")
	if f.Process == "arm64" {
		f.Native, f.Translation = "arm64", "native"
	} else if f.Process == "x86_64" {
		translated, err := syscall.SysctlUint32("sysctl.proc_translated")
		if translated == 1 && err == nil {
			f.Native, f.Translation = "arm64", "translated"
		} else if err == nil || errors.Is(err, syscall.ENOENT) {
			f.Native, f.Translation = "x86_64", "native"
		}
	}
	// BSD Sysctl drops one trailing NUL from a binary value.
	if raw, err := syscall.Sysctl("hw.memsize"); err == nil && (len(raw) == 7 || len(raw) == 8) {
		var bytes [8]byte
		copy(bytes[:], raw)
		size := binary.LittleEndian.Uint64(bytes[:])
		f.RAM = &size
	}
	f.Available = memoryEstimate(osOutput("/usr/bin/vm_stat"))
	home, err := os.UserHomeDir()
	if err == nil {
		inspectState(f, home)
	}
}

// Free plus inactive pages is an estimate, never a reservation or admission limit.
func memoryEstimate(text string) *uint64 {
	lines := strings.Split(text, "\n")
	_, size, ok := strings.Cut(lines[0], "page size of ")
	if !ok {
		return nil
	}
	page, err := strconv.ParseUint(strings.SplitN(size, " ", 2)[0], 10, 32)
	if err != nil || page == 0 {
		return nil
	}
	counts := map[string]uint64{}
	for _, line := range lines[1:] {
		name, s, _ := strings.Cut(line, ":")
		if name != "Pages free" && name != "Pages inactive" {
			continue
		}
		n, err := strconv.ParseUint(strings.TrimSuffix(strings.TrimSpace(s), "."), 10, 64)
		if err != nil {
			return nil
		}
		counts[name] = n
	}
	if len(counts) != 2 {
		return nil
	}
	total := (counts["Pages free"] + counts["Pages inactive"]) * page
	return &total
}

func owned(info os.FileInfo) bool {
	st, ok := info.Sys().(*syscall.Stat_t)
	return ok && int(st.Uid) == os.Geteuid()
}

// Inspect metadata only. Never read a journal or follow a managed symlink.
func inspectState(f *Facts, home string) {
	if !filepath.IsAbs(home) || filepath.Clean(home) != home || home == "/" {
		return
	}
	parent := home
	for i, part := range []string{"", "Library", "Application Support", "MemoryCurator", "state", "installation.json"} {
		path := filepath.Join(parent, part)
		info, err := os.Lstat(path)
		if errors.Is(err, os.ErrNotExist) && i > 0 {
			f.Installation = "absent"
			if i > 3 {
				f.Installation = "incomplete"
			}
			break
		}
		if err != nil {
			return
		}
		if !owned(info) || info.Mode()&os.ModeSymlink != 0 || (i >= 3 && info.Mode().Perm()&0077 != 0) {
			f.Installation = "unsafe"
			return
		}
		if i == 5 {
			f.Installation = "incomplete"
			if info.Mode().IsRegular() && info.Size() > 0 {
				f.Installation = "present_unverified"
			}
			break
		}
		if !info.IsDir() {
			f.Installation = "unsafe"
			return
		}
		parent = path
	}
	writable := syscall.Access(parent, 3) == nil // W_OK | X_OK, no test file
	f.Writable = &writable
	var stat syscall.Statfs_t
	if syscall.Statfs(parent, &stat) == nil {
		free := stat.Bavail * uint64(stat.Bsize)
		f.Disk = &free
	}
}
