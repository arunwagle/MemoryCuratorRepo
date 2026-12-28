package main

import (
	"context"
	"encoding/json"
	"fmt"
	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/acquisition"
	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/host"
	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/installation"
	"io"
	"os"
	"path/filepath"
	"time"
)

func local(out io.Writer) int {
	fail := func() int {
		fmt.Fprintln(out, `{"schema_version":1,"state":"blocked","ready":false,"retryable":false,"reason_code":"release_unavailable","next_action":"install_verified_release"}`)
		return 3
	}
	controller, ok := acquisition.Distribution()
	if !ok {
		return fail()
	}
	facts := host.Probe()
	if facts.Status != "candidate" && facts.Status != "unverified" {
		return fail()
	}
	root, e := installation.Open()
	if e != nil {
		return fail()
	}
	defer root.Close()
	cache, e := installation.Cache(root)
	if e != nil {
		return fail()
	}
	defer cache.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Minute)
	defer cancel()
	request := acquisition.Request{Cache: cache, Offline: true}
	exe, e := os.Executable()
	if e != nil {
		return fail()
	}
	kit, e := os.OpenRoot(filepath.Join(filepath.Dir(exe), "offline-kit"))
	if e == nil {
		defer kit.Close()
		request.Kit = kit
	} else if !os.IsNotExist(e) {
		return fail()
	}
	verified, e := controller.Acquire(ctx, request)
	if e != nil {
		return fail()
	}
	raw, e := installation.Launch(ctx, root, verified)
	if e != nil {
		return fail()
	}
	var event struct {
		Ready     bool
		Retryable bool
	}
	if json.Unmarshal(raw, &event) != nil {
		return fail()
	}
	fmt.Fprintln(out, string(raw))
	if event.Ready {
		return 0
	}
	if event.Retryable {
		return 4
	}
	return 3
}
