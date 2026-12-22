# m11

## 목적

Windows 11 명령 프롬프트와 PowerShell에서 명령을 일일이 치는 대신,
추억의 Mdir III 화면으로 파일을 다루는 터미널 파일 관리자다.
이름은 Mdir의 M과 Windows 11의 11을 겹친 것이다. OS를 올리면 이름도 따라 올린다.
DOSBox로 옛 프로그램을 돌리는 것이 아니라, 지금 콘솔에서 바로 쓰는 도구다.

Mdir UI는 지금 CLI 에이전트들의 TUI와도 닮았다. 파란 화면, 두 창,
펑션키 메뉴, 키보드만으로 끝나는 조작. 그 느낌을 지금 파일 시스템 위에 다시 만든다.

## 진행 전략

- 원본 Mdir III의 TUI 화면과 조작감은 유지한다. 단, 현시대의 트렌드인 CLI 에이전트 연결과 활용을 반영하는 것을 절대적으로 준수한다. 파일 관리자 안에서 에이전트를 부르고, 선택한 파일과 폴더를 에이전트에게 넘기고, 에이전트 결과를 화면에서 확인할 수 있어야 한다.
- 우선 시작 지원 OS는 Windows 11이다. 구현할 때는 Linux와 macOS로 확장 지원할 가능성을 고려해 설계하고 구현한다. OS마다 다른 부분(경로, 드라이브, 콘솔 처리)은 분리해 두고, 핵심 로직은 OS와 무관하게 둔다.

## 무엇을 하는 도구인가

- 터미널 안에서 실행되는 파일 관리자 (TUI)
- Mdir III의 화면 구성과 키 조작을 따른다
- 실제 Windows 파일 시스템을 다룬다. 가상 DOS 드라이브가 아니다
- 명령 프롬프트와 PowerShell 양쪽에서 `m` 한 글자로 실행한다

## 화면과 조작 (Mdir III 기준)

- 파란 배경, 파일 목록 창, 하단 펑션키 메뉴줄
- 방향키 이동, Enter로 폴더 진입과 파일 실행
- Space 또는 Insert로 파일 선택(태그), 선택 파일 일괄 복사·이동·삭제
- F2 이름 바꾸기, F5 복사, F6 이동, F7 폴더 만들기, F8 삭제
- 드라이브 전환, 정렬(이름·확장자·크기·날짜), 숨김 파일 표시 토글
- 파일 보기(F3), 편집은 외부 편집기 연결

정확한 키 배치는 Mdir III 3.10 기준으로 맞추고, 어긋나는 부분은 README에 적는다.

## 언어와 라이브러리

Go + Bubble Tea로 만든다.

- 단일 실행 파일로 배포된다. 런타임 설치가 필요 없다
- Bubble Tea는 CLI 에이전트 TUI들이 쓰는 계열이라 화면 감각이 가깝다
- Windows 콘솔(명령 프롬프트, PowerShell, Windows Terminal) 지원이 안정적이다
- 파일 조작과 동시성 처리가 단순하다

대안으로 Rust + ratatui도 가능하나, 개발 속도와 유지보수 부담에서 Go를 먼저 쓴다.

## 설치 (목표)

- `devices/desktop/scripts/setup-m11.ps1` 셋업 모듈로 설치한다
- 빌드한 `m.exe`를 사용자 PATH에 등록하고, 새 터미널에서 `m`으로 실행되는지 검증한다
- 설정 파일은 `%APPDATA%\m11\config.toml`에 둔다

## 범위 밖

- DOS 프로그램 실행, DOSBox 연동
- 압축 파일 내부 탐색 (1차 범위 밖, 필요하면 나중에)
- 마우스 조작 (키보드 우선, 나중에 검토)

## 상태

- 2026-12-22: 방향 확정.
- 2026-12-23: Go + Bubble Tea MVP 구현 완료 (`go.mod`, `main.go`, `internal/{config,keymap,fs,ui,app}` 및 `fs_test.go`). Windows 실기기에서 `go mod tidy && go test ./... && go build -o m.exe .` 검증 대기.

## 결정

- 키 방식: 원본 Alt 조합을 기본으로 하고 펑션키를 병행한다. 키 배치는 `keymap/` 한곳에 모으고, Windows Terminal 예약키와 충돌하는 항목은 이 README에 명시한다.
- F2~F9 사용자 프로그램 메뉴줄에 CLI 에이전트 연결을 얹는다. 선택한 파일과 폴더를 에이전트에게 넘기고 결과를 화면에서 확인한다.
- 미확인 항목은 실제 원본 캡처에서 확인된 것만 명세에 반영한다. 다른 구현의 추정은 섞지 않는다.

## 디렉토리 구조

```text
tools/m11/
  README.md            이 문서
  go.mod
  main.go              진입점. 인자 처리와 프로그램 시작
  internal/
    app/               Bubble Tea 모델. 화면 상태와 키 입력 처리
    ui/                화면 그리기. 창, 메뉴줄, 확인 창, 색상
    fs/                파일 목록, 정렬, 복사·이동·삭제, 드라이브
    config/            설정 파일 읽기와 기본값
    keymap/            키 배치 정의 (Mdir III 기준)
  docs/
    ui-spec.md         원본 UI 명세 (역공학 조사 결과)
  assets/
    screenshots/       개발 중 화면 캡처
```

- `internal/` 아래는 화면(app·ui)과 파일 조작(fs)을 나눈다. 파일 조작은 화면 없이 테스트할 수 있게 둔다.
- 키 배치는 코드에 흩지 않고 `keymap/` 한곳에 모은다. 원본과 대조해 고치기 쉽게 하기 위해서다.

## 참고: 기존 오픈소스

Windows 11 명령 프롬프트와 PowerShell에서 바로 도는 구현은 없었다.
아래는 UI와 키 배치를 참고할 대상이다. 코드 복사는 라이선스를 확인한 뒤에만 한다.

- [LinM](https://github.com/la9527/linm): Mdir 클론 대표작. C++와 ncurses, GPL-3.0,
  Linux와 macOS 중심. Mdir 단축키와 화면 구성을 이어받았고 FTP·SFTP, 압축 내부 보기 지원.
  오랫동안 관리가 멈췄고 최근 패치 fork는 [zirize/linm](https://github.com/zirize/linm).
  지원 플랫폼 목록에 Windows가 있으나 ncurses 기반이라 Windows 콘솔 동작은 미확인.
  GPL-3.0이라 코드를 가져오면 이 도구도 GPL이 된다. 동작과 키 배치 참고와 코드 복사를 구분한다.
- [mdir.js](https://github.com/la9527/mdir.js): LinM을 Node.js로 옮긴 클론. 같은 개발자 작품.
- [MacOSMdir (MOM)](https://github.com/ihoneymon/MacOSMdir): 최근 작품. Python, macOS와 Linux용.
  파란 VGA 화면, 이중선 테두리, 확장자별 색, VV 뷰어, MCD 트리를 살렸고
  종료하면 그 폴더로 cd하는 동작도 있다. UI 재현 수준이 높아 참고 가치가 크다.
- [s3dir](https://pypi.org/project/s3dir/1.0.2/): Mdir에서 영감을 받은 Python 파일 관리자.
  S3와 Kubernetes용이라 목적이 다르다.
