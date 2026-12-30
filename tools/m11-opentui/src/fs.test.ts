import { describe, expect, test } from "bun:test";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import {
  copyEntry,
  deleteEntry,
  displayWidth,
  formatDateTime,
  formatEntry,
  formatHeader,
  formatSize,
  listDir,
  moveEntry,
  padEndDisplay,
  parentDir,
  safeJoin,
  splitExt,
  truncateDisplay,
  type Entry,
} from "./fs.ts";

function tempDir(): string {
  return fs.mkdtempSync(path.join(os.tmpdir(), "m11-opentui-test-"));
}

function makeEntry(overrides: Partial<Entry> = {}): Entry {
  return {
    name: "readme.md",
    path: "/tmp/readme.md",
    isDir: false,
    isSymlink: false,
    isUp: false,
    hidden: false,
    size: 1536,
    mtime: new Date(2026, 11, 31, 4, 21),
    ...overrides,
  };
}

describe("formatSize", () => {
  test("bytes below 1 KiB are plain integers", () => {
    expect(formatSize(0)).toBe("0");
    expect(formatSize(512)).toBe("512");
    expect(formatSize(1023)).toBe("1023");
  });

  test("scales with K/M/G/T and trims trailing .0", () => {
    expect(formatSize(1024)).toBe("1K");
    expect(formatSize(1536)).toBe("1.5K");
    expect(formatSize(10 * 1024)).toBe("10K");
    expect(formatSize(1024 * 1024)).toBe("1M");
    expect(formatSize(5 * 1024 * 1024 * 1024)).toBe("5G");
    expect(formatSize(1024 ** 4)).toBe("1T");
  });

  test("rounds up across unit boundary", () => {
    expect(formatSize(1024 * 1024 - 1)).toBe("1M");
  });
});

describe("splitExt / formatDateTime / width helpers", () => {
  test("splitExt mirrors Go splitExt (dot at index 0 is not an extension)", () => {
    expect(splitExt("readme.md")).toEqual({ base: "readme", ext: "md" });
    expect(splitExt(".gitignore")).toEqual({ base: ".gitignore", ext: "" });
    expect(splitExt("archive.tar.gz")).toEqual({ base: "archive.tar", ext: "gz" });
    expect(splitExt("noext")).toEqual({ base: "noext", ext: "" });
  });

  test("formatDateTime formats YY-MM-DD HH:mm", () => {
    expect(formatDateTime(new Date(2026, 11, 31, 4, 21))).toBe("26-12-31 04:21");
    expect(formatDateTime(new Date(2026, 0, 9, 15, 5))).toBe("26-01-09 15:05");
    expect(formatDateTime(new Date("invalid"))).toBe("");
  });

  test("displayWidth handles CJK wide characters and truncation", () => {
    expect(displayWidth("abc")).toBe(3);
    expect(displayWidth("파일")).toBe(4);
    expect(displayWidth("a한b")).toBe(4);
    expect(truncateDisplay("abcdef", 4)).toBe("abc…");
    expect(truncateDisplay("abcdef", 10)).toBe("abcdef");
    expect(displayWidth(truncateDisplay("한글파일", 5))).toBeLessThanOrEqual(5);
    expect(padEndDisplay("한", 4)).toBe("한  ");
  });
});

describe("formatEntry / formatHeader", () => {
  test("formats a file row to the exact panel width", () => {
    const row = formatEntry(makeEntry(), 58);
    expect(row.mark).toBe(" ");
    expect(row.name).toBe("readme");
    expect(row.ext).toBe("MD");
    expect(row.size).toBe("1.5K");
    expect(row.time).toBe("26-12-31 04:21");
    expect(displayWidth(row.text)).toBe(58);
    expect(row.text.startsWith(" readme")).toBe(true);
  });

  test("marks selected entries with *", () => {
    const row = formatEntry(makeEntry(), 58, { selected: true });
    expect(row.mark).toBe("*");
    expect(row.text.startsWith("*readme")).toBe(true);
  });

  test("dir and up entries use Mdir labels", () => {
    const dirRow = formatEntry(makeEntry({ name: "src", isDir: true, size: 0 }), 58);
    expect(dirRow.size).toBe("[ SubDir ]");
    expect(dirRow.ext).toBe("");
    expect(dirRow.text).toContain("[ SubDir ]");

    const upRow = formatEntry(
      makeEntry({ name: "..", isUp: true, isDir: true, path: "/tmp" }),
      58,
    );
    expect(upRow.name).toBe("..");
    expect(upRow.size).toBe("[ Up-Dir ]");
    expect(upRow.text).toContain("[ Up-Dir ]");
  });

  test("truncates long names with ellipsis and keeps width", () => {
    const row = formatEntry(makeEntry({ name: "a-very-long-file-name-that-overflows-example.md" }), 48);
    expect(displayWidth(row.text)).toBe(48);
    expect(row.name.endsWith("…")).toBe(true);
  });

  test("header has the same width as rows", () => {
    const header = formatHeader(58);
    expect(displayWidth(header)).toBe(58);
    expect(header).toContain("Name");
    expect(header).toContain("Size");
  });
});

