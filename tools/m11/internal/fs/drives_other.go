//go:build !windows

package fs

import "os"

// ListDrives returns useful root paths on non-Windows platforms.
func ListDrives() []string {
	roots := []string{"/"}
	if home, err := os.UserHomeDir(); err == nil && home != "/" {
		roots = append(roots, home)
	}
	return roots
}
