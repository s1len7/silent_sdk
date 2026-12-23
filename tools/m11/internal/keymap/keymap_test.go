package keymap

import "testing"

func TestQCDKeys(t *testing.T) {
	for _, k := range []string{"f11", "alt+f11", "ctrl+f11", "ctrl+q"} {
		if Lookup(k) != ActionQCD {
			t.Fatalf("%s not QCD", k)
		}
	}
}
