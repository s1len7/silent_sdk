// OS 독립 파일시스템 유틸과 패널 행 포맷의 정본.
// tools/m11/internal/fs/fs.go와 internal/ui/ui.go의 동작을 TypeScript로 옮겼다.

import * as fs from "node:fs";
import * as path from "node:path";
import { FORMAT, LABELS, LAYOUT } from "./config.ts";

export type SortMode = "name" | "ext" | "size" | "date" | "none";

export interface Entry {
  name: string;
  path: string;
  isDir: boolean;
  isSymlink: boolean;
  isUp: boolean;
  hidden: boolean;
  size: number;
  mtime: Date;
}

export interface ListOptions {
  showHidden?: boolean;
  includeParent?: boolean;
  sort?: SortMode;
  reverse?: boolean;
}

export interface EntryRow {
  mark: string;
  name: string;
  ext: string;
  size: string;
  time: string;
  nameField: string;
  extField: string;
  sizeField: string;
  timeField: string;
  text: string;
}

const COMBINING_MARK = /\p{Mark}/u;

function isWideCodePoint(cp: number): boolean {
  return (
    cp >= 0x1100 &&
    (cp <= 0x115f ||
      cp === 0x2329 ||
      cp === 0x232a ||
      (cp >= 0x2e80 && cp <= 0xa4cf && cp !== 0x303f) ||
      (cp >= 0xac00 && cp <= 0xd7a3) ||
      (cp >= 0xf900 && cp <= 0xfaff) ||
      (cp >= 0xfe30 && cp <= 0xfe4f) ||
      (cp >= 0xff00 && cp <= 0xff60) ||
      (cp >= 0xffe0 && cp <= 0xffe6) ||
      (cp >= 0x1f300 && cp <= 0x1f64f) ||
      (cp >= 0x1f900 && cp <= 0x1f9ff) ||
      (cp >= 0x20000 && cp <= 0x3fffd))
  );
}

// 터미널 표시 폭(동아시아 넓은 문자 2, 결합 문자 0).
export function displayWidth(text: string): number {
  let width = 0;
  for (const ch of text) {
    if (COMBINING_MARK.test(ch)) {
      continue;
    }
    width += isWideCodePoint(ch.codePointAt(0) ?? 0) ? 2 : 1;
  }
  return width;
}

export function truncateDisplay(text: string, maxWidth: number): string {
  if (maxWidth <= 0) {
    return "";
  }
  if (displayWidth(text) <= maxWidth) {
    return text;
  }
  const limit = maxWidth - displayWidth(FORMAT.ellipsis);
  let out = "";
  let width = 0;
  for (const ch of text) {
    const w = COMBINING_MARK.test(ch) ? 0 : isWideCodePoint(ch.codePointAt(0) ?? 0) ? 2 : 1;
    if (width + w > limit) {
      break;
    }
    out += ch;
    width += w;
  }
  return out + FORMAT.ellipsis;
}

export function padEndDisplay(text: string, width: number): string {
  const pad = width - displayWidth(text);
  return pad > 0 ? text + " ".repeat(pad) : text;
}

export function padStartDisplay(text: string, width: number): string {
  const pad = width - displayWidth(text);
  return pad > 0 ? " ".repeat(pad) + text : text;
}

export function splitExt(name: string): { base: string; ext: string } {
  const idx = name.lastIndexOf(".");
  if (idx <= 0) {
    return { base: name, ext: "" };
  }
  return { base: name.slice(0, idx), ext: name.slice(idx + 1) };
}

// ui.go formatDateTime("06-01-02 15:04")와 같은 YY-MM-DD HH:mm 형식.
export function formatDateTime(date: Date): string {
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) {
    return "";
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getFullYear() % 100)}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function formatSize(bytes: number): string {
  const n = Number.isFinite(bytes) ? Math.max(0, Math.trunc(bytes)) : 0;
  const base = FORMAT.sizeUnitBase;
  if (n < base) {
    return String(n);
  }
  let value = n / base;
  let unitIndex = 0;
  while (value >= base && unitIndex < FORMAT.sizeUnits.length - 1) {
    value /= base;
    unitIndex++;
  }
  let rounded = Number(value.toFixed(FORMAT.sizeDecimals));
  if (rounded >= base && unitIndex < FORMAT.sizeUnits.length - 1) {
    rounded = Number((rounded / base).toFixed(FORMAT.sizeDecimals));
    unitIndex++;
  }
  return `${rounded}${FORMAT.sizeUnits[unitIndex]}`;
}

function fixedRowColumns(): number {
  return (
    LAYOUT.markWidth +
    LAYOUT.extWidth +
    LAYOUT.sizeWidth +
    LAYOUT.timeWidth +
    LAYOUT.columnGap * 3
  );
}

function nameColumnWidth(width: number): number {
  let nameW = width - fixedRowColumns();
  if (nameW > LAYOUT.nameMaxWidth) {
    nameW = LAYOUT.nameMaxWidth;
  }
  if (nameW < LAYOUT.nameMinWidth) {
    nameW = LAYOUT.nameMinWidth;
  }
  return nameW;
}

