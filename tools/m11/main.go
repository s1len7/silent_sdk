package main

import (
	"fmt"
	"os"
	"path/filepath"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/s1len7/silent_sdk/tools/m11/internal/app"
	"github.com/s1len7/silent_sdk/tools/m11/internal/config"
)

func main() {
	startDir, err := os.Getwd()
	if err != nil {
		fmt.Fprintf(os.Stderr, "m11: failed to get working directory: %v\n", err)
		os.Exit(1)
	}
	if len(os.Args) > 1 {
		arg := os.Args[1]
		abs, err := filepath.Abs(arg)
		if err != nil {
			fmt.Fprintf(os.Stderr, "m11: invalid path %q: %v\n", arg, err)
			os.Exit(1)
		}
		info, err := os.Stat(abs)
		if err != nil {
			fmt.Fprintf(os.Stderr, "m11: cannot access %q: %v\n", abs, err)
			os.Exit(1)
		}
		if info.IsDir() {
			startDir = abs
		} else {
			startDir = filepath.Dir(abs)
		}
	}

	cfg := config.Load()
	model, err := app.New(startDir, cfg)
	if err != nil {
		fmt.Fprintf(os.Stderr, "m11: initialization failed: %v\n", err)
		os.Exit(1)
	}

	p := tea.NewProgram(model, tea.WithAltScreen())
	if _, err := p.Run(); err != nil {
		fmt.Fprintf(os.Stderr, "m11: %v\n", err)
		os.Exit(1)
	}
}