describe("listDir", () => {
  test("sorts directories first and hides dotfiles by default", () => {
    const dir = tempDir();
    try {
      fs.writeFileSync(path.join(dir, "b.txt"), "b");
      fs.writeFileSync(path.join(dir, "a.md"), "a");
      fs.writeFileSync(path.join(dir, ".hidden"), "h");
      fs.mkdirSync(path.join(dir, "sub"));

      const entries = listDir(dir);
      expect(entries[0]!.isUp).toBe(true);
      expect(entries[0]!.name).toBe("..");
      expect(entries.slice(1).map((e) => e.name)).toEqual(["sub", "a.md", "b.txt"]);

      const withHidden = listDir(dir, { showHidden: true });
      expect(withHidden.some((e) => e.name === ".hidden")).toBe(true);

      const noParent = listDir(dir, { includeParent: false });
      expect(noParent.some((e) => e.isUp)).toBe(false);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  test("supports size/date/ext sorts and reverse keeps dirs first", () => {
    const dir = tempDir();
    try {
      fs.writeFileSync(path.join(dir, "small.txt"), "1");
      fs.writeFileSync(path.join(dir, "big.log"), "x".repeat(100));
      fs.mkdirSync(path.join(dir, "folder"));

      const bySize = listDir(dir, { sort: "size", includeParent: false });
      expect(bySize.map((e) => e.name)).toEqual(["folder", "small.txt", "big.log"]);

      const reversed = listDir(dir, { sort: "name", reverse: true, includeParent: false });
      expect(reversed[0]!.name).toBe("folder");
      expect(reversed.slice(1).map((e) => e.name)).toEqual(["small.txt", "big.log"]);

      const byExt = listDir(dir, { sort: "ext", includeParent: false });
      expect(byExt.map((e) => e.name)).toEqual(["folder", "big.log", "small.txt"]);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});

describe("copyEntry / moveEntry / deleteEntry", () => {
  test("copies file and directory recursively and rejects identical source", () => {
    const root = tempDir();
    try {
      const src = path.join(root, "src");
      const dst = path.join(root, "dst");
      fs.mkdirSync(path.join(src, "nested"), { recursive: true });
      fs.mkdirSync(dst);
      fs.writeFileSync(path.join(src, "a.txt"), "hello");
      fs.writeFileSync(path.join(src, "nested", "b.txt"), "world");

      const out = copyEntry(path.join(src, "a.txt"), dst);
      expect(out).toBe(path.join(dst, "a.txt"));
      expect(fs.readFileSync(out, "utf8")).toBe("hello");

      const dirOut = copyEntry(src, dst);
      expect(dirOut).toBe(path.join(dst, "src"));
      expect(fs.readFileSync(path.join(dirOut, "nested", "b.txt"), "utf8")).toBe("world");

      expect(() => copyEntry(path.join(src, "a.txt"), src)).toThrow(/identical/);
      expect(() => copyEntry(src, path.join(src, "nested"))).toThrow(/into itself/);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });

  test("moves file and directory, refusing move into itself", () => {
    const root = tempDir();
    try {
      const src = path.join(root, "src");
      const dst = path.join(root, "dst");
      fs.mkdirSync(src);
      fs.mkdirSync(dst);
      fs.writeFileSync(path.join(src, "m.txt"), "move me");
      fs.mkdirSync(path.join(src, "inner"));

      expect(moveEntry(path.join(src, "m.txt"), dst)).toBe(path.join(dst, "m.txt"));
      expect(fs.existsSync(path.join(src, "m.txt"))).toBe(false);
      expect(fs.readFileSync(path.join(dst, "m.txt"), "utf8")).toBe("move me");

      expect(() => moveEntry(path.join(src, "inner"), src)).toThrow(/identical/);
      expect(() => moveEntry(src, path.join(src, "inner"))).toThrow(/into itself/);
      expect(moveEntry(path.join(src, "inner"), dst)).toBe(path.join(dst, "inner"));
      expect(fs.existsSync(path.join(src, "inner"))).toBe(false);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });

  test("deletes files and directories and refuses filesystem root", () => {
    const root = tempDir();
    try {
      const target = path.join(root, "dir");
      fs.mkdirSync(target);
      fs.writeFileSync(path.join(target, "x.txt"), "x");
      deleteEntry(target);
      expect(fs.existsSync(target)).toBe(false);
      expect(() => deleteEntry(path.parse(root).root)).toThrow(/root/);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });
});

describe("parentDir / safeJoin", () => {
  test("parentDir returns parent and root stays root", () => {
    const root = path.parse(process.cwd()).root;
    expect(parentDir(path.join(root, "a", "b"))).toBe(path.join(root, "a"));
    expect(parentDir(root)).toBe(root);
  });

  test("safeJoin allows plain child names and rejects traversal", () => {
    const base = path.join(os.tmpdir(), "m11-safe-base");
    expect(safeJoin(base, "file.txt")).toBe(path.join(base, "file.txt"));
    expect(safeJoin(base, "한글.md")).toBe(path.join(base, "한글.md"));
    for (const bad of ["", ".", "..", "../x", "a/b", "a\\b", "/etc/passwd", "x\0y"]) {
      expect(() => safeJoin(base, bad)).toThrow();
    }
  });
});
