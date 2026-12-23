//go:build windows

package fs

import (
	"fmt"
	"os"
	"syscall"
	"unsafe"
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

var (
	kernel32                 = syscall.NewLazyDLL("kernel32.dll")
	procGetVolumeInformation = kernel32.NewProc("GetVolumeInformationW")
)

// DriveLabel returns the volume label of a drive root (e.g. C:\ -> C_DRIVE).
func DriveLabel(root string) string {
	rootPtr, err := syscall.UTF16PtrFromString(root)
	if err != nil {
		return ""
	}
	label := make([]uint16, 256)
	r, _, _ := procGetVolumeInformation.Call(
		uintptr(unsafe.Pointer(rootPtr)),
		uintptr(unsafe.Pointer(&label[0])),
		uintptr(len(label)),
		0, 0, 0, 0, 0,
	)
	if r == 0 {
		return ""
	}
	return syscall.UTF16ToString(label)
}
