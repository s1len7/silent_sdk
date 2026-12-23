package ui

import (
	"fmt"
	"strings"

	"github.com/charmbracelet/lipgloss"
	"github.com/s1len7/silent_sdk/tools/m11/internal/config"
	"github.com/s1len7/silent_sdk/tools/m11/internal/fs"
)

// Styles aligned with the Mdir III 3.10 capture notes in docs/ui-spec.md.
var (
	topBarStyle    = lipgloss.NewStyle().Background(lipgloss.Color("0")).Foreground(lipgloss.Color("15"))
	pathBarStyle   = lipgloss.NewStyle().Background(lipgloss.Color("0")).Foreground(lipgloss.Color("14"))
	statusBarStyle = lipgloss.NewStyle().Background(lipgloss.Color("0")).Foreground(lipgloss.Color("15"))
	cursorStyle    = lipgloss.NewStyle().Background(lipgloss.Color("1")).Foreground(lipgloss.Color("15")).Bold(true)
	selectedStyle  = lipgloss.NewStyle().Foreground(lipgloss.Color("11")).Bold(true)
	dirStyle       = lipgloss.NewStyle().Foreground(lipgloss.Color("208"))
	execStyle      = lipgloss.NewStyle().Foreground(lipgloss.Color("10"))
	fileStyle      = lipgloss.NewStyle().Foreground(lipgloss.Color("14"))
	dimStyle       = lipgloss.NewStyle().Foreground(lipgloss.Color("14"))
	modalBoxStyle  = lipgloss.NewStyle().Border(lipgloss.DoubleBorder()).BorderForeground(lipgloss.Color("14")).Background(lipgloss.Color("4")).Foreground(lipgloss.Color("15")).Padding(1, 2)
)

// ViewState is the immutable snapshot passed from app.Model into Render.
type ViewState struct {
	Width       int
	Height      int
	Dir         string
	Entries     []fs.Entry
	Cursor      int
	Scroll      int
	Selected    map[string]bool
	SortMode    fs.SortMode
	SortReverse bool
	ShowHidden  bool
	Drives      []string
	Agents      []config.AgentSlot
	StatusMsg   string
	ModalTitle  string
	ModalBody   string
	PromptLabel string
	PromptInput string
	ShowModal   bool
}

// Render builds the complete full-screen terminal view.
func Render(s ViewState) string {
	w := s.Width
	if w < 40 {
		w = 80
	}
	h := s.Height
	if h < 10 {
		h = 24
	}

	var b strings.Builder

	// 1. Top function-key bar (F2..F9 CLI agent slots)
	var slots []string
	for _, a := range s.Agents {
		slots = append(slots, a.Label)
	}
	topText := " " + strings.Join(slots, "  ")
	b.WriteString(padLine(topBarStyle, topText, w))
	b.WriteByte('\n')

	// 2. Path & sort bar
	rev := "+"
	if s.SortReverse {
		rev = "-"
	}
	hid := ""
	if s.ShowHidden {
		hid = " [DOT]"
	}
	left := fmt.Sprintf(" Path: %s", s.Dir)
	right := fmt.Sprintf("Sort:%s%s%s ", s.SortMode.String(), rev, hid)
	gap := w - lipgloss.Width(left) - lipgloss.Width(right)
	if gap < 1 {
		gap = 1
	}
	b.WriteString(padLine(pathBarStyle, left+strings.Repeat(" ", gap)+right, w))
	b.WriteByte('\n')

	// 3. Two-column file list body
	listRows := h - 3
	if listRows < 3 {
		listRows = 3
	}
	colW := (w - 1) / 2
	if colW < 20 {
		colW = 20
	}

	var dirCount, fileCount, selCount int
	var totalBytes int64
	for _, e := range s.Entries {
		if e.IsUp {
			continue
		}
		if e.IsDir {
			dirCount++
		} else {
			fileCount++
			totalBytes += e.Size
		}
		if s.Selected[e.Path] {
			selCount++
		}
	}

	for r := 0; r < listRows; r++ {
		leftIdx := s.Scroll + r
		rightIdx := s.Scroll + listRows + r
		leftCell := renderCell(s, leftIdx, colW)
		rightCell := renderCell(s, rightIdx, w-colW-1)
		b.WriteString(leftCell)
		b.WriteString(dimStyle.Render("│"))
		b.WriteString(rightCell)
		b.WriteByte('\n')
	}

	// 4. Status bar
	stat := fmt.Sprintf(" Files:%d  Dirs:%d  Total:%s  Sel:%d  Drives:%s  10=MCD 11=QCD 12=Menu",
		fileCount, dirCount, humanSize(totalBytes), selCount, strings.Join(s.Drives, ","))
	if s.StatusMsg != "" {
		stat = " " + s.StatusMsg
	}
	b.WriteString(padLine(statusBarStyle, stat, w))

	out := b.String()
	if s.ShowModal {
		return overlayModal(s, w, h)
	}
	return out
}

