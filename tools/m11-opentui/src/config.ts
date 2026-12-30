// 설정·레이아웃·표시 형식·문구의 정본.
// 기본값은 tools/m11/internal/config/config.go의 Default()와
// tools/m11/internal/config/mcfg.go의 OriginalConfig 구조를 옮긴 것이다.

import type { Action } from "./keymap.ts";

export interface AgentSlot {
  key: string;
  label: string;
  command: string;
}

export interface M11Config {
  showHidden: boolean;
  editor: string;
  agents: AgentSlot[];
  qcd: string[];
}

export const QCD_SLOT_COUNT = 10;

export function defaultEditor(platform: string = process.platform): string {
  return platform === "win32" ? "notepad" : "vi";
}

// config.go Default()와 같은 값: F2~F9 에이전트 슬롯과 명령.
export function defaultConfig(platform: string = process.platform): M11Config {
  const editor = defaultEditor(platform);
  return {
    showHidden: false,
    editor,
    agents: [
      { key: "f2", label: "2CPlay", command: "cline {files}" },
      { key: "f3", label: "3EDIT", command: "" },
      { key: "f4", label: "4VVIEW", command: `${editor} {file}` },
      { key: "f5", label: "5Virus", command: "devin -p --prompt-file {file}" },
      { key: "f6", label: "6SAN", command: "junie" },
      { key: "f7", label: "7pctools", command: "codex" },
      { key: "f8", label: "8HELP", command: "claude" },
      { key: "f9", label: "9Defrag", command: "" },
    ],
    qcd: new Array<string>(QCD_SLOT_COUNT).fill(""),
  };
}

// mcfg.go ParseOriginal이 읽는 원본 M.CFG 구조 상수. PoC에서는 아직 읽지 않는다.
export const MCFG_SCHEMA = {
  header: [0x03, 0x4d, 0x33, 0x1a] as const,
  minSize: 0x0a79,
  extensionSlots: 81,
  extensionRecordBytes: 4,
  colorSlotCount: 14,
  paletteEntries: 16,
  paletteBytes: 48,
  paletteFlagOffset: 0x0030,
  colorsOffset: 0x0259,
  extensionsOffset: 0x032c,
  paletteOffset: 0x0a79,
} as const;

// 패널 표시 폭·여백. 색은 theme.ts, 문구는 LABELS에만 둔다.
export const LAYOUT = {
  panelCount: 2,
  panelBorderCols: 2,
  minTerminalWidth: 40,
  minTerminalHeight: 12,
  markWidth: 1,
  columnGap: 1,
  extWidth: 4,
  sizeWidth: 10,
  timeWidth: 14,
  nameMinWidth: 6,
  nameMaxWidth: 30,
  listAreaMinRows: 3,
  // 상단 경로 1 + 패널 테두리 위/아래 2 + 열 머리글 1 + 상태줄 1 + 펑션키 메뉴 1
  chromeRows: 6,
  modalMaxWidth: 72,
  modalMinWidth: 30,
  modalMargin: 6,
  modalPaddingX: 2,
  modalPaddingY: 1,
  modalBodyMarginY: 1,
  modalZIndex: 10,
} as const;

export const FORMAT = {
  sizeUnitBase: 1024,
  sizeUnits: ["K", "M", "G", "T"] as const,
  sizeDecimals: 1,
  defaultSort: "name",
  dateTimePattern: "YY-MM-DD HH:mm",
  upDirLabel: "[ Up-Dir ]",
  subDirLabel: "[ SubDir ]",
  upDirName: "..",
  selectedMark: "*",
  unselectedMark: " ",
  pathPrefix: "Path ",
  pathPattern: "*.*",
  volumeDriveFormat: "Volume [{drive}_DRIVE]",
  volumeRootLabel: "Volume [ROOT]",
  statusFormat: "{files} File   {dirs} Dir   {bytes} Byte   Sel:{selected}   Sort:{sort}",
  ellipsis: "…",
} as const;

export interface MenuItem {
  key: string;
  label: string;
  action: Action;
}

// 하단 펑션키 메뉴. 키 번호는 노랑, 라벨은 흰색으로 그린다.
export const FUNCTION_MENU: readonly MenuItem[] = [
  { key: "Tab", label: "Panel", action: "panel.next" },
  { key: "Space", label: "Select", action: "select.toggle" },
  { key: "5", label: "Copy", action: "copy" },
  { key: "6", label: "Move", action: "move" },
  { key: "8", label: "Delete", action: "delete" },
  { key: "10", label: "Quit", action: "quit" },
];

export const LABELS = {
  appTitle: "M11 OPENTUI POC",
  panelTitles: [" Left ", " Right "] as const,
  headerName: "Name",
  headerExt: "Ext",
  headerSize: "Size",
  headerModified: "Modified",
  modalDeleteTitle: "Confirm Delete",
  modalDeleteBody: (count: number, names: string[]) =>
    `Delete ${count} item(s)?\n${names.join("  ")}`,
  modalDeleteHint: "[Enter: Confirm | Esc: Cancel]",
  modalInfoTitle: "Notice",
  modalInfoHint: "[Enter: OK]",
  nothingSelected: "No item selected",
  upDirNotAllowed: "Cannot operate on Up-Dir",
  copied: (count: number, dest: string) => `Copied ${count} item(s) to: ${dest}`,
  moved: (count: number, dest: string) => `Moved ${count} item(s) to: ${dest}`,
  deleted: (count: number) => `Deleted ${count} item(s)`,
  copyFailed: (message: string) => `Copy failed: ${message}`,
  moveFailed: (message: string) => `Move failed: ${message}`,
  deleteFailed: (message: string) => `Delete failed: ${message}`,
  openFailed: (message: string) => `Open failed: ${message}`,
  fileOpenUnsupported: "File execution is not implemented in this PoC",
  sortName: "Name",
  listFailed: (message: string) => `Read failed: ${message}`,
  refreshed: "Refreshed",
  selectedOf: (count: number) => `Selected ${count}`,
} as const;

// 상단 경로 줄에 보일 Path <경로>/<패턴> 문자열. 구분자는 OS의 path.sep를 쓴다.
export function formatDisplayPath(dir: string, sep: string = pathSep()): string {
  const trimmed = dir.endsWith(sep) ? dir : dir + sep;
  return `${FORMAT.pathPrefix}${trimmed}${FORMAT.pathPattern}`;
}

function pathSep(): string {
  return process.platform === "win32" ? "\\" : "/";
}

// Windows 드라이브 경로면 Volume [C_DRIVE], 그 외에는 Volume [ROOT].
export function formatVolumeLabel(dir: string): string {
  const match = /^([A-Za-z]):/.exec(dir);
  if (match) {
    return FORMAT.volumeDriveFormat.replace("{drive}", match[1].toUpperCase());
  }
  return FORMAT.volumeRootLabel;
}

// 첫 인자가 없으면 현재 작업 디렉터리를 시작 경로로 쓴다.
export function resolveStartDir(argv: readonly string[], cwd: string = process.cwd()): string {
  const arg = argv[2];
  return arg && arg.length > 0 ? arg : cwd;
}
