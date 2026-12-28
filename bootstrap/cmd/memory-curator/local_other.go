//go:build !darwin

package main

import (
	"fmt"
	"io"
)

func local(out io.Writer) int {
	fmt.Fprintln(out, `{"schema_version":1,"state":"blocked","ready":false,"retryable":false,"reason_code":"release_unavailable","next_action":"install_verified_release"}`)
	return 3
}
