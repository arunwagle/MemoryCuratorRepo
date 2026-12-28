// Native preflight and signed installation dispatch.
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	"github.com/arunwagle/MemoryCuratorRepo/bootstrap/internal/host"
)

const usage = "Usage: memory-curator probe [--json] | local setup|start --json"

func run(args []string, stdout, stderr io.Writer) int {
	if len(args) == 3 && args[0] == "local" && (args[1] == "setup" || args[1] == "start") && args[2] == "--json" {
		return local(stdout)
	}
	if len(args) == 1 && (args[0] == "--help" || args[0] == "-h") {
		fmt.Fprintln(stdout, usage)
		return 0
	}
	if (len(args) != 1 && len(args) != 2) || args[0] != "probe" || (len(args) == 2 && args[1] != "--json") {
		fmt.Fprintln(stderr, usage)
		return 2
	}
	report := host.Probe()
	if err := json.NewEncoder(stdout).Encode(report); err != nil {
		return 1
	}
	if report.Status != "candidate" {
		return 3
	}
	return 0
}

func main() { os.Exit(run(os.Args[1:], os.Stdout, os.Stderr)) }
