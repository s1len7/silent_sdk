# .vscode

VS Code 워크스페이스 공통 설정 파일을 두는 폴더다.

## 워크스페이스 설정

- 설정 파일: [settings.json](settings.json) (이 저장소를 열 때만 적용되고 사용자 설정보다 우선)
  - 저장할 때 줄 끝 공백 제거, 파일 끝 빈 줄을 하나로 맞춤
  - 검색에서 `logs/`, `tmp/` 제외 (탐색기에는 보임)
  - 줄바꿈은 `.gitattributes`, 들여쓰기는 VS Code 기본값(공백 4칸)을 따름
- 프로그램 전체에 걸리는 설정(예: `telemetry.telemetryLevel`)은 워크스페이스 설정에서 무시되므로 사용자 설정에 둘 것

## 설정 여는 방법

| 기능 | 단축키 |
| --- | --- |
| 설정 화면 (사용자·워크스페이스 탭) | `Ctrl+,` |
| 워크스페이스 설정 JSON | 명령 팔레트(`Ctrl+Shift+P`) → `Preferences: Open Workspace Settings (JSON)` |
| 사용자 설정 JSON | 명령 팔레트 → `Preferences: Open User Settings (JSON)` |
| VS Code 기본값 보기 (읽기 전용) | 명령 팔레트 → `Preferences: Open Default Settings (JSON)` |
