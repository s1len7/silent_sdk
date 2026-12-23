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
	modalIntro
	modalMCD
	modalQCD
	modalMenu
	modalHelp
	modalView
	modalDelete
	modalCopy
	modalMove
	modalRename
	modalMkdir
	modalSelectPattern
	modalDeselectPattern
	modalOverwrite
	modalExecOptions
)

type agentDoneMsg struct {
	err error
}

// Model is the Bubble Tea state machine for m11.
type Model struct {
	width       int
	height      int
	dir         string
	history     []string
	lastFind    byte
	pendingDst  string
	pendingMove bool
	columns     int
	entries     []fs.Entry
	cursor      int
	scroll      int
	selected    map[string]bool
	sortMode    fs.SortMode
	sortReverse bool
	showHidden  bool
	drives      []string
	driveLabels map[string]string
	driveIdx    int
	cfg         config.Config
	orig        config.OriginalConfig
	statusMsg   string
	modal       modalKind
	modalTitle  string
	modalBody   string
	promptLabel string
	promptInput string
	modalItems  []string
	modalPaths  []string
	modalCursor int
}

// New constructs a Model starting at startDir.
func New(startDir string, cfg config.Config) (Model, error) {
	drives := fs.ListDrives()
	labels := make(map[string]string, len(drives))
	for _, d := range drives {
		labels[d] = fs.DriveLabel(d)
	}
	m := Model{
		width:       80,
		height:      24,
		dir:         startDir,
		selected:    make(map[string]bool),
		sortMode:    fs.SortNone,
		showHidden:  cfg.ShowHidden,
		drives:      drives,
		driveLabels: labels,
		cfg:         cfg,
		modal:       modalIntro,
	}
	if err := m.reload(); err != nil {
		return m, err
	}
	// 원본 M.CFG가 실행 파일 옆에 있으면 읽어 둔다.
	if exe, err := os.Executable(); err == nil {
		if orig, err := config.ReadOriginal(filepath.Join(filepath.Dir(exe), "M.CFG")); err == nil {
			m.orig = orig
			m.statusMsg = fmt.Sprintf("M.CFG loaded: %d extensions", len(orig.Extensions))
		}
	}
	return m, nil
}

