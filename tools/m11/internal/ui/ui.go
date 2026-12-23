package ui

import (
	"fmt"
	"strings"
	"time"

	"github.com/charmbracelet/lipgloss"
	"github.com/s1len7/silent_sdk/tools/m11/internal/config"
	"github.com/s1len7/silent_sdk/tools/m11/internal/fs"
)

// VGA 팔레트 색상값은 원본 캡처(tmp/mdir310/captures/main-initial.avi)에서
// 프레임 픽셀을 직접 뽑아 확인한 값이다.
const (
	vgaBlack   = "#000000"
	vgaCyan    = "#00AAAA"
	vgaMagenta = "#AA00AA"
	vgaBrown   = "#AA5500"
	vgaGray    = "#AAAAAA"
	vgaLtGreen = "#55FF55"
	vgaLtCyan  = "#55FFFF"
	vgaLtRed   = "#FF5555"
	vgaYellow  = "#FFFF55"
	vgaWhite   = "#FFFFFF"
)

var (
	topBarStyle    = lipgloss.NewStyle().Background(lipgloss.Color(vgaCyan)).Foreground(lipgloss.Color(vgaWhite))
	topNumStyle    = lipgloss.NewStyle().Background(lipgloss.Color(vgaCyan)).Foreground(lipgloss.Color(vgaYellow))
	pathBarStyle   = lipgloss.NewStyle().Background(lipgloss.Color(vgaGray)).Foreground(lipgloss.Color(vgaBlack))
	ruleStyle      = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaCyan))
	statusBarStyle = lipgloss.NewStyle().Background(lipgloss.Color(vgaGray)).Foreground(lipgloss.Color(vgaBlack))
	bottomBarStyle = lipgloss.NewStyle().Background(lipgloss.Color(vgaCyan)).Foreground(lipgloss.Color(vgaWhite))
	bottomNumStyle = lipgloss.NewStyle().Background(lipgloss.Color(vgaCyan)).Foreground(lipgloss.Color(vgaYellow))
	cursorStyle    = lipgloss.NewStyle().Background(lipgloss.Color(vgaLtRed)).Foreground(lipgloss.Color(vgaBlack))
	selectedStyle  = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaWhite)).Bold(true)
	dirStyle       = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaBrown))
	execStyle      = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaLtGreen))
	batStyle       = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaYellow))
	docStyle       = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaCyan))
	fileStyle      = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaGray))
	metaStyle      = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaGray))
	driveStyle     = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaBrown))
	driveCurStyle  = lipgloss.NewStyle().Foreground(lipgloss.Color(vgaYellow)).Bold(true)
	introBoxStyle  = lipgloss.NewStyle().Border(lipgloss.DoubleBorder()).BorderForeground(lipgloss.Color(vgaWhite)).Background(lipgloss.Color(vgaMagenta)).Foreground(lipgloss.Color(vgaWhite)).Padding(1, 2).Align(lipgloss.Center)
	modalBoxStyle  = lipgloss.NewStyle().Border(lipgloss.DoubleBorder()).BorderForeground(lipgloss.Color(vgaLtCyan)).Background(lipgloss.Color("#0000AA")).Foreground(lipgloss.Color(vgaWhite)).Padding(1, 2)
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
	ShowIntro   bool
	ListRows    int
	ListCols    int
	DriveLabels map[string]string
}

// 보관: 동적 열 수는 원본 재구현(2열 고정)으로 진입 불가능하게 두고 코드만 남긴다.
// Columns는 터미널 너비에 따라 파일 목록 열 수를 정한다.
// 열 하나가 최소 39칸은 돼야 이름·크기·날짜가 잘리지 않는다.
func Columns(w int) int {
	cols := (w - 1) / 39
	if cols < 1 {
		cols = 1
	}
	if cols > 6 {
		cols = 6
	}
	return cols
}

