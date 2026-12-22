package app

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/s1len7/silent_sdk/tools/m11/internal/config"
	"github.com/s1len7/silent_sdk/tools/m11/internal/fs"
	"github.com/s1len7/silent_sdk/tools/m11/internal/keymap"
	"github.com/s1len7/silent_sdk/tools/m11/internal/ui"
)

type modalKind int

const (
	modalNone modalKind = iota
	modalHelp
	modalView
	modalDelete
	modalCopy
	modalMove
	modalRename
	modalMkdir
)

type agentDoneMsg struct {
	err error
}

// Model is the Bubble Tea state machine for m11.
type Model struct {
	width       int
	height      int
	dir         string
	entries     []fs.Entry
	cursor      int
	scroll      int
	selected    map[string]bool
	sortMode    fs.SortMode
	sortReverse bool
	showHidden  bool
	drives      []string
	driveIdx    int
	cfg         config.Config
	statusMsg   string
	modal       modalKind
	modalTitle  string
	modalBody   string
	promptLabel string
	promptInput string
}

// New constructs a Model starting at startDir.
func New(startDir string, cfg config.Config) (Model, error) {
	drives := fs.ListDrives()
	m := Model{
		width:      80,
		height:     24,
		dir:        startDir,
		selected:   make(map[string]bool),
		sortMode:   fs.SortName,
		showHidden: cfg.ShowHidden,
		drives:     drives,
		cfg:        cfg,
	}
	if err := m.reload(); err != nil {
		return m, err
	}
	return m, nil
}

func (m *Model) reload() error {
	entries, err := fs.List(m.dir, m.showHidden, m.sortMode, m.sortReverse)
	if err != nil {
		return err
	}
	m.entries = entries
	if m.cursor >= len(m.entries) {
		m.cursor = len(m.entries) - 1
	}
	if m.cursor < 0 {
		m.cursor = 0
	}
	m.ensureVisible()
	return nil
}

func (m *Model) listRows() int {
	r := m.height - 4
	if r < 3 {
		return 3
	}
	return r
}

func (m *Model) ensureVisible() {
	rows := m.listRows()
	visible := rows * 2
	if m.cursor < m.scroll {
		m.scroll = m.cursor
	}
	if m.cursor >= m.scroll+visible {
		m.scroll = m.cursor - visible + 1
	}
	if m.scroll < 0 {
		m.scroll = 0
	}
}

func (m Model) targets() []string {
	if len(m.selected) > 0 {
		var out []string
		for _, e := range m.entries {
			if m.selected[e.Path] {
				out = append(out, e.Path)
			}
		}
		if len(out) > 0 {
			return out
		}
	}
	if m.cursor >= 0 && m.cursor < len(m.entries) && !m.entries[m.cursor].IsUp {
		return []string{m.entries[m.cursor].Path}
	}
	return nil
}

func (m Model) currentEntry() (fs.Entry, bool) {
	if m.cursor < 0 || m.cursor >= len(m.entries) {
		return fs.Entry{}, false
	}
	return m.entries[m.cursor], true
}

func (m Model) Init() tea.Cmd {
	return nil
}

func (m Model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height
		m.ensureVisible()
		return m, nil
	case agentDoneMsg:
		if msg.err != nil {
			m.statusMsg = fmt.Sprintf("Command failed: %v", msg.err)
		} else {
			m.statusMsg = "Command finished"
		}
		_ = m.reload()
		return m, nil
	case tea.KeyMsg:
		if m.modal != modalNone {
			return m.updateModal(msg)
		}
		return m.updateMain(msg)
	}
	return m, nil
}

