import { describe, expect, test } from "bun:test";
import {
  FORMAT,
  LABELS,
  LAYOUT,
  MCFG_SCHEMA,
  QCD_SLOT_COUNT,
  defaultConfig,
  defaultEditor,
  formatDisplayPath,
  formatVolumeLabel,
  resolveStartDir,
} from "./config.ts";

describe("config defaults from tools/m11/internal/config/config.go", () => {
  test("default editor follows platform", () => {
    expect(defaultEditor("win32")).toBe("notepad");
    expect(defaultEditor("linux")).toBe("vi");
    expect(defaultEditor("darwin")).toBe("vi");
  });

  test("agent slots F2..F9 match Go Default()", () => {
    const cfg = defaultConfig("win32");
    expect(cfg.showHidden).toBe(false);
    expect(cfg.editor).toBe("notepad");
    expect(cfg.agents).toEqual([
      { key: "f2", label: "2CPlay", command: "cline {files}" },
      { key: "f3", label: "3EDIT", command: "" },
      { key: "f4", label: "4VVIEW", command: "notepad {file}" },
      { key: "f5", label: "5Virus", command: "devin -p --prompt-file {file}" },
      { key: "f6", label: "6SAN", command: "junie" },
      { key: "f7", label: "7pctools", command: "codex" },
      { key: "f8", label: "8HELP", command: "claude" },
      { key: "f9", label: "9Defrag", command: "" },
    ]);
    expect(cfg.qcd).toHaveLength(QCD_SLOT_COUNT);
    expect(cfg.qcd.every((slot) => slot === "")).toBe(true);
  });

  test("M.CFG schema constants match mcfg.go", () => {
    expect(MCFG_SCHEMA.header).toEqual([0x03, 0x4d, 0x33, 0x1a]);
    expect(MCFG_SCHEMA.minSize).toBe(0x0a79);
    expect(MCFG_SCHEMA.extensionSlots).toBe(81);
    expect(MCFG_SCHEMA.extensionRecordBytes).toBe(4);
    expect(MCFG_SCHEMA.colorSlotCount).toBe(14);
    expect(MCFG_SCHEMA.paletteEntries).toBe(16);
    expect(MCFG_SCHEMA.paletteBytes).toBe(48);
    expect(MCFG_SCHEMA.paletteFlagOffset).toBe(0x0030);
    expect(MCFG_SCHEMA.colorsOffset).toBe(0x0259);
    expect(MCFG_SCHEMA.extensionsOffset).toBe(0x032c);
    expect(MCFG_SCHEMA.paletteOffset).toBe(0x0a79);
  });

  test("layout constants keep row math consistent", () => {
    const fixed = LAYOUT.markWidth + LAYOUT.extWidth + LAYOUT.sizeWidth + LAYOUT.timeWidth + LAYOUT.columnGap * 3;
    expect(fixed).toBe(32);
    expect(LAYOUT.panelCount).toBe(2);
    expect(LAYOUT.chromeRows).toBe(6);
  });
});

describe("display helpers and labels", () => {
  test("formatDisplayPath uses Path prefix and OS separator", () => {
    expect(formatDisplayPath("/tmp/work", "/")).toBe("Path /tmp/work/*.*");
    expect(formatDisplayPath("/", "/")).toBe("Path /*.*");
    expect(formatDisplayPath("C:\\work", "\\")).toBe("Path C:\\work\\*.*");
  });

  test("formatVolumeLabel detects Windows drive and root fallback", () => {
    expect(formatVolumeLabel("c:\\work")).toBe("Volume [C_DRIVE]");
    expect(formatVolumeLabel("/home/user")).toBe("Volume [ROOT]");
  });

  test("resolveStartDir prefers argv[2] else cwd", () => {
    expect(resolveStartDir(["bun", "app.ts", "/data"], "/cwd")).toBe("/data");
    expect(resolveStartDir(["bun", "app.ts"], "/cwd")).toBe("/cwd");
  });

  test("labels and format strings are centralized", () => {
    expect(LABELS.modalDeleteTitle).toBe("Confirm Delete");
    expect(LABELS.deleted(2)).toBe("Deleted 2 item(s)");
    expect(FORMAT.statusFormat).toContain("{files}");
  });
});
