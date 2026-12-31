# 3. 네트워크 · VPN · 원격 제어 (4개 항목)

> `devices/desktop/README.md`에서 분리한 셋업 상세 문서입니다. 전체 설치·공통 안내는 [README.md](../README.md), 문서 목록은 [README.md](README.md)를 봅니다.

## Tailscale

- Setup: [scripts/setup-tailscale.ps1](../scripts/setup-tailscale.ps1) (Tailscale 앱이 설치돼 있지 않으면 winget으로 설치하고, `VAULTWARDEN_URL`이 채워진 `.env`의 Vaultwarden `Tailscale Auth Key` 항목에서 일회용 인증 키를 읽어 연결)
  - 다시 실행 시: Tailscale이 이미 연결돼 있으면 건너뜀. 앱이 미설치거나 터미널이 상호작용 환경이 아니면 건너뜀
- 키 준비: Vaultwarden에 `Tailscale Auth Key`라는 항목을 만들고 password 필드에 짧은 만료의 일회용 Tailscale 인증 키를 저장. 사용된 키는 자동 무효화되므로 다시 인증할 때 새 키로 교체
- 키는 `.env`에 복사하지 않으며, 연결 중 권한 제한 임시 파일로만 전달하고 삭제
- 대화형 터미널이 필요해 비대화형 실행은 건너뜀


## TailRemote (원격 데스크톱)

- Setup: [../generic-windows/scripts/setup-tailremote.ps1](../../generic-windows/scripts/setup-tailremote.ps1) (Windows 공통 스크립트, samsung-550xda도 사용. GitHub releases 최신 설치 파일을 SHA-256과 코드 서명 확인 후 설치, Tailscale Serve HTTPS 7443과 내부망 Direct Network 7444를 모두 켬. 설치 프로그램이 만든 전체 허용 방화벽 규칙을 LocalSubnet과 tailnet 범위로 좁힘. 잠금 화면·UAC에서도 키 입력이 되도록 Remote Unlock 보조 서비스를 켬)
  - 다시 실행 시: 설치돼 있고 호스트가 Ready이고 Direct Network가 켜져 있고 방화벽 규칙이 좁혀져 있고 자동 시작이 등록돼 있고 Remote Unlock 서비스가 실행 중이면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 접속: Tailscale 주소는 `tailremote status`의 URL, 내부망 주소는 TailRemote 창에 표시되는 암호 포함 공유 URL 사용. 공유 URL은 다른 사람에게 주지 않음
- 호스트는 화면 캡처를 위해 로그인 세션에서 실행돼야 함. 세션 0에서 뜬 인스턴스는 모듈이 로그인 세션에서 다시 띄움


## Sunshine (폰 확장 모니터)

- Setup: [scripts/setup-sunshine.ps1](../scripts/setup-sunshine.ps1) ([Sunshine](https://github.com/SunshineStream/Sunshine) 공식 GitHub 릴리스 MSI와 Virtual Display Driver를 SHA-256 확인 후 설치. 가상 모니터를 `354×768` 세로 확장 화면으로 맞추고, Sunshine 캡처 대상을 가상 모니터로 고정하며, `stream_audio = disabled`로 소리는 PC에서만 나게 하고, 배경 업데이트 확인을 끄고, 방화벽 규칙을 LocalSubnet과 tailnet 범위로 좁히고)
  - 다시 실행 시: Sunshine 실행 파일·서비스 자동 시작, 가상 모니터 장치·저해상도 모드(`1280×720`, `960×540`, `768×432`, `640×360`, `640×480`, `320×240`, `520×240`, `768×354`)·`354×768` 세로 모드, 캡처 대상·소리 끄기·업데이트 확인 끄기 설정, 방화벽 범위, 관리 포트 47990 수신이 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 이미 설치된 Sunshine은 업데이트하지 않고 설정만 보장함
- 관리자 계정 생성과 폰 페어링은 `https://localhost:47990`에서 사용자가 함. 계정과 페어링 정보는 저장소에 넣지 않음
- 폰 쪽은 [Artemis](https://github.com/ClassicOldSong/moonlight-android)에서 Auto Orientation과 Auto Invert Resolution을 켜고 해상도 `768×354`으로 세로 연결하면 `354×768` 화면이 됨


### Chrome 모바일 페이지

- Setup: [scripts/setup-sunshine-chrome-mobile.ps1](../scripts/setup-sunshine-chrome-mobile.ps1) (전용 프로필 `%LOCALAPPDATA%\ChromeMobileSunshine`와 바탕화면 `Chrome-Mobile-Sunshine` 바로가기를 만들고, 실행 옵션으로 Android 폰 user agent를 고정하며 창 크기를 `480×640`로 맞춤. 기존 Chrome 프로필은 건드리지 않음)
  - 다시 실행 시: 전용 프로필 폴더가 있고 바로가기 대상·인자·작업 폴더가 모두 같으면 건너뜀. 일부만 있으면 빠진 부분만 다시 만듦. Chrome이 없으면 실패로 보고함
- 실행: desktop 바탕화면 `Chrome-Mobile-Sunshine` 바로가기로 실행. 프로필 폴더만 먼저 만들고, Chrome 프로필 초기화는 첫 실행 때 됨
- 한계: user agent 문자열만 모바일로 바뀜. Client Hints를 보는 사이트는 데스크톱 페이지를 줄 수 있음


## Proton VPN

- Setup: [scripts/setup-proton-vpn.ps1](../scripts/setup-proton-vpn.ps1) (공식 릴리스 노트에서 현재 안정 버전을 읽어 공식 배포 서버의 설치 파일을 코드 서명 확인 후 설치. 설치만 하고 계정 가입·로그인·연결은 사용자가 함)
  - 다시 실행 시: 앱과 `ProtonVPN Service`가 모두 있으면 건너뜀. 서비스만 없으면 설치 파일을 다시 실행해 복구. 관리자 권한이 없으면 사유를 찍고 건너뜀
  - 자동 실행 제거: 로그인 시 저절로 켜져 연결되지 않도록 HKCU Run의 `Proton VPN` 항목을 매 실행마다 제거함(설치 직후와 이미 설치된 경우 모두). 연결은 사용자가 직접 함
- 무료 플랜은 데이터 무제한, 기기 1대, 10개국 중 자동 연결. 집 회선에서 막힌 사이트에 접속할 때 사용