func (m Model) updateModal(msg tea.KeyMsg) (tea.Model, tea.Cmd) {
	key := msg.String()
	if key == "esc" || key == "ctrl+c" {
		m.modal = modalNone
		m.promptInput = ""
		return m, nil
	}
	if m.modal == modalHelp || m.modal == modalView {
		if key == "enter" || key == "q" || key == " " {
			m.modal = modalNone
		}
		return m, nil
	}
	if m.modal == modalDelete {
		if key == "enter" || key == "y" || key == "Y" {
			ts := m.targets()
			for _, t := range ts {
				if err := fs.Delete(t); err != nil {
					m.statusMsg = fmt.Sprintf("Delete failed: %v", err)
					m.modal = modalNone
					return m, nil
				}
				delete(m.selected, t)
			}
			m.statusMsg = fmt.Sprintf("Deleted %d item(s)", len(ts))
			m.modal = modalNone
			_ = m.reload()
		}
		return m, nil
	}

	// Text prompt modals
	switch key {
	case "enter":
		val := strings.TrimSpace(m.promptInput)
		kind := m.modal
		m.modal = modalNone
		m.promptInput = ""
		if val == "" {
			return m, nil
		}
		switch kind {
		case modalMkdir:
			if err := fs.Mkdir(m.dir, val); err != nil {
				m.statusMsg = fmt.Sprintf("Mkdir failed: %v", err)
			} else {
				m.statusMsg = "Created: " + val
			}
		case modalRename:
			if e, ok := m.currentEntry(); ok && !e.IsUp {
				if err := fs.Rename(e.Path, val); err != nil {
					m.statusMsg = fmt.Sprintf("Rename failed: %v", err)
				} else {
					m.statusMsg = "Renamed to: " + val
				}
			}
		case modalCopy:
			dst := resolvePath(m.dir, val)
			for _, t := range m.targets() {
				if err := fs.Copy(t, dst); err != nil {
					m.statusMsg = fmt.Sprintf("Copy failed: %v", err)
					_ = m.reload()
					return m, nil
				}
			}
			m.statusMsg = "Copied to: " + dst
			m.selected = make(map[string]bool)
		case modalMove:
			dst := resolvePath(m.dir, val)
			for _, t := range m.targets() {
				if err := fs.Move(t, dst); err != nil {
					m.statusMsg = fmt.Sprintf("Move failed: %v", err)
					_ = m.reload()
					return m, nil
				}
				delete(m.selected, t)
			}
			m.statusMsg = "Moved to: " + dst
		}
		_ = m.reload()
		return m, nil
	case "backspace":
		r := []rune(m.promptInput)
		if len(r) > 0 {
			m.promptInput = string(r[:len(r)-1])
		}
		return m, nil
	default:
		if len(msg.Runes) > 0 {
			m.promptInput += string(msg.Runes)
		}
		return m, nil
	}
}

