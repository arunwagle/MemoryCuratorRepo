// Build-host verifier. It cannot execute or install a kit.
package main

import (
	"context"
	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/acquisition"
	"os"
)

func main() {
	c, ok := acquisition.Distribution()
	if !ok || len(os.Args) != 3 {
		os.Exit(2)
	}
	kit, e := os.OpenRoot(os.Args[1])
	if e != nil {
		panic(e)
	}
	defer kit.Close()
	cache, e := os.OpenRoot(os.Args[2])
	if e != nil {
		panic(e)
	}
	defer cache.Close()
	_, e = c.Acquire(context.Background(), acquisition.Request{Cache: cache, Kit: kit, Offline: true})
	if e != nil {
		panic(e)
	}
}
