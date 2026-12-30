#!/usr/bin/env bun
// Mdir III 스타일 듀얼 패널 TUI PoC. @opentui/core의 Flexbox 레이아웃을 쓴다.
// 색은 theme.ts, 키는 keymap.ts, 설정·폭·문구는 config.ts, 파일 조작·행 포맷은 fs.ts에서만 가져온다.

import * as nodeFs from "node:fs";
import * as path from "node:path";
import {
  BoxRenderable,
  StyledText,
  TextRenderable,
  createCliRenderer,
  fg,
  bold,
  type CliRenderer,
  type KeyEvent,
  type TextChunk,
} from "@opentui/core";
import {
  FUNCTION_MENU,
  FORMAT,
  LABELS,
  LAYOUT,
  defaultConfig,
  formatDisplayPath,
  formatVolumeLabel,
  resolveStartDir,
  type M11Config,
} from "./config.ts";
import {
  copyEntry,
  deleteEntry,
  displayWidth,
  formatEntry,
  formatHeader,
  formatSize,
  listDir,
  moveEntry,
  padEndDisplay,
  parentDir,
  truncateDisplay,
  type Entry,
} from "./fs.ts";
import {
  isModalCancelKey,
  isModalConfirmKey,
  resolveAction,
  type Action,
} from "./keymap.ts";
import { MDIR_THEME, extColor, type Theme } from "./theme.ts";

interface PanelState {
  dir: string;
  entries: Entry[];
  cursor: number;
  scroll: number;
  selected: Set<string>;
}

interface PanelView {
  box: BoxRenderable;
  header: TextRenderable;
  list: BoxRenderable;
  rows: TextRenderable[];
}

