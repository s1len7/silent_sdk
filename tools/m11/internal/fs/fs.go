package fs

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

// SortMode controls file ordering in a directory listing.
type SortMode int

const (
	SortNone SortMode = iota
	SortName
	SortExt
	SortSize
	SortDate
	SortColor
	SortExec
)

func (s SortMode) String() string {
	switch s {
	case SortName:
		return "Name"
	case SortExt:
		return "Ext"
	case SortSize:
		return "Size"
	case SortDate:
		return "Date"
	case SortColor:
		return "Color"
	case SortExec:
		return "Exec"
	default:
		return "None"
	}
}

// Entry represents one directory item displayed in m11.
type Entry struct {
	Name    string
	Path    string
	IsDir   bool
	IsExec  bool
	IsUp    bool
	IsDrive bool
	Size    int64
	ModTime time.Time
	Hidden  bool
}

// Ext returns the lowercase file extension without leading dot.
func (e Entry) Ext() string {
	if e.IsDir || e.IsUp {
		return ""
	}
	ext := filepath.Ext(e.Name)
	return strings.ToLower(strings.TrimPrefix(ext, "."))
}

// BaseName returns the filename without extension for display alignment.
func (e Entry) BaseName() string {
	if e.IsDir || e.IsUp {
		return e.Name
	}
	ext := filepath.Ext(e.Name)
	if ext == "" || ext == e.Name {
		return e.Name
	}
	return strings.TrimSuffix(e.Name, ext)
}

// List reads dir and returns entries sorted according to mode and reverse.
// Directories always appear before regular files, like the original.
func List(dir string, showHidden bool, mode SortMode, reverse bool) ([]Entry, error) {
	items, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}

	var entries []Entry
	parent := filepath.Dir(dir)
	if parent != dir {
		up := Entry{Name: "..", Path: parent, IsDir: true, IsUp: true}
		if info, err := os.Stat(parent); err == nil {
			up.ModTime = info.ModTime()
		}
		entries = append(entries, up)
	}

	for _, item := range items {
		name := item.Name()
		hidden := strings.HasPrefix(name, ".")
		if hidden && !showHidden {
			continue
		}
		info, err := item.Info()
		if err != nil {
			continue
		}
		isDir := info.IsDir()
		isExec := !isDir && isExecutable(name, info.Mode())
		entries = append(entries, Entry{
			Name:    name,
			Path:    filepath.Join(dir, name),
			IsDir:   isDir,
			IsExec:  isExec,
			Size:    info.Size(),
			ModTime: info.ModTime(),
			Hidden:  hidden,
		})
	}

	if mode == SortNone {
		head := 0
		if len(entries) > 0 && entries[0].IsUp {
			head = 1
		}
		body := entries[head:]
		sort.SliceStable(body, func(i, j int) bool {
			return body[i].IsDir && !body[j].IsDir
		})
		return entries, nil
	}

	head := 0
	if len(entries) > 0 && entries[0].IsUp {
		head = 1
	}
	body := entries[head:]
	sort.SliceStable(body, func(i, j int) bool {
		a, b := body[i], body[j]
		if a.IsDir != b.IsDir {
			return a.IsDir
		}
		var less bool
		switch mode {
		case SortExt:
			ea, eb := a.Ext(), b.Ext()
			if ea != eb {
				less = ea < eb
			} else {
				less = strings.ToLower(a.Name) < strings.ToLower(b.Name)
			}
		case SortSize:
			if a.Size != b.Size {
				less = a.Size < b.Size
			} else {
				less = strings.ToLower(a.Name) < strings.ToLower(b.Name)
			}
		case SortDate:
			if !a.ModTime.Equal(b.ModTime) {
				less = a.ModTime.Before(b.ModTime)
			} else {
				less = strings.ToLower(a.Name) < strings.ToLower(b.Name)
			}
		case SortColor:
			ca, cb := colorRank(a), colorRank(b)
			if ca != cb {
				less = ca < cb
			} else {
				less = strings.ToLower(a.Name) < strings.ToLower(b.Name)
			}
		case SortExec:
			if a.IsExec != b.IsExec {
				less = a.IsExec
			} else {
				less = strings.ToLower(a.Name) < strings.ToLower(b.Name)
			}
		default:
			less = strings.ToLower(a.Name) < strings.ToLower(b.Name)
		}
		if reverse {
			return !less
		}
		return less
	})

	return entries, nil
}

func isExecutable(name string, mode os.FileMode) bool {
	if mode&0o111 != 0 {
		return true
	}
	switch strings.ToLower(filepath.Ext(name)) {
	case ".exe", ".com", ".bat", ".cmd", ".ps1":
		return true
	default:
		return false
	}
}

// Copy copies a file or directory recursively to dstDir/basename(src).
func Copy(src, dstDir string) error {
	info, err := os.Stat(src)
	if err != nil {
		return err
	}
	dst := filepath.Join(dstDir, filepath.Base(src))
	if src == dst {
		return fmt.Errorf("source and destination are identical: %s", src)
	}
	if info.IsDir() {
		return copyDir(src, dst)
	}
	return copyFile(src, dst, info.Mode())
}

func copyDir(src, dst string) error {
	if err := os.MkdirAll(dst, 0o755); err != nil {
		return err
	}
	items, err := os.ReadDir(src)
	if err != nil {
		return err
	}
	for _, item := range items {
		sp := filepath.Join(src, item.Name())
		dp := filepath.Join(dst, item.Name())
		info, err := item.Info()
		if err != nil {
			return err
		}
		if info.IsDir() {
			if err := copyDir(sp, dp); err != nil {
				return err
			}
		} else {
			if err := copyFile(sp, dp, info.Mode()); err != nil {
				return err
			}
		}
	}
	return nil
}

func copyFile(src, dst string, mode os.FileMode) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()

	out, err := os.OpenFile(dst, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, mode)
	if err != nil {
		return err
	}
	if _, err := io.Copy(out, in); err != nil {
		_ = out.Close()
		return err
	}
	return out.Close()
}

// Move moves src into dstDir (falling back to copy+remove across volumes).
func Move(src, dstDir string) error {
	dst := filepath.Join(dstDir, filepath.Base(src))
	if src == dst {
		return fmt.Errorf("source and destination are identical: %s", src)
	}
	if err := os.Rename(src, dst); err == nil {
		return nil
	}
	if err := Copy(src, dstDir); err != nil {
		return err
	}
	return os.RemoveAll(src)
}

// Delete removes a file or directory recursively.
func Delete(target string) error {
	return os.RemoveAll(target)
}

// Rename renames src to newName within the same directory.
func Rename(src, newName string) error {
	if newName == "" || strings.ContainsAny(newName, `/\`) {
		return fmt.Errorf("invalid name: %q", newName)
	}
	dst := filepath.Join(filepath.Dir(src), newName)
	return os.Rename(src, dst)
}

// Mkdir creates a directory inside parentDir.
func Mkdir(parentDir, name string) error {
	if name == "" || strings.ContainsAny(name, `/\`) {
		return fmt.Errorf("invalid directory name: %q", name)
	}
	return os.MkdirAll(filepath.Join(parentDir, name), 0o755)
}

// colorRank는 확장자별 색상 그룹 순서다. Alt-B 색깔순 정렬에 쓴다.
func colorRank(e Entry) int {
	if e.IsDir {
		return 0
	}
	switch e.Ext() {
	case "exe", "com":
		return 1
	case "bat", "cmd":
		return 2
	case "doc", "txt", "md", "hlp":
		return 3
	default:
		return 4
	}
}
