//go:build !darwin

package host

// Other hosts never qualify at C03. Avoid inspecting any installation paths.
func observe(_ *Facts) {}