interface ModalState {
  title: string;
  body: string;
  hint: string;
  onConfirm?: () => void;
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export class DualPanelApp {
  private readonly renderer: CliRenderer;
  private readonly theme: Theme;
  private readonly cfg: M11Config;
  private readonly panels: PanelState[];
  private readonly views: PanelView[] = [];
  private active = 0;
  private statusMsg = "";
  private modal: ModalState | null = null;

  private topBar!: TextRenderable;
  private statusBar!: TextRenderable;
  private menuBar!: TextRenderable;
  private modalOverlay!: BoxRenderable;
  private modalBox!: BoxRenderable;
  private modalTitle!: TextRenderable;
  private modalBody!: TextRenderable;
  private modalHint!: TextRenderable;

  private readonly handleKey = (key: KeyEvent): void => {
    this.onKey(key);
  };
  private readonly handleResize = (): void => {
    this.handleLayoutChange();
  };

  constructor(renderer: CliRenderer, startDir: string, cfg: M11Config = defaultConfig()) {
    this.renderer = renderer;
    this.theme = MDIR_THEME;
    this.cfg = cfg;
    const initial = path.resolve(startDir);
    this.panels = [this.createPanelState(initial), this.createPanelState(initial)];
  }

  private createPanelState(dir: string): PanelState {
    const entries = listDir(dir, {
      showHidden: this.cfg.showHidden,
      includeParent: true,
      sort: FORMAT.defaultSort,
    });
    return { dir, entries, cursor: 0, scroll: 0, selected: new Set<string>() };
  }

  start(): void {
    this.buildLayout();
    this.renderer.keyInput.on("keypress", this.handleKey);
    this.renderer.on("resize", this.handleResize);
    this.refreshAll();
  }

  private buildLayout(): void {
    const { theme } = this;
    const root = new BoxRenderable(this.renderer, {
      id: "root",
      width: "100%",
      height: "100%",
      flexDirection: "column",
      backgroundColor: theme.background,
    });
    this.renderer.root.add(root);

    this.topBar = new TextRenderable(this.renderer, {
      id: "top-bar",
      height: 1,
      width: "100%",
      content: "",
      fg: theme.topBar.fg,
      bg: theme.topBar.bg,
      selectable: false,
      wrapMode: "none",
    });
    root.add(this.topBar);

    const panelsRow = new BoxRenderable(this.renderer, {
      id: "panels",
      flexGrow: 1,
      width: "100%",
      flexDirection: "row",
      backgroundColor: theme.background,
    });
    root.add(panelsRow);

    for (let i = 0; i < LAYOUT.panelCount; i++) {
      const box = new BoxRenderable(this.renderer, {
        id: `panel-${i}`,
        flexGrow: 1,
        height: "100%",
        flexDirection: "column",
        border: true,
        borderStyle: theme.borderStyle,
        borderColor: theme.panel.borderInactive,
        title: LABELS.panelTitles[i] ?? `P${i}`,
        titleAlignment: "left",
        titleColor: theme.panel.titleInactive,
        backgroundColor: theme.panel.bg,
      });
      panelsRow.add(box);

      const header = new TextRenderable(this.renderer, {
        id: `header-${i}`,
        height: 1,
        width: "100%",
        content: "",
        fg: theme.panel.headerFg,
        bg: theme.panel.bg,
        selectable: false,
        wrapMode: "none",
      });
      box.add(header);

      const list = new BoxRenderable(this.renderer, {
        id: `list-${i}`,
        flexDirection: "column",
        flexGrow: 1,
        width: "100%",
        overflow: "hidden",
        backgroundColor: theme.panel.bg,
      });
      box.add(list);

      this.views.push({ box, header, list, rows: [] });
    }

    this.statusBar = new TextRenderable(this.renderer, {
      id: "status-bar",
      height: 1,
      width: "100%",
      content: "",
      fg: theme.statusBar.fg,
      bg: theme.statusBar.bg,
      selectable: false,
      wrapMode: "none",
    });
    root.add(this.statusBar);

    this.menuBar = new TextRenderable(this.renderer, {
      id: "menu-bar",
      height: 1,
      width: "100%",
      content: "",
      fg: theme.bottomBar.fg,
      bg: theme.bottomBar.bg,
      selectable: false,
      wrapMode: "none",
    });
    root.add(this.menuBar);

    this.modalOverlay = new BoxRenderable(this.renderer, {
      id: "modal-overlay",
      position: "absolute",
      left: 0,
      top: 0,
      width: "100%",
      height: "100%",
      justifyContent: "center",
      alignItems: "center",
      visible: false,
      zIndex: LAYOUT.modalZIndex,
    });
    root.add(this.modalOverlay);

    this.modalBox = new BoxRenderable(this.renderer, {
      id: "modal",
      flexDirection: "column",
      border: true,
      borderStyle: theme.borderStyle,
      borderColor: theme.modal.border,
      backgroundColor: theme.modal.bg,
      paddingX: LAYOUT.modalPaddingX,
      paddingY: LAYOUT.modalPaddingY,
    });
    this.modalOverlay.add(this.modalBox);

    this.modalTitle = new TextRenderable(this.renderer, {
      id: "modal-title",
      content: "",
      fg: theme.modal.fg,
      bg: theme.modal.bg,
      selectable: false,
      wrapMode: "none",
    });
    this.modalBox.add(this.modalTitle);

    this.modalBody = new TextRenderable(this.renderer, {
      id: "modal-body",
      content: "",
      fg: theme.modal.fg,
      bg: theme.modal.bg,
      selectable: false,
      wrapMode: "word",
      marginY: LAYOUT.modalBodyMarginY,
    });
    this.modalBox.add(this.modalBody);

    this.modalHint = new TextRenderable(this.renderer, {
      id: "modal-hint",
      content: "",
      fg: theme.modal.hintFg,
      bg: theme.modal.bg,
      selectable: false,
      wrapMode: "none",
    });
    this.modalBox.add(this.modalHint);
  }

  private panelInnerWidth(index: number): number {
    const total = this.renderer.width;
    const leftWidth = Math.floor(total / LAYOUT.panelCount);
    const panelWidth = index === 0 ? leftWidth : total - leftWidth;
    return Math.max(0, panelWidth - LAYOUT.panelBorderCols);
  }

  private visibleRowCount(): number {
    return Math.max(1, this.renderer.height - LAYOUT.chromeRows);
  }

  private ensureRows(index: number): void {
    const view = this.views[index]!;
    const needed = this.visibleRowCount();
    while (view.rows.length < needed) {
      const row = new TextRenderable(this.renderer, {
        id: `row-${index}-${view.rows.length}`,
        height: 1,
        width: "100%",
        content: "",
        fg: this.theme.metaFg,
        bg: this.theme.panel.bg,
        selectable: false,
        wrapMode: "none",
      });
      view.list.add(row);
      view.rows.push(row);
    }
    while (view.rows.length > needed) {
      const row = view.rows.pop();
      if (row) {
        view.list.remove(row);
        row.destroy();
      }
    }
  }

  private handleLayoutChange(): void {
    if (!this.topBar) {
      return;
    }
    for (let i = 0; i < this.panels.length; i++) {
      this.ensureRows(i);
    }
    this.refreshAll();
  }

  private refreshAll(): void {
    for (let i = 0; i < this.panels.length; i++) {
      this.ensureRows(i);
    }
    this.refreshTopBar();
    for (let i = 0; i < this.panels.length; i++) {
      this.refreshPanel(i);
    }
    this.refreshStatusBar();
    this.refreshMenuBar();
    this.refreshModal();
    this.renderer.requestRender();
  }

  private refreshTopBar(): void {
    const active = this.panels[this.active]!;
    const left = `${LABELS.appTitle}   ${formatDisplayPath(active.dir)}`;
    const right = formatVolumeLabel(active.dir);
    const width = this.renderer.width;
    const pad = Math.max(1, width - displayWidth(left) - displayWidth(right));
    this.topBar.fg = this.theme.topBar.fg;
    this.topBar.bg = this.theme.topBar.bg;
    this.topBar.content = padEndDisplay(truncateDisplay(left + " ".repeat(pad) + right, width), width);
  }

  private refreshPanel(index: number): void {
    const panel = this.panels[index]!;
    const view = this.views[index]!;
    const width = this.panelInnerWidth(index);
    const visible = this.visibleRowCount();

    if (panel.entries.length === 0) {
      panel.cursor = 0;
    } else {
      panel.cursor = Math.min(Math.max(0, panel.cursor), panel.entries.length - 1);
    }
    if (panel.cursor < panel.scroll) {
      panel.scroll = panel.cursor;
    }
    if (panel.cursor >= panel.scroll + visible) {
      panel.scroll = panel.cursor - visible + 1;
    }
    const maxScroll = Math.max(0, panel.entries.length - visible);
    panel.scroll = Math.min(Math.max(0, panel.scroll), maxScroll);

    const isActive = index === this.active;
    view.box.borderColor = isActive ? this.theme.panel.borderActive : this.theme.panel.borderInactive;
    view.box.titleColor = isActive ? this.theme.panel.titleActive : this.theme.panel.titleInactive;
    const title = `${LABELS.panelTitles[index] ?? `P${index}`} ${panel.dir} `;
    view.box.title = truncateDisplay(title, Math.max(0, width - LAYOUT.panelBorderCols));
    view.header.fg = this.theme.panel.headerFg;
    view.header.bg = this.theme.panel.bg;
    view.header.content = formatHeader(width);

    for (let r = 0; r < view.rows.length; r++) {
      const row = view.rows[r]!;
      const idx = panel.scroll + r;
      const entry = panel.entries[idx];
      row.bg = this.theme.panel.bg;
      if (!entry) {
        row.fg = this.theme.metaFg;
        row.content = " ".repeat(width);
        continue;
      }
      const selected = panel.selected.has(entry.path);
      const er = formatEntry(entry, width, { selected });
      if (idx === panel.cursor) {
        row.fg = this.theme.cursor.fg;
        row.bg = this.theme.cursor.bg;
        row.content = er.text;
        continue;
      }
      const nameColor = extColor(er.ext, entry.isDir || entry.isUp);
      if (selected) {
        row.fg = this.theme.selected.fg;
        row.content = new StyledText([bold(er.text) as TextChunk]);
        continue;
      }
      row.fg = this.theme.metaFg;
      const gap = " ".repeat(LAYOUT.columnGap);
      const namePart = `${er.mark}${er.nameField}${gap}${er.extField}`;
      const metaText = `${gap}${er.sizeField}${gap}${er.timeField}`;
      const used = displayWidth(namePart) + displayWidth(metaText);
      if (used <= width) {
        const rest = " ".repeat(width - used);
        row.content = new StyledText([
          fg(nameColor)(namePart) as TextChunk,
          fg(this.theme.metaFg)(metaText + rest) as TextChunk,
        ]);
      } else {
        row.fg = nameColor;
        row.content = er.text;
      }
    }
  }

  private refreshStatusBar(): void {
    const panel = this.panels[this.active]!;
    let text: string;
    if (this.statusMsg.length > 0) {
      text = ` ${this.statusMsg}`;
    } else {
      let files = 0;
      let dirs = 0;
      let bytes = 0;
      for (const entry of panel.entries) {
        if (entry.isUp) {
          continue;
        }
        if (entry.isDir) {
          dirs++;
        } else {
          files++;
          bytes += entry.size;
        }
      }
      text =
        " " +
        FORMAT.statusFormat
          .replace("{files}", String(files))
          .replace("{dirs}", String(dirs))
          .replace("{bytes}", formatSize(bytes))
          .replace("{selected}", String(panel.selected.size))
          .replace("{sort}", LABELS.sortName);
    }
    const width = this.renderer.width;
    this.statusBar.fg = this.theme.statusBar.fg;
    this.statusBar.bg = this.theme.statusBar.bg;
    this.statusBar.content = padEndDisplay(truncateDisplay(text, width), width);
  }

  private refreshMenuBar(): void {
    const chunks: TextChunk[] = [];
    let plain = "";
    for (const item of FUNCTION_MENU) {
      chunks.push(fg(this.theme.bottomBar.numberFg)(item.key) as TextChunk);
      const label = `=${item.label}  `;
      chunks.push(fg(this.theme.bottomBar.fg)(label) as TextChunk);
      plain += item.key + label;
    }
    const width = this.renderer.width;
    const pad = Math.max(0, width - displayWidth(plain));
    if (pad > 0) {
      chunks.push(fg(this.theme.bottomBar.fg)(" ".repeat(pad)) as TextChunk);
    }
    this.menuBar.fg = this.theme.bottomBar.fg;
    this.menuBar.bg = this.theme.bottomBar.bg;
    this.menuBar.content = new StyledText(chunks);
  }

  private refreshModal(): void {
    if (!this.modal) {
      this.modalOverlay.visible = false;
      return;
    }
    this.modalTitle.content = this.modal.title;
    this.modalBody.content = this.modal.body;
    this.modalHint.content = this.modal.hint;
    this.modalBox.width = Math.max(
      LAYOUT.modalMinWidth,
      Math.min(LAYOUT.modalMaxWidth, this.renderer.width - LAYOUT.modalMargin),
    );
    this.modalOverlay.visible = true;
  }

  private openModal(modal: ModalState): void {
    this.modal = modal;
    this.refreshModal();
    this.renderer.requestRender();
  }

  private closeModal(): void {
    this.modal = null;
    this.modalOverlay.visible = false;
    this.renderer.requestRender();
  }

  private onKey(key: KeyEvent): void {
    if (key.eventType === "release") {
      return;
    }
    if (this.modal) {
      this.onModalKey(key);
      return;
    }
    const action = resolveAction(key);
    if (!action) {
      return;
    }
    this.perform(action);
  }

  private onModalKey(key: KeyEvent): void {
    const modal = this.modal;
    if (!modal) {
      return;
    }
    if (isModalConfirmKey(key)) {
      this.closeModal();
      modal.onConfirm?.();
      this.refreshAll();
      return;
    }
    if (isModalCancelKey(key)) {
      this.closeModal();
      this.renderer.requestRender();
    }
  }

  private perform(action: Action): void {
    switch (action) {
      case "panel.next":
        this.active = (this.active + 1) % this.panels.length;
        this.statusMsg = "";
        this.refreshAll();
        return;
      case "cursor.up":
        this.moveCursor(-1);
        return;
      case "cursor.down":
        this.moveCursor(1);
        return;
      case "cursor.pageUp":
        this.moveCursor(-this.visibleRowCount());
        return;
      case "cursor.pageDown":
        this.moveCursor(this.visibleRowCount());
        return;
      case "cursor.home":
        this.setCursor(0);
        return;
      case "cursor.end":
        this.setCursor(this.activePanel().entries.length - 1);
        return;
      case "enter":
        this.enterEntry();
        return;
      case "parent":
        this.goParent();
        return;
      case "select.toggle":
        this.toggleSelect();
        return;
      case "select.all":
        this.selectAll(true);
        return;
      case "select.invert":
        this.invertSelection();
        return;
      case "copy":
        this.copyTargets();
        return;
      case "move":
        this.moveTargets();
        return;
      case "delete":
        this.confirmDelete();
        return;
      case "quit":
        this.quit();
        return;
      case "cancel":
        this.cancel();
        return;
    }
  }

  private activePanel(): PanelState {
    return this.panels[this.active]!;
  }

  private otherPanelIndex(): number {
    return (this.active + 1) % this.panels.length;
  }

  private setCursor(index: number): void {
    const panel = this.activePanel();
    if (panel.entries.length === 0) {
      panel.cursor = 0;
    } else {
      panel.cursor = Math.min(Math.max(0, index), panel.entries.length - 1);
    }
    this.refreshAll();
  }

  private moveCursor(delta: number): void {
    this.setCursor(this.activePanel().cursor + delta);
  }

  private loadPanel(index: number, dir: string, focusName?: string): void {
    const panel = this.panels[index]!;
    try {
      const entries = listDir(dir, {
        showHidden: this.cfg.showHidden,
        includeParent: true,
        sort: FORMAT.defaultSort,
      });
      panel.dir = path.resolve(dir);
      panel.entries = entries;
      panel.selected.clear();
      panel.scroll = 0;
      panel.cursor = 0;
      if (focusName) {
        const found = entries.findIndex((entry) => entry.name === focusName);
        if (found >= 0) {
          panel.cursor = found;
        }
      }
    } catch (err) {
      this.statusMsg = LABELS.listFailed(errorMessage(err));
    }
  }

  private reloadPanel(index: number): void {
    const panel = this.panels[index]!;
    try {
      panel.entries = listDir(panel.dir, {
        showHidden: this.cfg.showHidden,
        includeParent: true,
        sort: FORMAT.defaultSort,
      });
      if (panel.entries.length === 0) {
        panel.cursor = 0;
      } else {
        panel.cursor = Math.min(panel.cursor, panel.entries.length - 1);
      }
    } catch (err) {
      this.statusMsg = LABELS.listFailed(errorMessage(err));
    }
  }

  private enterEntry(): void {
    const panel = this.activePanel();
    const entry = panel.entries[panel.cursor];
    if (!entry) {
      return;
    }
    if (entry.isUp) {
      this.goParent();
      return;
    }
    if (entry.isDir) {
      this.statusMsg = "";
      this.loadPanel(this.active, entry.path);
      this.refreshAll();
      return;
    }
    this.statusMsg = LABELS.fileOpenUnsupported;
    this.refreshAll();
  }

  private goParent(): void {
    const panel = this.activePanel();
    const parent = parentDir(panel.dir);
    if (parent === panel.dir) {
      this.statusMsg = LABELS.upDirNotAllowed;
      this.refreshAll();
      return;
    }
    const previous = path.basename(panel.dir);
    this.statusMsg = "";
    this.loadPanel(this.active, parent, previous);
    this.refreshAll();
  }

  private toggleSelect(): void {
    const panel = this.activePanel();
    const entry = panel.entries[panel.cursor];
    if (!entry || entry.isUp) {
      return;
    }
    if (panel.selected.has(entry.path)) {
      panel.selected.delete(entry.path);
    } else {
      panel.selected.add(entry.path);
    }
    if (panel.cursor < panel.entries.length - 1) {
      panel.cursor++;
    }
    this.refreshAll();
  }

  private selectAll(select: boolean): void {
    const panel = this.activePanel();
    panel.selected.clear();
    if (select) {
      for (const entry of panel.entries) {
        if (!entry.isUp) {
          panel.selected.add(entry.path);
        }
      }
    }
    this.refreshAll();
  }

  private invertSelection(): void {
    const panel = this.activePanel();
    const next = new Set<string>();
    for (const entry of panel.entries) {
      if (!entry.isUp && !panel.selected.has(entry.path)) {
        next.add(entry.path);
      }
    }
    panel.selected.clear();
    for (const p of next) {
      panel.selected.add(p);
    }
    this.refreshAll();
  }

  private targets(panel: PanelState): Entry[] {
    const selected = panel.entries.filter((entry) => !entry.isUp && panel.selected.has(entry.path));
    if (selected.length > 0) {
      return selected;
    }
    const current = panel.entries[panel.cursor];
    if (current && !current.isUp) {
      return [current];
    }
    return [];
  }

  private copyTargets(): void {
    const panel = this.activePanel();
    const otherIndex = this.otherPanelIndex();
    const other = this.panels[otherIndex]!;
    const items = this.targets(panel);
    if (items.length === 0) {
      this.statusMsg = LABELS.nothingSelected;
      this.refreshAll();
      return;
    }
    let count = 0;
    let failure: string | null = null;
    for (const item of items) {
      try {
        copyEntry(item.path, other.dir);
        count++;
      } catch (err) {
        failure = LABELS.copyFailed(errorMessage(err));
        break;
      }
    }
    panel.selected.clear();
    this.statusMsg = failure ?? LABELS.copied(count, other.dir);
    this.reloadPanel(otherIndex);
    this.reloadPanel(this.active);
    this.refreshAll();
  }

  private moveTargets(): void {
    const panel = this.activePanel();
    const otherIndex = this.otherPanelIndex();
    const other = this.panels[otherIndex]!;
    const items = this.targets(panel);
    if (items.length === 0) {
      this.statusMsg = LABELS.nothingSelected;
      this.refreshAll();
      return;
    }
    let count = 0;
    let failure: string | null = null;
    for (const item of items) {
      try {
        moveEntry(item.path, other.dir);
        count++;
      } catch (err) {
        failure = LABELS.moveFailed(errorMessage(err));
        break;
      }
    }
    panel.selected.clear();
    this.statusMsg = failure ?? LABELS.moved(count, other.dir);
    this.reloadPanel(this.active);
    this.reloadPanel(otherIndex);
    this.refreshAll();
  }

  private confirmDelete(): void {
    const panel = this.activePanel();
    const items = this.targets(panel);
    if (items.length === 0) {
      this.statusMsg = LABELS.nothingSelected;
      this.refreshAll();
      return;
    }
    this.openModal({
      title: LABELS.modalDeleteTitle,
      body: LABELS.modalDeleteBody(
        items.length,
        items.map((item) => item.name),
      ),
      hint: LABELS.modalDeleteHint,
      onConfirm: () => {
        let count = 0;
        let failure: string | null = null;
        for (const item of items) {
          try {
            deleteEntry(item.path);
            count++;
          } catch (err) {
            failure = LABELS.deleteFailed(errorMessage(err));
            break;
          }
        }
        panel.selected.clear();
        this.statusMsg = failure ?? LABELS.deleted(count);
        this.reloadPanel(this.active);
        this.reloadPanel(this.otherPanelIndex());
      },
    });
  }

  private cancel(): void {
    const panel = this.activePanel();
    if (panel.selected.size > 0) {
      panel.selected.clear();
      this.statusMsg = "";
      this.refreshAll();
    }
  }

  private quit(): void {
    this.renderer.keyInput.off("keypress", this.handleKey);
    this.renderer.off("resize", this.handleResize);
    this.renderer.destroy();
  }
}


export async function main(argv: string[] = process.argv): Promise<void> {
  const startDir = path.resolve(resolveStartDir(argv));
  const stat = nodeFs.statSync(startDir);
  if (!stat.isDirectory()) {
    throw new Error(`not a directory: ${startDir}`);
  }
  const renderer = await createCliRenderer({
    exitOnCtrlC: true,
    backgroundColor: MDIR_THEME.background,
  });
  const app = new DualPanelApp(renderer, startDir);
  app.start();
}

if (import.meta.main) {
  main().catch((err: unknown) => {
    console.error(errorMessage(err));
    process.exitCode = 1;
  });
}
