import { describe, expect, test } from "bun:test";
import { DIR_COLOR, EXTENSION_COLORS, MDIR_THEME, VGA, extColor } from "./theme.ts";

describe("theme: Mdir III / ui.go palette preserved", () => {
  test("VGA constants match tools/m11/internal/ui/ui.go", () => {
    expect(VGA).toEqual({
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
    });
  });

  test("UI theme colors match ui.go styles", () => {
    expect(MDIR_THEME.background).toBe(VGA.blue);
    expect(MDIR_THEME.topBar).toEqual({ fg: VGA.white, bg: VGA.cyan, numberFg: VGA.yellow });
    expect(MDIR_THEME.pathBar).toEqual({ fg: VGA.black, bg: VGA.gray, numberFg: VGA.yellow });
    expect(MDIR_THEME.statusBar).toEqual({ fg: VGA.black, bg: VGA.gray, numberFg: VGA.yellow });
    expect(MDIR_THEME.bottomBar).toEqual({ fg: VGA.white, bg: VGA.cyan, numberFg: VGA.yellow });
    expect(MDIR_THEME.cursor).toEqual({ fg: VGA.black, bg: VGA.ltRed });
    expect(MDIR_THEME.selected.fg).toBe(VGA.white);
    expect(MDIR_THEME.metaFg).toBe(VGA.gray);
    expect(MDIR_THEME.modal).toEqual({
      border: VGA.ltCyan,
      bg: VGA.blue,
      fg: VGA.white,
      hintFg: VGA.yellow,
    });
    expect(MDIR_THEME.panel.borderActive).toBe(VGA.ltCyan);
    expect(MDIR_THEME.panel.borderInactive).toBe(VGA.cyan);
    expect(MDIR_THEME.panel.titleActive).toBe(VGA.yellow);
    expect(MDIR_THEME.borderStyle).toBe("double");
  });

  test("original Mdir III extension colors are kept exactly as ui.go nameStyle", () => {
    // exe/com → execStyle(ltGreen), bat/cmd → batStyle(yellow),
    // doc/txt/md/hlp → docStyle(cyan), others → fileStyle(gray), dir → dirStyle(brown)
    expect(EXTENSION_COLORS["exe"]).toBe(VGA.ltGreen);
    expect(EXTENSION_COLORS["com"]).toBe(VGA.ltGreen);
    expect(EXTENSION_COLORS["bat"]).toBe(VGA.yellow);
    expect(EXTENSION_COLORS["cmd"]).toBe(VGA.yellow);
    expect(EXTENSION_COLORS["txt"]).toBe(VGA.cyan);
    expect(EXTENSION_COLORS["md"]).toBe(VGA.cyan);
    expect(EXTENSION_COLORS["doc"]).toBe(VGA.cyan);
    expect(EXTENSION_COLORS["hlp"]).toBe(VGA.cyan);
    expect(EXTENSION_COLORS["zip"]).toBe(VGA.gray);
    expect(EXTENSION_COLORS["go"]).toBe(VGA.gray);
    expect(EXTENSION_COLORS["ts"]).toBe(VGA.gray);
    expect(EXTENSION_COLORS["json"]).toBe(VGA.gray);
    expect(DIR_COLOR).toBe(VGA.brown);
    expect(MDIR_THEME.defaultFileColor).toBe(VGA.gray);
  });

  test("extColor is case-insensitive and falls back to fileStyle gray", () => {
    expect(extColor("EXE")).toBe(VGA.ltGreen);
    expect(extColor("Md")).toBe(VGA.cyan);
    expect(extColor("bin")).toBe(VGA.gray);
    expect(extColor("")).toBe(VGA.gray);
    expect(extColor("exe", true)).toBe(VGA.brown);
    expect(extColor("", true)).toBe(VGA.brown);
  });
});
