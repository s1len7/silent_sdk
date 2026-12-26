package config

import (
	"bytes"
	"os"
	"strings"
)

// OriginalConfig는 원본 M.CFG에서 읽을 수 있는 항목이다.
// 구조가 확정된 구간만 읽고, 나머지는 건드리지 않는다.
type OriginalConfig struct {
	Extensions     []string // 0x032C부터 4바이트 레코드 81개
	ExecExtensions []string // 0x0584 개수 뒤 4바이트 레코드
	ExecCommands   []string // 0x064D부터 명령 문자열 풀
	ProgramStrings []string // 0x07C0부터 프로그램 문자열
	Colors         [14]byte // 0x0259부터 두 바이트 간격 색상 칸 열네 개
	PaletteEnabled bool     // 0x0030 팔레트 사용 플래그
	Palette        [16][3]byte // 파일 끝 48바이트 RGB 표, 없으면 0
}

// ReadOriginal은 원본 M.CFG를 읽는다. 파일이 없거나 형식이 다르면 오류를 낸다.
func ReadOriginal(path string) (OriginalConfig, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return OriginalConfig{}, err
	}
	return ParseOriginal(data)
}

// ParseOriginal은 M.CFG 바이트에서 확정된 구간을 해석한다.
func ParseOriginal(data []byte) (OriginalConfig, error) {
	var out OriginalConfig
	if len(data) < 0x0A79 || !bytes.HasPrefix(data, []byte{0x03, 'M', '3', 0x1A}) {
		return out, os.ErrInvalid
	}
	for i := 0; i < 81; i++ {
		rec := data[0x032C+i*4 : 0x032C+i*4+4]
		if rec[0] == 0x03 {
			out.Extensions = append(out.Extensions, strings.TrimSpace(string(rec[1:])))
		}
	}
	count := int(data[0x0584])
	for i := 0; i < count && 0x0585+i*4+4 <= len(data); i++ {
		rec := data[0x0585+i*4 : 0x0585+i*4+4]
		if rec[0] == 0x03 {
			out.ExecExtensions = append(out.ExecExtensions, strings.TrimSpace(string(rec[1:])))
		}
	}
	out.ExecCommands = splitStrings(data[0x064D:0x07A0])
	out.ProgramStrings = splitStrings(data[0x07C0:])
	for i := 0; i < 14; i++ {
		out.Colors[i] = data[0x0259+i*2]
	}
	out.PaletteEnabled = data[0x0030] != 0
	if out.PaletteEnabled && len(data) >= 0x0AA9 {
		for i := 0; i < 16; i++ {
			copy(out.Palette[i][:], data[0x0A79+i*3:0x0A79+i*3+3])
		}
	}
	return out, nil
}

func splitStrings(b []byte) []string {
	var out []string
	for _, part := range bytes.FieldsFunc(b, func(r rune) bool {
		return r < 0x20 || r == 0x7F
	}) {
		s := strings.TrimSpace(string(part))
		if len(s) >= 2 {
			out = append(out, s)
		}
	}
	return out
}
