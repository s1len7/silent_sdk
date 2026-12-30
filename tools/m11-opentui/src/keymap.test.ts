import { describe, expect, test } from "bun:test";
import {
  KEY_BINDINGS,
  isModalCancelKey,
  isModalConfirmKey,
  keyToken,
  normalizeKeyName,
  resolveAction,
} from "./keymap.ts";

function key(name: string, extra: Record<string, unknown> = {}) {
  return { name, ...extra };
}

describe("keymap", () => {
  test("Mdir III PoC basics resolve", () => {
    expect(resolveAction(key("tab"))).toBe("panel.next");
    expect(resolveAction(key("up"))).toBe("cursor.up");
    expect(resolveAction(key("k"))).toBe("cursor.up");
    expect(resolveAction(key("down"))).toBe("cursor.down");
    expect(resolveAction(key("j"))).toBe("cursor.down");
    expect(resolveAction(key("return"))).toBe("enter");
    expect(resolveAction(key("enter"))).toBe("enter");
    expect(resolveAction(key("backspace"))).toBe("parent");
    expect(resolveAction(key("f5"))).toBe("copy");
    expect(resolveAction(key("f6"))).toBe("move");
    expect(resolveAction(key("f8"))).toBe("delete");
    expect(resolveAction(key("f10"))).toBe("quit");
    expect(resolveAction(key("q"))).toBe("quit");
    expect(resolveAction(key("space"))).toBe("select.toggle");
    expect(resolveAction(key(" "))).toBe("select.toggle");
  });

  test("OpenTUI alias names normalize", () => {
    expect(normalizeKeyName(key("escape"))).toBe("esc");
    expect(normalizeKeyName(key("linefeed"))).toBe("enter");
    expect(resolveAction(key("escape"))).toBe("cancel");
    expect(resolveAction(key("pageup"))).toBe("cursor.pageUp");
    expect(resolveAction(key("pagedown"))).toBe("cursor.pageDown");
    expect(resolveAction(key("home"))).toBe("cursor.home");
    expect(resolveAction(key("end"))).toBe("cursor.end");
  });

  test("modifiers: ctrl is not hijacked, alt+u selects all, * inverts", () => {
    expect(resolveAction(key("c", { ctrl: true }))).toBeNull();
    expect(resolveAction(key("j", { ctrl: true }))).toBeNull();
    expect(resolveAction(key("u", { meta: true }))).toBe("select.all");
    expect(resolveAction(key("u", { option: true }))).toBe("select.all");
    expect(resolveAction(key("*", { sequence: "*" }))).toBe("select.invert");
    expect(keyToken(key("u", { meta: true }))).toBe("alt+u");
  });

  test("unknown keys return null", () => {
    expect(resolveAction(key("z"))).toBeNull();
    expect(resolveAction(key("f2"))).toBeNull();
  });

  test("modal confirm/cancel keys are centralized in keymap", () => {
    expect(isModalConfirmKey(key("return"))).toBe(true);
    expect(isModalConfirmKey(key("enter"))).toBe(true);
    expect(isModalConfirmKey(key("y"))).toBe(true);
    expect(isModalCancelKey(key("escape"))).toBe(true);
    expect(isModalCancelKey(key("esc"))).toBe(true);
    expect(isModalCancelKey(key("n"))).toBe(true);
    expect(isModalConfirmKey(key("n"))).toBe(false);
    expect(isModalCancelKey(key("y"))).toBe(false);
  });

  test("bindings table has no duplicate tokens and covers all basic keys", () => {
    const tokens = KEY_BINDINGS.map((b) => b.token);
    expect(new Set(tokens).size).toBe(tokens.length);
    expect(tokens).toContain("tab");
    expect(tokens).toContain("f5");
    expect(tokens).toContain("f10");
  });
});