func (m Model) updateMain(msg tea.KeyMsg) (tea.Model, tea.Cmd) {
	m.statusMsg = ""
	rows := m.listRows()
	action := keymap.Lookup(msg.String())

	switch action {
	case keymap.ActionUp:
		if m.cursor > 0 {
			m.cursor--
		}
	case keymap.ActionDown:
		if m.cursor < len(m.entries)-1 {
			m.cursor++
		}
	case keymap.ActionLeft:
		if m.cursor-rows >= 0 {
			m.cursor -= rows
		} else {
			m.cursor = 0
		}
	case keymap.ActionRight:
		if m.cursor+rows < len(m.entries) {
			m.cursor += rows
		} else if len(m.entries) > 0 {
			m.cursor = len(m.entries) - 1
		}
	case keymap.ActionPageUp:
		m.cursor -= rows * 2
		if m.cursor < 0 {
			m.cursor = 0
		}
	case keymap.ActionPageDown:
		m.cursor += rows * 2
		if m.cursor >= len(m.entries) {
			m.cursor = len(m.entries) - 1
		}
	case keymap.ActionHome:
		m.cursor = 0
	case keymap.ActionEnd:
		if len(m.entries) > 0 {
			m.cursor = len(m.entries) - 1
		}
	case keymap.ActionEnter:
		if e, ok := m.currentEntry(); ok {
			if e.IsDir {
				m.dir = e.Path
				m.cursor = 0
				m.scroll = 0
				if err := m.reload(); err != nil {
					m.statusMsg = fmt.Sprintf("Cannot open %s: %v", e.Path, err)
				}
			} else {
				return m.openViewer(e)
			}
		}
	case keymap.ActionParentDir:
		parent := filepath.Dir(m.dir)
		if parent != m.dir {
			m.dir = parent
			m.cursor = 0
			m.scroll = 0
			_ = m.reload()
		}
	case keymap.ActionToggleSelect:
		if e, ok := m.currentEntry(); ok && !e.IsUp {
			if m.selected[e.Path] {
				delete(m.selected, e.Path)
			} else {
				m.selected[e.Path] = true
			}
			if m.cursor < len(m.entries)-1 {
				m.cursor++
			}
		}
	case keymap.ActionSelectAll:
		if len(m.selected) > 0 {
			m.selected = make(map[string]bool)
		} else {
			for _, e := range m.entries {
				if !e.IsUp {
					m.selected[e.Path] = true
				}
			}
		}
	case keymap.ActionInvertSelect:
		for _, e := range m.entries {
			if e.IsUp {
				continue
			}
			if m.selected[e.Path] {
				delete(m.selected, e.Path)
			} else {
				m.selected[e.Path] = true
			}
		}
	case keymap.ActionCopy:
		if ts := m.targets(); len(ts) > 0 {
			m.modal = modalCopy
			m.modalTitle = fmt.Sprintf("Copy %d item(s)", len(ts))
			m.promptLabel = "Destination directory:"
			m.promptInput = m.dir
		}
	case keymap.ActionMove:
		if ts := m.targets(); len(ts) > 0 {
			m.modal = modalMove
			m.modalTitle = fmt.Sprintf("Move %d item(s)", len(ts))
			m.promptLabel = "Destination directory:"
			m.promptInput = m.dir
		}
	case keymap.ActionDelete:
		if ts := m.targets(); len(ts) > 0 {
			m.modal = modalDelete
			m.modalTitle = "Confirm Delete"
			m.modalBody = fmt.Sprintf("Delete %d item(s)? Press Enter or Y to confirm.", len(ts))
		}
	case keymap.ActionRename:
		if e, ok := m.currentEntry(); ok && !e.IsUp {
			m.modal = modalRename
			m.modalTitle = "Rename"
			m.promptLabel = "New name:"
			m.promptInput = e.Name
		}
	case keymap.ActionMkdir:
		m.modal = modalMkdir
		m.modalTitle = "Make Directory"
		m.promptLabel = "Directory name:"
		m.promptInput = ""
	case keymap.ActionSortName:
		m.sortMode = fs.SortName
		_ = m.reload()
	case keymap.ActionSortExt:
		m.sortMode = fs.SortExt
		_ = m.reload()
	case keymap.ActionSortSize:
		m.sortMode = fs.SortSize
		_ = m.reload()
	case keymap.ActionSortDate:
		m.sortMode = fs.SortDate
		_ = m.reload()
	case keymap.ActionSortNone:
		m.sortMode = fs.SortNone
		_ = m.reload()
	case keymap.ActionSortReverse:
		m.sortReverse = !m.sortReverse
		_ = m.reload()
	case keymap.ActionToggleHidden:
		m.showHidden = !m.showHidden
		_ = m.reload()
	case keymap.ActionDrivePrev:
		if len(m.drives) > 0 {
			m.driveIdx = (m.driveIdx - 1 + len(m.drives)) % len(m.drives)
			m.dir = m.drives[m.driveIdx]
			m.cursor = 0
			m.scroll = 0
			_ = m.reload()
		}
	case keymap.ActionDriveNext:
		if len(m.drives) > 0 {
			m.driveIdx = (m.driveIdx + 1) % len(m.drives)
			m.dir = m.drives[m.driveIdx]
			m.cursor = 0
			m.scroll = 0
			_ = m.reload()
		}
	case keymap.ActionRefresh:
		_ = m.reload()
		m.statusMsg = "Refreshed"
	case keymap.ActionHelp:
		m.modal = modalHelp
		m.modalTitle = "m11 Help (Mdir III keys)"
		m.modalBody = strings.Join([]string{
			"Arrows / hjkl : Move    Enter : Open / View    BS : Parent",
			"Space / Ins   : Tag     Alt-U : All/None       *  : Invert",
			"Alt-C/M/D/R/K : Copy / Move / Delete / Rename / Mkdir",
			"Alt-N/E/S/T/O : Sort Name/Ext/Size/Date/None   Alt-- : Rev",
			". : Hidden    [ / ] : Drive    F2..F9 : CLI Agents / Tools",
			"Alt-X / Ctrl-C : Quit",
		}, "\n")
	case keymap.ActionAgentF3:
		if e, ok := m.currentEntry(); ok && !e.IsDir {
			return m.openViewer(e)
		}
	case keymap.ActionAgentF2, keymap.ActionAgentF4, keymap.ActionAgentF5,
		keymap.ActionAgentF6, keymap.ActionAgentF7, keymap.ActionAgentF8, keymap.ActionAgentF9:
		return m.runAgentSlot(action)
	case keymap.ActionQuit:
		return m, tea.Quit
	}

	m.ensureVisible()
	return m, nil
}