function gap(): string {
  return " ".repeat(LAYOUT.columnGap);
}

// ui.go renderCell과 같은 열 구성: 선택표시 이름 확장자 크기 날짜시각.
export function formatEntry(
  entry: Entry,
  width: number,
  options: { selected?: boolean } = {},
): EntryRow {
  const safeWidth = Math.max(0, Math.trunc(width));
  const mark = options.selected ? FORMAT.selectedMark : FORMAT.unselectedMark;
  const parts = entry.isUp ? { base: FORMAT.upDirName, ext: "" } : splitExt(entry.name);
  const nameW = nameColumnWidth(safeWidth);
  const name = truncateDisplay(parts.base, nameW);
  const ext = truncateDisplay(entry.isUp ? "" : parts.ext.toUpperCase(), LAYOUT.extWidth);
  const size = entry.isUp
    ? FORMAT.upDirLabel
    : entry.isDir
      ? FORMAT.subDirLabel
      : formatSize(entry.size);
  const time = formatDateTime(entry.mtime);

  const nameField = padEndDisplay(name, nameW);
  const extField = padEndDisplay(ext, LAYOUT.extWidth);
  const sizeField = padStartDisplay(size, LAYOUT.sizeWidth);
  const timeField = padEndDisplay(time, LAYOUT.timeWidth);
  const raw =
    padEndDisplay(mark, LAYOUT.markWidth) +
    nameField +
    gap() +
    extField +
    gap() +
    sizeField +
    gap() +
    timeField;
  const text = padEndDisplay(truncateDisplay(raw, safeWidth), safeWidth);

  return { mark, name, ext, size, time, nameField, extField, sizeField, timeField, text };
}

export function formatHeader(width: number): string {
  const safeWidth = Math.max(0, Math.trunc(width));
  const nameW = nameColumnWidth(safeWidth);
  const raw =
    padEndDisplay("", LAYOUT.markWidth) +
    padEndDisplay(LABELS.headerName, nameW) +
    gap() +
    padEndDisplay(LABELS.headerExt, LAYOUT.extWidth) +
    gap() +
    padStartDisplay(LABELS.headerSize, LAYOUT.sizeWidth) +
    gap() +
    padEndDisplay(LABELS.headerModified, LAYOUT.timeWidth);
  return padEndDisplay(truncateDisplay(raw, safeWidth), safeWidth);
}

function compareNames(a: string, b: string): number {
  const an = a.toLowerCase();
  const bn = b.toLowerCase();
  return an < bn ? -1 : an > bn ? 1 : 0;
}

function compareEntries(a: Entry, b: Entry, sort: SortMode, reverse: boolean): number {
  // 디렉터리는 정렬 방향과 무관하게 파일보다 먼저 온다(ui.go/fs.go와 같음).
  if (a.isDir !== b.isDir) {
    return a.isDir ? -1 : 1;
  }
  if (sort === "none") {
    return 0;
  }
  let cmp = 0;
  switch (sort) {
    case "ext": {
      const ea = splitExt(a.name).ext;
      const eb = splitExt(b.name).ext;
      cmp = ea < eb ? -1 : ea > eb ? 1 : 0;
      break;
    }
    case "size":
      cmp = a.size - b.size;
      break;
    case "date":
      cmp = a.mtime.getTime() - b.mtime.getTime();
      break;
    default:
      cmp = compareNames(a.name, b.name);
  }
  if (cmp === 0) {
    cmp = compareNames(a.name, b.name);
  }
  return reverse ? -cmp : cmp;
}

export function listDir(dir: string, options: ListOptions = {}): Entry[] {
  const root = path.resolve(dir);
  const showHidden = options.showHidden ?? false;
  const includeParent = options.includeParent ?? true;
  const sort = options.sort ?? "name";
  const reverse = options.reverse ?? false;

  const dirents = fs.readdirSync(root, { withFileTypes: true });
  const entries: Entry[] = [];
  const parent = path.dirname(root);
  if (includeParent && parent !== root) {
    let mtime = new Date(0);
    try {
      mtime = fs.statSync(parent).mtime;
    } catch {
      // 부모 통계를 못 읽어도 항목은 표시한다.
    }
    entries.push({
      name: FORMAT.upDirName,
      path: parent,
      isDir: true,
      isSymlink: false,
      isUp: true,
      hidden: false,
      size: 0,
      mtime,
    });
  }

  for (const dirent of dirents) {
    const name = dirent.name;
    const hidden = name.startsWith(".");
    if (hidden && !showHidden) {
      continue;
    }
    const full = path.join(root, name);
    let stat: fs.Stats;
    try {
      stat = fs.lstatSync(full);
    } catch {
      continue;
    }
    const isSymlink = stat.isSymbolicLink();
    let isDir = stat.isDirectory();
    if (isSymlink) {
      try {
        isDir = fs.statSync(full).isDirectory();
      } catch {
        isDir = false;
      }
    }
    entries.push({
      name,
      path: full,
      isDir,
      isSymlink,
      isUp: false,
      hidden,
      size: isDir ? 0 : stat.size,
      mtime: stat.mtime,
    });
  }

  const hasUp = entries.length > 0 && entries[0].isUp;
  const head = hasUp ? entries.slice(0, 1) : [];
  const body = (hasUp ? entries.slice(1) : entries).sort((a, b) =>
    compareEntries(a, b, sort, reverse),
  );
  return [...head, ...body];
}

