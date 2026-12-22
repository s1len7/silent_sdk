//go:build windows

package fs

import (
	"fmt"
	"os"
)

// ListDrives returns available Windows drive roots (e.g., C:\, D:\).
func ListDrives() []string {
	var drives []string
	for ch := 'A'; ch <= 'Z'; ch++ {
		root := fmt.Sprintf("%c:\\", ch)
		if info, err := os.Stat(root); err == nil && info.IsDir() {
			drives = append(drives, root)
		}
	}
	if len(drives) == 0 {
		return []string{`C:\`}
	}
	return drives
}