func (m *Model) reload() error {
	entries, err := fs.List(m.dir, m.showHidden, m.sortMode, m.sortReverse)
	if err != nil {
		return err
	}
	// 보관: silent님 의견안(드라이브를 목록 끝에 항목으로 붙여 커서·Enter 이동)은
	// 원본 재구현으로 진입 불가능하게 두고 코드만 남긴다.
	if false {
		for _, d := range m.drives {
		letter := strings.ToUpper(strings.TrimSuffix(strings.TrimSuffix(d, `\`), ":"))
		if len(letter) > 1 {
			letter = letter[:1]
		}
		label := m.driveLabels[d]
		if label == "" {
			label = d
		}
			entries = append(entries, fs.Entry{
				Name:    "[-" + letter + "-] " + label,
				Path:    d,
				IsDir:   true,
				IsDrive: true,
			})
		}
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

// goTo는 직전 경로를 기록하고 새 경로로 이동한다.
// 백스페이스로 드라이브 변경 전 경로까지 되돌아갈 수 있다.
func (m *Model) goTo(dir string) error {
	if dir == m.dir {
		return nil
	}
	prev := m.dir
	m.dir = dir
	m.cursor = 0
	m.scroll = 0
	if err := m.reload(); err != nil {
		m.dir = prev
		_ = m.reload()
		return err
	}
	m.history = append(m.history, prev)
	return nil
}

func (m *Model) goBack() {
	if len(m.history) > 0 {
		prev := m.history[len(m.history)-1]
		m.history = m.history[:len(m.history)-1]
		m.dir = prev
		m.cursor = 0
		m.scroll = 0
		_ = m.reload()
		return
	}
	if parent := filepath.Dir(m.dir); parent != m.dir {
		m.dir = parent
		m.cursor = 0
		m.scroll = 0
		_ = m.reload()
	}
}

func (m *Model) listRows() int {
	maxRows := m.height - 6
	if maxRows < 3 {
		maxRows = 3
	}
	return maxRows
}

func (m *Model) ensureVisible() {
	rows := m.listRows()
	visible := rows * m.effectiveColumns()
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
	if m.cursor >= 0 && m.cursor < len(m.entries) && !m.entries[m.cursor].IsUp && !m.entries[m.cursor].IsDrive {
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
		if m.modal == modalIntro {
			if msg.String() == "ctrl+c" {
				return m, tea.Quit
			}
			m.modal = modalNone
			return m, nil
		}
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
	if m.modal == modalMCD || m.modal == modalQCD || m.modal == modalMenu {
		switch key {
		case "up", "k":
			if m.modalCursor > 0 {
				m.modalCursor--
			}
		case "down", "j":
			if m.modalCursor < len(m.modalItems)-1 {
				m.modalCursor++
			}
		case "enter":
			return m.selectListModal()
		case "ctrl+enter", "s", "S":
			if m.modal == modalQCD && m.modalCursor >= 0 && m.modalCursor < 10 {
				m.cfg.QCD[m.modalCursor] = m.dir
				_ = config.SaveQCD(m.cfg.QCD)
				m.openQCD()
			}
		case "delete":
			if m.modal == modalQCD && m.modalCursor >= 0 && m.modalCursor < 10 {
				m.cfg.QCD[m.modalCursor] = ""
				_ = config.SaveQCD(m.cfg.QCD)
				m.openQCD()
			}
		}
		m.refreshListModalBody()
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
		case modalSelectPattern, modalDeselectPattern:
			for _, e := range m.entries {
				if e.IsUp || e.IsDrive {
					continue
				}
				if ok, _ := filepath.Match(strings.ToLower(val), strings.ToLower(e.Name)); ok {
					if kind == modalSelectPattern {
						m.selected[e.Path] = true
					} else {
						delete(m.selected, e.Path)
					}
				}
			}
		case modalExecOptions:
			if e, ok := m.currentEntry(); ok && !e.IsDir {
				var c *exec.Cmd
				if runtime.GOOS == "windows" {
					c = exec.Command("cmd.exe", "/c", "start", "", e.Path, val)
				} else {
					c = exec.Command(e.Path, val)
				}
				c.Dir = m.dir
				_ = c.Start()
			}
		case modalMkdir:
			if err := fs.Mkdir(m.dir, val); err != nil {
				m.statusMsg = fmt.Sprintf("Mkdir failed: %v", err)
			} else {
				m.statusMsg = "Created: " + val
			}
		case modalRename:
			if m.pendingDst == "volume-label" {
				m.pendingDst = ""
				if runtime.GOOS == "windows" {
					drive := filepath.VolumeName(m.dir)
					if err := exec.Command("cmd.exe", "/c", "label", drive, val).Run(); err != nil {
						m.statusMsg = fmt.Sprintf("Label failed: %v", err)
					} else {
						m.statusMsg = "Label set: " + val
					}
				}
			} else if e, ok := m.currentEntry(); ok && !e.IsUp && !e.IsDrive {
				if err := fs.Rename(e.Path, val); err != nil {
					m.statusMsg = fmt.Sprintf("Rename failed: %v", err)
				} else {
					m.statusMsg = "Renamed to: " + val
				}
			}
		case modalCopy:
			dst := resolvePath(m.dir, val)
			if m.needsOverwrite(dst) {
				m.pendingDst, m.pendingMove = dst, false
				m.setListModal(modalOverwrite, "Overwrite?", []string{"Overwrite", "All", "Skip_All", "Skip", "Rename", "Newer"}, nil)
				return m, nil
			}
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
			if m.needsOverwrite(dst) {
				m.pendingDst, m.pendingMove = dst, true
				m.setListModal(modalOverwrite, "Overwrite?", []string{"Overwrite", "All", "Skip_All", "Skip", "Rename", "Newer"}, nil)
				return m, nil
			}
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
	// Shift+드라이브 문자: 원본 드라이브 전환 방식
	if len(msg.Runes) == 1 && msg.Runes[0] >= 'A' && msg.Runes[0] <= 'Z' {
		for i, d := range m.drives {
			if strings.HasPrefix(strings.ToUpper(d), string(msg.Runes[0])) {
				m.driveIdx = i
				_ = m.goTo(d)
				m.ensureVisible()
				return m, nil
			}
		}
	}
	// 영문자 빠른 찾기: 소문자는 해당 글자로 시작하는 항목으로 이동한다.
	if len(msg.Runes) == 1 && msg.Runes[0] >= 'a' && msg.Runes[0] <= 'z' {
		m.quickFind(byte(msg.Runes[0]), false)
		m.ensureVisible()
		return m, nil
	}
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
		m.cursor -= rows * m.effectiveColumns()
		if m.cursor < 0 {
			m.cursor = 0
		}
	case keymap.ActionPageDown:
		m.cursor += rows * m.effectiveColumns()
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
				if err := m.goTo(e.Path); err != nil {
					m.statusMsg = fmt.Sprintf("Cannot open %s: %v", e.Path, err)
				}
			} else {
				return m.executeFile(e)
			}
		}
	case keymap.ActionParentDir:
		m.goBack()
	case keymap.ActionToggleSelect:
		if e, ok := m.currentEntry(); ok && !e.IsUp && !e.IsDrive {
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
				if !e.IsUp && !e.IsDrive {
					m.selected[e.Path] = true
				}
			}
		}
	case keymap.ActionInvertSelect:
		for _, e := range m.entries {
			if e.IsUp || e.IsDrive {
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
	case keymap.ActionSortColor:
		m.sortMode = fs.SortColor
		_ = m.reload()
	case keymap.ActionSortExec:
		m.sortMode = fs.SortExec
		_ = m.reload()
	case keymap.ActionSelectPattern:
		m.modal = modalSelectPattern
		m.modalTitle = "Select Pattern"
		m.promptLabel = "Pattern (e.g. *.txt):"
		m.promptInput = ""
	case keymap.ActionDeselectPattern:
		m.modal = modalDeselectPattern
		m.modalTitle = "Deselect Pattern"
		m.promptLabel = "Pattern (e.g. *.txt):"
		m.promptInput = ""
	case keymap.ActionSelectSameExt:
		if e, ok := m.currentEntry(); ok && !e.IsDir {
			for _, x := range m.entries {
				if !x.IsDir && x.Ext() == e.Ext() {
					m.selected[x.Path] = true
				}
			}
		}
	case keymap.ActionQuickFindNext:
		if m.lastFind != 0 {
			m.quickFind(m.lastFind, true)
		}
	case keymap.ActionExecuteOptions:
		if e, ok := m.currentEntry(); ok && !e.IsDir {
			m.modal = modalExecOptions
			m.modalTitle = "Execute Options"
			m.promptLabel = "Options for " + e.Name + ":"
			m.promptInput = ""
		}
	case keymap.ActionParent:
		parent := filepath.Dir(m.dir)
		if parent != m.dir {
			_ = m.goTo(parent)
		}
	case keymap.ActionRoot:
		root := filepath.VolumeName(m.dir) + string(filepath.Separator)
		_ = m.goTo(root)
	case keymap.ActionColumns:
		if n := int(msg.Runes[len(msg.Runes)-1] - '0'); n >= 0 && n <= 6 {
			m.columns = n
		}
	case keymap.ActionToggleHidden:
		m.showHidden = !m.showHidden
		_ = m.reload()
	case keymap.ActionDrivePrev:
		if len(m.drives) > 0 {
			m.driveIdx = (m.driveIdx - 1 + len(m.drives)) % len(m.drives)
			m.statusMsg = "Drive " + m.drives[m.driveIdx]
		}
	case keymap.ActionDriveNext:
		if len(m.drives) > 0 {
			m.driveIdx = (m.driveIdx + 1) % len(m.drives)
			m.statusMsg = "Drive " + m.drives[m.driveIdx]
		}
	case keymap.ActionRefresh:
		_ = m.reload()
		m.statusMsg = "Refreshed"
	case keymap.ActionHelp:
		m.modal = modalHelp
		m.modalTitle = "m11 Help (Mdir III keys)"
		m.modalBody = strings.Join([]string{
			"Arrows / hjkl : Move    Enter : Open / View    BS : Back",
			"Space / Ins   : Tag     Alt-U : All/None       *  : Invert",
			"Alt-C/M/D/R/K : Copy / Move / Delete / Rename / Mkdir",
			"Alt-N/E/S/T/O : Sort Name/Ext/Size/Date/None   Alt-- : Rev",
			". : Hidden    [ / ] : Drive    F2..F9 : CLI Agents / Tools",
			"F10 : MCD     F11 : QCD       F12 : Menu   Shift+Letter : Drive",
			"Alt-X / Ctrl-C : Quit",
		}, "\n")
	case keymap.ActionAgentF3:
		if e, ok := m.currentEntry(); ok && !e.IsDir {
			return m.openViewer(e)
		}
	case keymap.ActionAgentF2, keymap.ActionAgentF4, keymap.ActionAgentF5,
		keymap.ActionAgentF6, keymap.ActionAgentF7, keymap.ActionAgentF8, keymap.ActionAgentF9:
		return m.runAgentSlot(action)
	case keymap.ActionMCD:
		m.openMCD()
	case keymap.ActionQCD:
		m.openQCD()
	case keymap.ActionMenu:
		m.openMenu()
	case keymap.ActionQuit:
		return m, tea.Quit
	}

	m.ensureVisible()
	return m, nil
}

// executeFile은 원본처럼 Enter로 파일을 실행한다.
func (m Model) executeFile(e fs.Entry) (tea.Model, tea.Cmd) {
	var c *exec.Cmd
	if runtime.GOOS == "windows" {
		c = exec.Command("cmd.exe", "/c", "start", "", e.Path)
	} else {
		c = exec.Command("sh", "-c", "xdg-open \"$1\"", "sh", e.Path)
	}
	c.Dir = m.dir
	return m, tea.ExecProcess(c, func(err error) tea.Msg {
		return agentDoneMsg{err: err}
	})
}

func (m *Model) quickFind(letter byte, next bool) {
	m.lastFind = letter
	start := 0
	if next {
		start = m.cursor + 1
	}
	for i := 0; i < len(m.entries); i++ {
		idx := (start + i) % len(m.entries)
		name := strings.ToLower(m.entries[idx].Name)
		if len(name) > 0 && name[0] == letter {
			m.cursor = idx
			return
		}
	}
}

// 보관: 팝업 뷰어는 원본 재구현으로 진입 불가능하게 두고 코드만 남긴다.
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

// 보관: F9 셸 실행은 원본 재구현으로 진입 불가능하게 두고 코드만 남긴다.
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
		ShowModal:   m.modal != modalNone && m.modal != modalIntro,
		ShowIntro:   m.modal == modalIntro,
		ListRows:    m.listRows(),
		ListCols:    m.effectiveColumns(),
		DriveLabels: m.driveLabels,
	})
}

// openMCD는 F10 디렉토리 관리기 모달을 연다. 드라이브와 하위 디렉토리로 이동한다.
func (m *Model) openMCD() {
	var items, paths []string
	for _, d := range m.drives {
		items = append(items, d)
		paths = append(paths, d)
		m.appendTree(&items, &paths, d, 1, 2)
	}
	m.setListModal(modalMCD, "MCD - Directory Manager (F10)", items, paths)
}

// appendTree는 MCD 트리 표시용으로 하위 디렉토리를 들여써 나열한다.
func (m *Model) appendTree(items, paths *[]string, dir string, depth, maxDepth int) {
	if depth > maxDepth {
		return
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return
	}
	for _, e := range entries {
		if !e.IsDir() || strings.HasPrefix(e.Name(), ".") {
			continue
		}
		p := filepath.Join(dir, e.Name())
		*items = append(*items, strings.Repeat("  ", depth)+e.Name())
		*paths = append(*paths, p)
		m.appendTree(items, paths, p, depth+1, maxDepth)
	}
}

// openQCD는 F11 QCD 드라이브 선택 모달을 연다.
func (m *Model) openQCD() {
	// QCD는 저장한 디렉토리 10곳으로 빠르게 이동하는 기능이다.
	var items, paths []string
	for i, s := range m.cfg.QCD {
		label := s
		if label == "" {
			label = "(empty)"
		}
		items = append(items, fmt.Sprintf("%d. %s", i+1, label))
		paths = append(paths, s)
	}
	m.setListModal(modalQCD, "Quick Change Directory(QCD) S:Save Del:Clear", items, paths)
}

// openMenu는 F12 풀다운 메뉴 모달을 연다.
func (m *Model) openMenu() {
	// 덤프에서 확인한 원본 풀다운 메뉴 항목이다.
	items := []string{"About", "Help (F1)", "View environment", "Parking (Ctrl-P)",
		"Volume label (Ctrl-V)", "Format (Ctrl-F)", "diskCopy (Ctrl-C)",
		"Screen saver (Ctrl-S)", "DOS command (/)", "DOS command(swap) (?)",
		"Quit to dos (Alt-X)"}
	m.setListModal(modalMenu, "Menu (F12)", items, nil)
}

func (m *Model) setListModal(kind modalKind, title string, items, paths []string) {
	m.modal = kind
	m.modalTitle = title
	m.modalItems = items
	m.modalPaths = paths
	m.modalCursor = 0
	m.refreshListModalBody()
}

func (m *Model) refreshListModalBody() {
	var lines []string
	for i, item := range m.modalItems {
		mark := "  "
		if i == m.modalCursor {
			mark = "> "
		}
		lines = append(lines, mark+item)
	}
	m.modalBody = strings.Join(lines, "\n")
}

func (m Model) selectListModal() (tea.Model, tea.Cmd) {
	kind := m.modal
	idx := m.modalCursor
	m.modal = modalNone
	switch kind {
	case modalMCD, modalQCD:
		if idx >= 0 && idx < len(m.modalPaths) && m.modalPaths[idx] != "" {
			if err := m.goTo(m.modalPaths[idx]); err != nil {
				m.statusMsg = fmt.Sprintf("Cannot open %s: %v", m.modalPaths[idx], err)
			}
		}
	case modalOverwrite:
		dst := m.pendingDst
		switch idx {
		case 0, 1: // Overwrite, All
			m.doCopyMove(dst)
		case 4: // Rename
			m.modal = modalRename
			m.modalTitle = "Rename"
			m.promptLabel = "New name:"
			m.promptInput = ""
		case 5: // Newer
			for _, src := range m.targets() {
				si, serr := os.Stat(src)
				di, derr := os.Stat(filepath.Join(dst, filepath.Base(src)))
				if serr == nil && (derr != nil || si.ModTime().After(di.ModTime())) {
					if m.pendingMove {
						_ = fs.Move(src, dst)
					} else {
						_ = fs.Copy(src, dst)
					}
				}
			}
			_ = m.reload()
		default: // Skip, Skip_All
			m.statusMsg = "Skipped"
		}
	case modalMenu:
		switch idx {
		case 0:
			m.modal = modalHelp
			m.modalTitle = "About"
			m.modalBody = "M11\nFile Manager for Windows 11"
		case 1:
			m.modal = modalHelp
			m.modalTitle = "m11 Help (Mdir III keys)"
			m.modalBody = "F1 Help  F10 MCD  F11 QCD  F12 Menu  Alt-X Quit"
		case 2:
			m.modal = modalHelp
			m.modalTitle = "Environment"
			m.modalBody = "Dir: " + m.dir + "\nHome: " + os.Getenv("USERPROFILE")
		case 4:
			m.modal = modalRename
			m.modalTitle = "Volume label"
			m.promptLabel = "New label for current drive:"
			m.promptInput = ""
			m.pendingDst = "volume-label"
		case 7:
			if runtime.GOOS == "windows" {
				_ = exec.Command("rundll32.exe", "user32.dll,LockWorkStation").Start()
			}
			m.statusMsg = "Screen saver"
		case 8, 9:
			if runtime.GOOS == "windows" {
				c := exec.Command("cmd.exe", "/c", "start", "", "cmd.exe")
				c.Dir = m.dir
				_ = c.Start()
			}
			m.statusMsg = "DOS command"
		case 10:
			return m, tea.Quit
		default:
			m.statusMsg = "Not implemented yet"
		}
	}
	m.ensureVisible()
	return m, nil
}

func (m Model) needsOverwrite(dst string) bool {
	for _, src := range m.targets() {
		if _, err := os.Stat(filepath.Join(dst, filepath.Base(src))); err == nil {
			return true
		}
	}
	return false
}

func (m *Model) doCopyMove(dst string) {
	for _, src := range m.targets() {
		var err error
		if m.pendingMove {
			err = fs.Move(src, dst)
		} else {
			err = fs.Copy(src, dst)
		}
		if err != nil {
			m.statusMsg = fmt.Sprintf("Failed: %v", err)
			break
		}
	}
	m.selected = make(map[string]bool)
	_ = m.reload()
}

func (m Model) effectiveColumns() int {
	if m.columns >= 1 && m.columns <= 6 {
		return m.columns
	}
	return 2
}