// Render builds the complete full-screen terminal view.
func Render(s ViewState) string {
	w := s.Width
	if w < 40 {
		w = 80
	}
	h := s.Height
	if h < 12 {
		h = 25
	}

	var b strings.Builder

	// 1. 상단 펑션키 메뉴줄: 청록 배경, 번호는 노랑, 라벨은 흰색
	b.WriteString(renderTopBar(s, w))
	b.WriteByte('\n')

	// 2. 경로 줄: 회색 배경, 오른쪽에 현재 드라이브
	drive := ""
	if len(s.Dir) >= 2 && s.Dir[1] == ':' {
		drive = fmt.Sprintf("Volume [%s_DRIVE]", strings.ToUpper(s.Dir[:1]))
	}
	left := fmt.Sprintf("Path %s\\*.*", strings.TrimSuffix(s.Dir, `\`))
	gap := w - lipgloss.Width(left) - lipgloss.Width(drive)
	if gap < 1 {
		gap = 1
	}
	b.WriteString(padLine(pathBarStyle, left+strings.Repeat(" ", gap)+drive, w))
	b.WriteByte('\n')

	// 3. 이중선
	b.WriteString(ruleStyle.Render(strings.Repeat("═", w)))
	b.WriteByte('\n')

	// 4. 파일 목록. 열 수는 터미널 너비에 따라 동적으로 정한다.
	listArea := h - 6
	if listArea < 3 {
		listArea = 3
	}
	listRows := s.ListRows
	if listRows < 1 || listRows > listArea {
		listRows = listArea
	}
	cols := s.ListCols
	if cols < 1 {
		cols = Columns(w)
	}
	colW := (w - 1 - (cols - 1)) / cols
	if colW < 20 {
		colW = 20
	}

	var dirCount, fileCount, selCount int
	var totalBytes int64
	for _, e := range s.Entries {
		if e.IsUp || e.IsDrive {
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

	driveLines := driveListLines(s)
	for r := 0; r < listArea; r++ {
		cells := make([]string, cols)
		for c := 0; c < cols; c++ {
			idx := s.Scroll + c*listRows + r
			driveRow := r - (listArea - len(driveLines))
			if c == cols-1 && driveRow >= 0 && driveRow < len(driveLines) && idx >= len(s.Entries) {
				cell := driveLines[driveRow]
				if pad := colW - lipgloss.Width(cell); pad > 0 {
					cell += strings.Repeat(" ", pad)
				}
				cells[c] = cell
			} else {
				cells[c] = renderCell(s, idx, colW)
			}
		}
		line := strings.Join(cells, ruleStyle.Render("│"))
		if pad := w - 1 - lipgloss.Width(line); pad > 0 {
			line += strings.Repeat(" ", pad)
		}
		b.WriteString(line)
		b.WriteString(scrollbarChar(s, r, listArea))
		b.WriteByte('\n')
	}

	// 5. 이중선
	b.WriteString(ruleStyle.Render(strings.Repeat("═", w)))
	b.WriteByte('\n')

	// 6. 상태줄: 회색 배경
	stat := fmt.Sprintf(" %d File   %d Dir   %s Byte   %s byte free   10=MCD 11=QCD 12=Menu",
		fileCount, dirCount, commaInt(totalBytes), commaInt(fs.FreeBytes(s.Dir)))
	_ = selCount
	if s.StatusMsg != "" {
		stat = " " + s.StatusMsg
	}
	b.WriteString(padLine(statusBarStyle, stat, w))
	b.WriteByte('\n')

	// 7. 하단 줄: 청록 배경, 현재 항목 정보와 10=MCD 11=QCD 12=Menu
	b.WriteString(renderBottomBar(s, w))

	out := b.String()
	if s.ShowIntro {
		return overlayBox(out, introBox(w), w, h)
	}
	if s.ShowModal {
		return overlayBox(out, modalBox(s, w), w, h)
	}
	return out
}

func renderTopBar(s ViewState, w int) string {
	if len(s.Agents) == 0 {
		return padLine(topBarStyle, "", w)
	}
	segW := w / len(s.Agents)
	var b strings.Builder
	used := 0
	for i, a := range s.Agents {
		num, label := splitLabel(a.Label)
		seg := topNumStyle.Render(num) + topBarStyle.Render(label)
		sw := segW
		if i == len(s.Agents)-1 {
			sw = w - used
		}
		if pad := sw - lipgloss.Width(seg) - 1; pad > 0 {
			seg += topBarStyle.Render(strings.Repeat(" ", pad))
		}
		if i < len(s.Agents)-1 {
			seg += topBarStyle.Render("│")
		} else if pad := sw - lipgloss.Width(seg); pad > 0 {
			seg += topBarStyle.Render(strings.Repeat(" ", pad))
		}
		b.WriteString(seg)
		used += sw
	}
	return b.String()
}

// splitLabel은 "2:Cline"을 번호 "2"와 라벨 "Cline"으로 나눈다.
func splitLabel(label string) (string, string) {
	if i := strings.Index(label, ":"); i > 0 {
		return label[:i], label[i+1:]
	}
	return "", label
}

func renderBottomBar(s ViewState, w int) string {
	now := time.Now().Format("06-01-02 3:04:05pm")
	left := "Directory"
	if s.Cursor >= 0 && s.Cursor < len(s.Entries) {
		e := s.Entries[s.Cursor]
		if e.IsUp {
			left = "Directory [ Up-Dir ]"
		} else if e.IsDir {
			left = "Directory " + e.Name
		} else {
			left = e.Name
		}
	}
	right := bottomNumStyle.Render("10") + bottomBarStyle.Render("=MCD ") +
		bottomNumStyle.Render("11") + bottomBarStyle.Render("=QCD ") +
		bottomNumStyle.Render("12") + bottomBarStyle.Render("=Menu")
	mid := bottomBarStyle.Render("│" + now + "│")
	leftSeg := bottomBarStyle.Render(left)
	gap := w - lipgloss.Width(leftSeg) - lipgloss.Width(mid) - lipgloss.Width(right)
	if gap < 1 {
		gap = 1
	}
	return leftSeg + bottomBarStyle.Render(strings.Repeat(" ", gap)) + mid + right
}

// driveListLines는 드라이브 목록 줄을 만든다. 현재 드라이브는 노랑으로 표시한다.
func driveListLines(s ViewState) []string {
	cur := ""
	if len(s.Dir) >= 2 && s.Dir[1] == ':' {
		cur = strings.ToUpper(s.Dir[:1])
	}
	var lines []string
	for _, d := range s.Drives {
		letter := strings.ToUpper(strings.TrimSuffix(strings.TrimSuffix(d, `\`), ":"))
		if len(letter) > 1 {
			letter = letter[:1]
		}
		label := s.DriveLabels[d]
		if label == "" {
			label = d
		}
		text := "[-" + letter + "-] " + label
		if letter == cur {
			lines = append(lines, driveCurStyle.Render(text))
		} else {
			lines = append(lines, driveStyle.Render(text))
		}
	}
	return lines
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
	if e.IsDrive {
		style := driveStyle
		if len(s.Dir) >= 2 && strings.HasPrefix(strings.ToUpper(e.Path), strings.ToUpper(s.Dir[:1])) {
			style = driveCurStyle
		}
		if idx == s.Cursor {
			style = cursorStyle
		}
		cell := mark + e.Name
		if pad := width - lipgloss.Width(cell); pad > 0 {
			cell += strings.Repeat(" ", pad)
		}
		return style.Render(cell)
	}
	var sizeCol string
	if e.IsUp {
		sizeCol = "[ Up-Dir ]"
	} else if e.IsDir {
		sizeCol = "<DIR>"
	} else {
		sizeCol = commaInt(e.Size)
	}
	timeCol := ""
	if !e.ModTime.IsZero() {
		timeCol = formatDateTime(e.ModTime)
	}
	// 열 구성: 선택표시 이름 확장자 크기 날짜시각
	meta := fmt.Sprintf("%10s %15s", sizeCol, timeCol)
	nameW := width - lipgloss.Width(meta) - 6
	if nameW > 30 {
		nameW = 30
	}
	if nameW < 6 {
		nameW = 6
	}
	base, ext := splitExt(e.Name)
	if e.IsUp {
		base, ext = "..", ""
	}
	namePart := fmt.Sprintf("%s%-*s %-4s", mark, nameW, truncate(base, nameW), truncate(strings.ToUpper(ext), 4))
	line := namePart + meta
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
	// 이름·확장자는 종류별 색, 크기·날짜는 회색
	nameRendered := nameStyle(e, ext).Render(truncate(namePart, width))
	metaRendered := metaStyle.Render(truncate(meta, maxInt(0, width-lipgloss.Width(namePart))))
	out := nameRendered + metaRendered
	if pad := width - lipgloss.Width(out); pad > 0 {
		out += strings.Repeat(" ", pad)
	}
	return out
}

func nameStyle(e fs.Entry, ext string) lipgloss.Style {
	if e.IsDir || e.IsUp {
		return dirStyle
	}
	switch strings.ToLower(ext) {
	case "exe", "com":
		return execStyle
	case "bat", "cmd":
		return batStyle
	case "doc", "txt", "md", "hlp":
		return docStyle
	default:
		return fileStyle
	}
}

func introBox(w int) string {
	title := lipgloss.NewStyle().Background(lipgloss.Color(vgaWhite)).Foreground(lipgloss.Color(vgaBlack)).Render(" M11 ")
	body := title + "\n\n" +
		"File Manager for Windows 11\n" +
		lipgloss.NewStyle().Foreground(lipgloss.Color(vgaYellow)).Render("Personal use only")
	return introBoxStyle.Width(minInt(w-6, 40)).Render(body)
}

// overlayBox는 메인 화면 줄 위에 팝업 상자를 겹쳐 그린다.
// 상자 밖 영역은 메인 화면이 그대로 보인다.
func overlayBox(base, box string, w, h int) string {
	baseLines := strings.Split(base, "\n")
	boxLines := strings.Split(box, "\n")
	boxW := 0
	for _, l := range boxLines {
		if lw := lipgloss.Width(l); lw > boxW {
			boxW = lw
		}
	}
	startY := (h - len(boxLines)) / 2
	if startY < 0 {
		startY = 0
	}
	startX := (w - boxW) / 2
	if startX < 0 {
		startX = 0
	}
	for i, bl := range boxLines {
		y := startY + i
		if y < 0 || y >= len(baseLines) {
			continue
		}
		line := baseLines[y]
		if pad := w - lipgloss.Width(line); pad > 0 {
			line += strings.Repeat(" ", pad)
		}
		left := cutANSI(line, 0, startX)
		if pad := startX - lipgloss.Width(left); pad > 0 {
			left += strings.Repeat(" ", pad)
		}
		right := cutANSI(line, startX+boxW, w)
		baseLines[y] = left + bl + right
	}
	return strings.Join(baseLines, "\n")
}

// scrollbarChar는 오른쪽 끝 스크롤바 한 칸을 그린다.
func scrollbarChar(s ViewState, row, area int) string {
	style := lipgloss.NewStyle().Background(lipgloss.Color(vgaCyan)).Foreground(lipgloss.Color(vgaBlack))
	if row == 0 {
		return style.Render("▲")
	}
	if row == area-1 {
		return style.Render("▼")
	}
	total := len(s.Entries)
	visible := s.ListRows * maxInt(1, s.ListCols)
	if total <= visible || visible <= 0 {
		return style.Render("│")
	}
	thumb := area * visible / total
	if thumb < 1 {
		thumb = 1
	}
	start := 1 + (area-2-thumb)*s.Scroll/(total-visible+1)
	if row >= start && row < start+thumb {
		return style.Render("█")
	}
	return style.Render("│")
}

func modalBox(s ViewState, w int) string {
	content := s.ModalTitle
	if s.ModalBody != "" {
		content += "\n\n" + s.ModalBody
	}
	if s.PromptLabel != "" {
		content += "\n\n" + s.PromptLabel + "\n> " + s.PromptInput + "_"
	}
	content += "\n\n[Enter: Confirm | Esc: Cancel]"
	return modalBoxStyle.Width(minInt(w-6, 72)).Render(content)
}

func padLine(style lipgloss.Style, text string, width int) string {
	if lipgloss.Width(text) > width {
		text = truncate(text, width)
	}
	if pad := width - lipgloss.Width(text); pad > 0 {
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
		return string(r[:maxInt(0, max)])
	}
	return string(r[:max-1]) + "…"
}

func commaInt(n int64) string {
	s := fmt.Sprintf("%d", n)
	neg := strings.HasPrefix(s, "-")
	if neg {
		s = s[1:]
	}
	var parts []string
	for len(s) > 3 {
		parts = append([]string{s[len(s)-3:]}, parts...)
		s = s[:len(s)-3]
	}
	parts = append([]string{s}, parts...)
	out := strings.Join(parts, ",")
	if neg {
		out = "-" + out
	}
	return out
}

func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}

func maxInt(a, b int) int {
	if a > b {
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

// formatDateTime은 원본 표기인 98-12-21 3:10a 형식으로 바꾼다.
func formatDateTime(tm time.Time) string {
	ap := "a"
	hour := tm.Hour()
	if hour >= 12 {
		ap = "p"
	}
	hour %= 12
	if hour == 0 {
		hour = 12
	}
	return fmt.Sprintf("%s %2d:%02d%s", tm.Format("06-01-02"), hour, tm.Minute(), ap)
}

// cutANSI는 ANSI 색상 코드를 유지하면서 보이는 너비 기준으로 [start, end) 구간을 자른다.
func cutANSI(s string, start, end int) string {
	var b strings.Builder
	col := 0
	runes := []rune(s)
	for i := 0; i < len(runes); i++ {
		if runes[i] == '\x1b' {
			j := i + 1
			for j < len(runes) && !((runes[j] >= 'A' && runes[j] <= 'Z') || (runes[j] >= 'a' && runes[j] <= 'z')) {
				j++
			}
			if j < len(runes) {
				j++
			}
			// 색상 코드는 구간 앞이어도 유지해 오른쪽 구간 색이 깨지지 않게 한다.
			b.WriteString(string(runes[i:j]))
			i = j - 1
			continue
		}
		w := lipgloss.Width(string(runes[i]))
		if col >= start && col < end {
			b.WriteRune(runes[i])
		}
		col += w
	}
	b.WriteString("\x1b[0m")
	return b.String()
}
