package config

import (
	"bufio"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

// AgentSlot maps an F2..F9 user-program key to an external command or CLI agent.
// Command templates may include {dir}, {file}, {files}.
type AgentSlot struct {
	Key     string
	Label   string
	Command string
}

// Config holds runtime settings loaded from M11.CFG beside the executable (원본 MSET/M11.CFG 방식).
type Config struct {
	ShowHidden bool
	Editor     string
	Agents     []AgentSlot
	QCD        [10]string
}

// Default returns built-in defaults matching the Mdir III + CLI agent strategy.
func Default() Config {
	editor := "notepad"
	if runtime.GOOS != "windows" {
		editor = "vi"
	}
	return Config{
		ShowHidden: false,
		Editor:     editor,
		Agents: []AgentSlot{
			{Key: "f2", Label: "2CPlay", Command: "cline {files}"},
			{Key: "f3", Label: "3EDIT", Command: ""},
			{Key: "f4", Label: "4VVIEW", Command: editor + " {file}"},
			{Key: "f5", Label: "5Virus", Command: "devin -p --prompt-file {file}"},
			{Key: "f6", Label: "6SAN", Command: "junie"},
			{Key: "f7", Label: "7pctools", Command: "codex"},
			{Key: "f8", Label: "8HELP", Command: "claude"},
			{Key: "f9", Label: "9Defrag", Command: ""},
		},
	}
}

// Path returns M11.CFG beside the executable, like the original M11.CFG.
func Path() string {
	if exe, err := os.Executable(); err == nil {
		return filepath.Join(filepath.Dir(exe), "M11.CFG")
	}
	return "M11.CFG"
}

// 보관: %APPDATA% config.toml 경로는 원본 재구현으로 진입 불가능하게 두고 코드만 남긴다.
func pathTomlBackup() string {
	if runtime.GOOS == "windows" {
		if appData := os.Getenv("APPDATA"); appData != "" {
			return filepath.Join(appData, "m11", "config.toml")
		}
	}
	if xdg := os.Getenv("XDG_CONFIG_HOME"); xdg != "" {
		return filepath.Join(xdg, "m11", "config.toml")
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return "config.toml"
	}
	return filepath.Join(home, ".config", "m11", "config.toml")
}

// Load reads M11.CFG if present, falling back cleanly to Default.
// Supports a simple subset of TOML (key = value and [agents.fN] tables).
func Load() Config {
	cfg := Default()
	f, err := os.Open(Path())
	if err != nil {
		return cfg
	}
	defer f.Close()

	section := ""
	scanner := bufio.NewScanner(f)
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		if strings.HasPrefix(line, "[") && strings.HasSuffix(line, "]") {
			section = strings.ToLower(strings.TrimSpace(line[1 : len(line)-1]))
			continue
		}
		idx := strings.IndexByte(line, '=')
		if idx < 0 {
			continue
		}
		k := strings.ToLower(strings.TrimSpace(line[:idx]))
		v := strings.TrimSpace(line[idx+1:])
		v = strings.Trim(v, `"'`)

		if section == "" {
			switch k {
			case "show_hidden":
				cfg.ShowHidden = strings.EqualFold(v, "true")
			case "editor":
				if v != "" {
					cfg.Editor = v
				}
			}
			continue
		}

		if section == "qcd" {
			for i := 0; i < 10; i++ {
				if k == "slot"+string(rune('1'+i%10)) || (i == 9 && k == "slot10") {
					cfg.QCD[i] = v
				}
			}
			continue
		}
		if strings.HasPrefix(section, "agents.") {
			keyName := strings.TrimPrefix(section, "agents.")
			for i := range cfg.Agents {
				if cfg.Agents[i].Key == keyName {
					switch k {
					case "label":
						if v != "" {
							cfg.Agents[i].Label = v
						}
					case "command":
						cfg.Agents[i].Command = v
					}
					break
				}
			}
		}
	}
	return cfg
}

// SaveQCD writes QCD slots to M11.CFG, preserving other lines.
func SaveQCD(slots [10]string) error {
	path := Path()
	var lines []string
	if data, err := os.ReadFile(path); err == nil {
		inQCD := false
		for _, line := range strings.Split(string(data), "\n") {
			trim := strings.TrimSpace(line)
			if strings.HasPrefix(trim, "[") {
				inQCD = strings.EqualFold(trim, "[qcd]")
			}
			if !inQCD {
				lines = append(lines, line)
			}
		}
	}
	lines = append(lines, "[qcd]")
	for i, s := range slots {
		lines = append(lines, "slot"+itoa(i+1)+" = \""+s+"\"")
	}
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, []byte(strings.Join(lines, "\n")), 0644); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}

func itoa(n int) string {
	if n == 10 {
		return "10"
	}
	return string(rune('0' + n))
}
