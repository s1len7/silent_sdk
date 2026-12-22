package fs

import (
	"os"
	"path/filepath"
	"testing"
)

func TestListSortAndHidden(t *testing.T) {
	dir := t.TempDir()
	mustWrite := func(name, content string) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(dir, name), []byte(content), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.Mkdir(filepath.Join(dir, "subdir"), 0o755); err != nil {
		t.Fatal(err)
	}
	mustWrite(".hidden", "secret")
	mustWrite("b.txt", "123456")
	mustWrite("a.go", "1")

	entries, err := List(dir, false, SortName, false)
	if err != nil {
		t.Fatal(err)
	}
	for _, e := range entries {
		if e.Name == ".hidden" {
			t.Fatalf("expected hidden file to be excluded")
		}
	}

	entries, err = List(dir, true, SortSize, false)
	if err != nil {
		t.Fatal(err)
	}
	var names []string
	for _, e := range entries {
		if !e.IsUp {
			names = append(names, e.Name)
		}
	}
	// Dirs first, then ascending size: a.go (1), b.txt (6), .hidden (6)
	if len(names) != 4 || names[0] != "subdir" || names[1] != "a.go" {
		t.Fatalf("unexpected order: %v", names)
	}
}

func TestCopyMoveRenameMkdirDelete(t *testing.T) {
	root := t.TempDir()
	dstDir := filepath.Join(root, "dst")
	if err := Mkdir(root, "dst"); err != nil {
		t.Fatal(err)
	}
	src := filepath.Join(root, "hello.txt")
	if err := os.WriteFile(src, []byte("world"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := Copy(src, dstDir); err != nil {
		t.Fatal(err)
	}
	copied := filepath.Join(dstDir, "hello.txt")
	if err := Rename(copied, "renamed.txt"); err != nil {
		t.Fatal(err)
	}
	renamed := filepath.Join(dstDir, "renamed.txt")
	if err := Move(renamed, root); err != nil {
		t.Fatal(err)
	}
	moved := filepath.Join(root, "renamed.txt")
	if _, err := os.Stat(moved); err != nil {
		t.Fatalf("expected moved file to exist: %v", err)
	}
	if err := Delete(moved); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(moved); !os.IsNotExist(err) {
		t.Fatalf("expected deleted file to be gone")
	}
}