func renderCell(s ViewState, idx, width int) string {
	if idx < 0 || idx >= len(s.Entries) {
		return strings.Repeat(" ", width)
	}
	e := s.Entries[idx]
	mark := " "
	if s.Selected[e.Path] {
		mark = "*"
	}
	var sizeCol string
	if e.IsDir {
		sizeCol = "<DIR>"
	} else {
		sizeCol = humanSize(e.Size)
	}
	timeCol := ""
	if !e.IsUp && !e.ModTime.IsZero() {
		timeCol = e.ModTime.Format("01-02 15:04")
	}
	nameW := width - 26
	if nameW < 8 {
		nameW = 8
	}
	base, ext := splitExt(e.Name)
	name := truncate(base, nameW)
	line := fmt.Sprintf("%s%-*s %-4s %6s %11s", mark, nameW, name, truncate(ext, 4), sizeCol, timeCol)
	line = truncate(line, width)
	if pad := width - len([]rune(line)); pad > 0 {
		line += strings.Repeat(" ", pad)
	}

	if idx == s.Cursor {
		return cursorStyle.Render(line)
	}
	if s.Selected[e.Path] {
		return selectedStyle.Render(line)
	}
	if e.IsDir {
		return dirStyle.Render(line)
	}
	if e.IsExec {
		return execStyle.Render(line)
	}
	return fileStyle.Render(line)
}

func overlayModal(s ViewState, w, h int) string {
	content := s.ModalTitle
	if s.ModalBody != "" {
		content += "\n\n" + s.ModalBody
	}
	if s.PromptLabel != "" {
		content += "\n\n" + s.PromptLabel + "\n> " + s.PromptInput + "_"
	}
	content += "\n\n[Enter: Confirm | Esc: Cancel]"
	box := modalBoxStyle.Width(minInt(w-6, 72)).Render(content)
	return lipgloss.Place(w, h, lipgloss.Center, lipgloss.Center, box)
}

func padLine(style lipgloss.Style, text string, width int) string {
	if len([]rune(text)) > width {
		text = truncate(text, width)
	}
	if pad := width - len([]rune(text)); pad > 0 {
		text += strings.Repeat(" ", pad)
	}
	return style.Render(text)
}

func truncate(s string, max int) string {
	r := []rune(s)
	if len(r) <= max {
		return s
	}
	if max <= 1 {
		return string(r[:max])
	}
	return string(r[:max-1]) + "…"
}

func humanSize(n int64) string {
	switch {
	case n >= 1<<30:
		return fmt.Sprintf("%.1fG", float64(n)/(1<<30))
	case n >= 1<<20:
		return fmt.Sprintf("%.1fM", float64(n)/(1<<20))
	case n >= 1<<10:
		return fmt.Sprintf("%.1fK", float64(n)/(1<<10))
	default:
		return fmt.Sprintf("%dB", n)
	}
}

func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}

func splitExt(name string) (string, string) {
	for i := len(name) - 1; i > 0; i-- {
		if name[i] == '.' {
			return name[:i], name[i+1:]
		}
	}
	return name, ""
}