func (m Model) openViewer(e fs.Entry) (tea.Model, tea.Cmd) {
	data, err := os.ReadFile(e.Path)
	if err != nil {
		m.statusMsg = fmt.Sprintf("Cannot read %s: %v", e.Name, err)
		return m, nil
	}
	text := string(data)
	lines := strings.Split(text, "\n")
	if len(lines) > 20 {
		lines = append(lines[:20], "... (truncated preview)")
	}
	m.modal = modalView
	m.modalTitle = "View: " + e.Name
	m.modalBody = strings.Join(lines, "\n")
	return m, nil
}

func (m Model) runAgentSlot(action keymap.Action) (tea.Model, tea.Cmd) {
	idx := int(action - keymap.ActionAgentF2)
	if idx < 0 || idx >= len(m.cfg.Agents) {
		return m, nil
	}
	slot := m.cfg.Agents[idx]
	cmdStr := strings.TrimSpace(slot.Command)
	if cmdStr == "" {
		if slot.Key == "f9" {
			return m.openShell()
		}
		m.statusMsg = slot.Label + ": not configured"
		return m, nil
	}

	curFile := m.dir
	if e, ok := m.currentEntry(); ok && !e.IsUp {
		curFile = e.Path
	}
	files := strings.Join(m.targets(), " ")
	if files == "" {
		files = curFile
	}
	cmdStr = strings.ReplaceAll(cmdStr, "{dir}", m.dir)
	cmdStr = strings.ReplaceAll(cmdStr, "{file}", curFile)
	cmdStr = strings.ReplaceAll(cmdStr, "{files}", files)

	var c *exec.Cmd
	if runtime.GOOS == "windows" {
		c = exec.Command("cmd.exe", "/c", cmdStr)
	} else {
		c = exec.Command("sh", "-c", cmdStr)
	}
	c.Dir = m.dir
	return m, tea.ExecProcess(c, func(err error) tea.Msg {
		return agentDoneMsg{err: err}
	})
}

func (m Model) openShell() (tea.Model, tea.Cmd) {
	var c *exec.Cmd
	if runtime.GOOS == "windows" {
		c = exec.Command("powershell.exe")
	} else {
		sh := os.Getenv("SHELL")
		if sh == "" {
			sh = "sh"
		}
		c = exec.Command(sh)
	}
	c.Dir = m.dir
	return m, tea.ExecProcess(c, func(err error) tea.Msg {
		return agentDoneMsg{err: err}
	})
}

func resolvePath(base, target string) string {
	if filepath.IsAbs(target) {
		return target
	}
	return filepath.Join(base, target)
}

func (m Model) View() string {
	return ui.Render(ui.ViewState{
		Width:       m.width,
		Height:      m.height,
		Dir:         m.dir,
		Entries:     m.entries,
		Cursor:      m.cursor,
		Scroll:      m.scroll,
		Selected:    m.selected,
		SortMode:    m.sortMode,
		SortReverse: m.sortReverse,
		ShowHidden:  m.showHidden,
		Drives:      m.drives,
		Agents:      m.cfg.Agents,
		StatusMsg:   m.statusMsg,
		ModalTitle:  m.modalTitle,
		ModalBody:   m.modalBody,
		PromptLabel: m.promptLabel,
		PromptInput: m.promptInput,
		ShowModal:   m.modal != modalNone,
	})
}
