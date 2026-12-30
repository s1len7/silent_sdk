// Mdir III 기본 키맵 정본.
// 두 패널 PoC 범위의 키만 둔다. Go tools/m11과 다른 점은 README에 적는다.

export type Action =
  | "panel.next"
  | "cursor.up"
  | "cursor.down"
  | "cursor.pageUp"
  | "cursor.pageDown"
  | "cursor.home"
  | "cursor.end"
  | "enter"
  | "parent"
  | "select.toggle"
  | "select.all"
  | "select.invert"
  | "copy"
  | "move"
  | "delete"
  | "quit"
  | "cancel";

export interface KeyInput {
  name: string;
  ctrl?: boolean;
  meta?: boolean;
  option?: boolean;
  shift?: boolean;
  sequence?: string;
}

export interface KeyBinding {
  /** 정규화 토큰. 예: "f5", "alt+u" */
  token: string;
  action: Action;
  label: string;
}

// 순서는 메뉴·도움말 표시에 쓴다.
export const KEY_BINDINGS: readonly KeyBinding[] = [
  { token: "tab", action: "panel.next", label: "Tab Switch panel" },
  { token: "up", action: "cursor.up", label: "Up move" },
  { token: "k", action: "cursor.up", label: "Up (vi)" },
  { token: "down", action: "cursor.down", label: "Down move" },
  { token: "j", action: "cursor.down", label: "Down (vi)" },
  { token: "pageup", action: "cursor.pageUp", label: "Page up" },
  { token: "pagedown", action: "cursor.pageDown", label: "Page down" },
  { token: "home", action: "cursor.home", label: "First entry" },
  { token: "end", action: "cursor.end", label: "Last entry" },
  { token: "enter", action: "enter", label: "Enter folder" },
  { token: "backspace", action: "parent", label: "Parent folder" },
  { token: "space", action: "select.toggle", label: "Select toggle" },
  { token: "alt+u", action: "select.all", label: "Select all" },
  { token: "*", action: "select.invert", label: "Invert selection" },
  { token: "f5", action: "copy", label: "Copy to other panel" },
  { token: "f6", action: "move", label: "Move to other panel" },
  { token: "f8", action: "delete", label: "Delete" },
  { token: "q", action: "quit", label: "Quit" },
  { token: "f10", action: "quit", label: "Quit" },
  { token: "esc", action: "cancel", label: "Cancel" },
];

const BINDINGS = new Map<string, Action>();
for (const binding of KEY_BINDINGS) {
  BINDINGS.set(binding.token, binding.action);
}

// OpenTUI(parseKeypress)는 Enter를 "return", Esc를 "escape", Space를 "space"로 준다.
// Windows 콘솔과 LF 입력을 함께 받도록 이름을 정규화한다.
export function normalizeKeyName(input: KeyInput): string {
  const raw = (input.name || "").toLowerCase();
  let name = raw;
  if (raw === "return" || raw === "linefeed" || raw === "enter") {
    name = "enter";
  } else if (raw === "escape" || raw === "esc") {
    name = "esc";
  } else if (raw === " " || raw === "spacebar") {
    name = "space";
  } else if (raw === "space") {
    name = "space";
  }
  if (input.sequence === "*" && !input.ctrl && !input.meta && !input.option) {
    return "*";
  }
  return name;
}

export function keyToken(input: KeyInput): string {
  const name = normalizeKeyName(input);
  if (name === "*") {
    return name;
  }
  if (input.ctrl) {
    return `ctrl+${name}`;
  }
  if (input.meta || input.option) {
    return `alt+${name}`;
  }
  return name;
}

export function resolveAction(input: KeyInput): Action | null {
  return BINDINGS.get(keyToken(input)) ?? null;
}

// 확인 모달에서 확인/취소로 받는 키 이름(정규화 후).
export const MODAL_CONFIRM_KEYS: readonly string[] = ["enter", "y"];
export const MODAL_CANCEL_KEYS: readonly string[] = ["esc", "n"];

export function isModalConfirmKey(input: KeyInput): boolean {
  return MODAL_CONFIRM_KEYS.includes(normalizeKeyName(input));
}

export function isModalCancelKey(input: KeyInput): boolean {
  return MODAL_CANCEL_KEYS.includes(normalizeKeyName(input));
}
