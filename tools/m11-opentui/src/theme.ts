// Mdir III VGA 팔레트와 UI 테마의 정본.
// 색상값은 tools/m11/internal/ui/ui.go의 VGA 상수와 스타일을 그대로 옮긴 것이다.
// 파일명 확장자별 색도 ui.go의 nameStyle 분기를 그대로 보존한다.

export const VGA = {
  black: "#000000",
  blue: "#0000AA",
  cyan: "#00AAAA",
  magenta: "#AA00AA",
  brown: "#AA5500",
  gray: "#AAAAAA",
  ltGreen: "#55FF55",
  ltCyan: "#55FFFF",
  ltRed: "#FF5555",
  yellow: "#FFFF55",
  white: "#FFFFFF",
} as const;

export interface BarTheme {
  fg: string;
  bg: string;
  numberFg: string;
}

export interface PanelTheme {
  bg: string;
  borderActive: string;
  borderInactive: string;
  titleActive: string;
  titleInactive: string;
  headerFg: string;
}

export interface ModalTheme {
  border: string;
  bg: string;
  fg: string;
  hintFg: string;
}

export interface Theme {
  palette: typeof VGA;
  background: string;
  topBar: BarTheme;
  pathBar: BarTheme;
  statusBar: BarTheme;
  bottomBar: BarTheme;
  panel: PanelTheme;
  cursor: { fg: string; bg: string };
  selected: { fg: string };
  headerFg: string;
  metaFg: string;
  modal: ModalTheme;
  borderStyle: "double";
  extColors: Readonly<Record<string, string>>;
  dirColor: string;
  defaultFileColor: string;
}

// ui.go nameStyle: exe/com → execStyle(ltGreen), bat/cmd → batStyle(yellow),
// doc/txt/md/hlp → docStyle(cyan), default → fileStyle(gray).
// zip/go/ts/json은 ui.go에서 default 분기(fileStyle gray)로 떨어지는 확장자다.
export const EXTENSION_COLORS: Readonly<Record<string, string>> = {
  com: VGA.ltGreen,
  exe: VGA.ltGreen,
  bat: VGA.yellow,
  cmd: VGA.yellow,
  doc: VGA.cyan,
  hlp: VGA.cyan,
  md: VGA.cyan,
  txt: VGA.cyan,
  zip: VGA.gray,
  go: VGA.gray,
  json: VGA.gray,
  ts: VGA.gray,
};

export const DIR_COLOR = VGA.brown;
export const DEFAULT_FILE_COLOR = VGA.gray;

export const MDIR_THEME: Theme = {
  palette: VGA,
  background: VGA.blue,
  topBar: { fg: VGA.white, bg: VGA.cyan, numberFg: VGA.yellow },
  pathBar: { fg: VGA.black, bg: VGA.gray, numberFg: VGA.yellow },
  statusBar: { fg: VGA.black, bg: VGA.gray, numberFg: VGA.yellow },
  bottomBar: { fg: VGA.white, bg: VGA.cyan, numberFg: VGA.yellow },
  panel: {
    bg: VGA.blue,
    borderActive: VGA.ltCyan,
    borderInactive: VGA.cyan,
    titleActive: VGA.yellow,
    titleInactive: VGA.gray,
    headerFg: VGA.ltCyan,
  },
  cursor: { fg: VGA.black, bg: VGA.ltRed },
  selected: { fg: VGA.white },
  headerFg: VGA.ltCyan,
  metaFg: VGA.gray,
  modal: {
    border: VGA.ltCyan,
    bg: VGA.blue,
    fg: VGA.white,
    hintFg: VGA.yellow,
  },
  borderStyle: "double",
  extColors: EXTENSION_COLORS,
  dirColor: DIR_COLOR,
  defaultFileColor: DEFAULT_FILE_COLOR,
};

// 확장자(점 제외, 대소문자 무관)와 디렉터리 여부로 이름 색을 돌려준다.
export function extColor(ext: string, isDir = false): string {
  if (isDir) {
    return MDIR_THEME.dirColor;
  }
  return MDIR_THEME.extColors[ext.toLowerCase()] ?? MDIR_THEME.defaultFileColor;
}
