package keymap

// Action represents a logical m11 command decoupled from raw terminal key names.
type Action int

const (
	ActionNone Action = iota
	ActionUp
	ActionDown
	ActionLeft
	ActionRight
	ActionPageUp
	ActionPageDown
	ActionHome
	ActionEnd
	ActionEnter
	ActionParentDir
	ActionToggleSelect
	ActionSelectAll
	ActionInvertSelect
	ActionCopy
	ActionMove
	ActionDelete
	ActionRename
	ActionMkdir
	ActionSortName
	ActionSortExt
	ActionSortSize
	ActionSortDate
	ActionSortNone
	ActionSortReverse
	ActionToggleHidden
	ActionDrivePrev
	ActionDriveNext
	ActionHelp
	ActionRefresh
	ActionQuit
	ActionCancel
	ActionAgentF2
	ActionAgentF3
	ActionAgentF4
	ActionAgentF5
	ActionAgentF6
	ActionAgentF7
	ActionAgentF8
	ActionAgentF9
	ActionMCD
	ActionQCD
	ActionMenu
	ActionSortColor
	ActionSortExec
	ActionSelectPattern
	ActionDeselectPattern
	ActionSelectSameExt
	ActionQuickFindNext
	ActionExecuteOptions
	ActionParent
	ActionRoot
	ActionColumns
)

// Lookup maps a Bubble Tea KeyMsg.String() value to a logical Action.
// Primary keys follow Mdir III Alt combinations, with function keys mirrored where applicable.
// Note: Windows Terminal reserves Alt+Enter (fullscreen) and Alt+F4 (close window) by default.
func Lookup(key string) Action {
	switch key {
	case "up":
		return ActionUp
	case "down":
		return ActionDown
	case "left":
		return ActionLeft
	case "right":
		return ActionRight
	case "pgup":
		return ActionPageUp
	case "pgdown":
		return ActionPageDown
	case "home":
		return ActionHome
	case "end":
		return ActionEnd
	case "enter":
		return ActionEnter
	case "ctrl+backspace":
		return ActionParentDir
	case " ":
		return ActionToggleSelect
	case "alt+u":
		return ActionSelectAll
	case "*":
		return ActionInvertSelect
	case "alt+c", "ins":
		return ActionCopy
	case "alt+m":
		return ActionMove
	case "alt+d", "delete":
		return ActionDelete
	case "alt+r":
		return ActionRename
	case "alt+k":
		return ActionMkdir
	case "alt+n":
		return ActionSortName
	case "alt+e":
		return ActionSortExt
	case "alt+s":
		return ActionSortSize
	case "alt+t":
		return ActionSortDate
	case "alt+o":
		return ActionSortNone
	case "alt+b":
		return ActionSortColor
	case "alt+q":
		return ActionSortExec
	case "+":
		return ActionSelectPattern
	case "-":
		return ActionDeselectPattern
	case "/":
		return ActionSelectSameExt
	case "ctrl+l":
		return ActionQuickFindNext
	case "ctrl+enter", "ctrl+ ":
		return ActionExecuteOptions
	case "alt+-":
		return ActionSortReverse
	case ".":
		return ActionParent
	case "\\":
		return ActionRoot
	case "alt+z":
		return ActionToggleHidden
	case "alt+0", "alt+1", "alt+2", "alt+3", "alt+4", "alt+5", "alt+6":
		return ActionColumns
	case "[":
		return ActionDrivePrev
	case "]":
		return ActionDriveNext
	case "f1":
		return ActionHelp
	case "f2":
		return ActionAgentF2
	case "f3":
		return ActionAgentF3
	case "f4":
		return ActionAgentF4
	case "f5":
		return ActionAgentF5
	case "f6":
		return ActionAgentF6
	case "f7":
		return ActionAgentF7
	case "f8":
		return ActionAgentF8
	case "f9":
		return ActionAgentF9
	case "f10", "alt+f10", "ctrl+f10":
		return ActionMCD
	case "f11", "alt+f11", "ctrl+f11", "ctrl+q":
		return ActionQCD
	case "f12", "alt+f12", "ctrl+f12":
		return ActionMenu
	case "ctrl+r-disabled":
		return ActionRefresh
	case "esc":
		return ActionCancel
	case "alt+x":
		return ActionQuit
	default:
		return ActionNone
	}
}