function statIfExists(target: string): fs.Stats | null {
  try {
    return fs.lstatSync(target);
  } catch {
    return null;
  }
}

function copyDirContents(source: string, dest: string): void {
  for (const dirent of fs.readdirSync(source, { withFileTypes: true })) {
    const sp = path.join(source, dirent.name);
    const dp = path.join(dest, dirent.name);
    const stat = fs.lstatSync(sp);
    if (stat.isDirectory()) {
      fs.mkdirSync(dp, { recursive: true });
      copyDirContents(sp, dp);
    } else if (stat.isSymbolicLink()) {
      if (statIfExists(dp)) {
        fs.rmSync(dp, { recursive: true, force: true });
      }
      fs.symlinkSync(fs.readlinkSync(sp), dp);
    } else {
      fs.copyFileSync(sp, dp);
      try {
        fs.chmodSync(dp, stat.mode);
      } catch {
        // Windows 등 chmod가 제한된 환경은 무시한다.
      }
    }
  }
}

// src를 destDir/basename(src)로 복사한다. 파일은 덮어쓰고 디렉터리는 내용을 합친다.
export function copyEntry(src: string, destDir: string): string {
  const source = path.resolve(src);
  const destRoot = path.resolve(destDir);
  const dest = path.join(destRoot, path.basename(source));
  if (source === dest) {
    throw new Error(`source and destination are identical: ${src}`);
  }
  const stat = fs.lstatSync(source);
  if (stat.isDirectory()) {
    if (destRoot === source || destRoot.startsWith(source + path.sep)) {
      throw new Error(`cannot copy a directory into itself: ${src}`);
    }
    const existing = statIfExists(dest);
    if (existing && !existing.isDirectory()) {
      throw new Error(`destination exists and is not a directory: ${dest}`);
    }
    fs.mkdirSync(dest, { recursive: true });
    copyDirContents(source, dest);
    return dest;
  }
  fs.mkdirSync(destRoot, { recursive: true });
  if (stat.isSymbolicLink()) {
    if (statIfExists(dest)) {
      fs.rmSync(dest, { recursive: true, force: true });
    }
    fs.symlinkSync(fs.readlinkSync(source), dest);
    return dest;
  }
  fs.copyFileSync(source, dest);
  try {
    fs.chmodSync(dest, stat.mode);
  } catch {
    // chmod 미지원 환경은 무시한다.
  }
  return dest;
}

function isSameOrInside(parent: string, candidate: string): boolean {
  return candidate === parent || candidate.startsWith(parent + path.sep);
}

// src를 destDir/basename(src)로 옮긴다. 다른 볼륨이면 복사 후 삭제한다.
export function moveEntry(src: string, destDir: string): string {
  const source = path.resolve(src);
  const destRoot = path.resolve(destDir);
  const dest = path.join(destRoot, path.basename(source));
  if (source === dest) {
    throw new Error(`source and destination are identical: ${src}`);
  }
  const stat = fs.lstatSync(source);
  if (stat.isDirectory() && isSameOrInside(source, destRoot)) {
    throw new Error(`cannot move a directory into itself: ${src}`);
  }
  fs.mkdirSync(destRoot, { recursive: true });
  try {
    fs.renameSync(source, dest);
    return dest;
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "EXDEV") {
      throw err;
    }
  }
  copyEntry(source, destRoot);
  deleteEntry(source);
  return dest;
}

export function deleteEntry(target: string): void {
  const resolved = path.resolve(target);
  if (parentDir(resolved) === resolved) {
    throw new Error(`refusing to delete filesystem root: ${target}`);
  }
  fs.rmSync(resolved, { recursive: true, force: false });
}

export function parentDir(dir: string): string {
  return path.dirname(path.resolve(dir));
}

// base 바로 아래의 단일 이름만 허용한다. 경로 구분자·상위 참조·절대 경로는 거부한다.
export function safeJoin(base: string, name: string): string {
  if (
    !name ||
    name === "." ||
    name === ".." ||
    name.includes("/") ||
    name.includes("\\") ||
    name.includes("\0") ||
    path.isAbsolute(name)
  ) {
    throw new Error(`invalid name: ${JSON.stringify(name)}`);
  }
  const root = path.resolve(base);
  const out = path.resolve(root, name);
  const rel = path.relative(root, out);
  if (rel === "" || rel.startsWith("..") || path.isAbsolute(rel)) {
    throw new Error(`path escapes base directory: ${name}`);
  }
  return out;
}
