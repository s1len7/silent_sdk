# Windows 11 설치 응답 파일

- 대상: desktop 윈11 클린설치
- 파일: `unattend.xml`
- 출처: Rufus로 만든 설치 USB의 응답 파일에 설정을 더한 것

## 사용법

1. Rufus로 윈11 설치 USB 만들기
2. 이 폴더의 `unattend.xml`을 USB의 `sources\$OEM$\$$\Panther\unattend.xml`에 덮어쓰기
3. USB로 부팅해 설치하기
4. 첫 로그인 때 명령 62개 순서대로 실행됨

## 들어 있는 설정

- 계정: 로컬 계정 silent 생성, 온라인 계정 없이 설치
- 기본 앱 제거: OneDrive, Outlook, Teams, Xbox, Clipchamp, Copilot, Microsoft Bing 등
- 끄기: Copilot, 위젯, Bing 검색, 텔레메트리, 광고 ID, 절전
- 탐색기: 확장자 표시, 숨김 파일 표시, 내 PC 시작, 우클릭 메뉴 윈10 방식
- 개발: PowerShell 실행 정책 RemoteSigned, 긴 경로 지원, sudo 활성화
- 기능 켜기: OpenSSH 서버, 무선 디스플레이, 원격 데스크톱, Hyper-V, WSL
- Edge 램 절약: 시작 부스트와 백그라운드 실행 끄기, 절전 탭 30분, 효율성 모드
- 끄기 추가: 텍스트 및 이미지 생성 AI, 배달 최적화 공유, 시작 메뉴 추천, 게임 바 백그라운드 녹화
- 메뉴 표시 지연: 100ms
- 성능: 투명 효과와 애니메이션 끄기, 창 모드 게임 최적화 켜기
- 어두운 테마 기본 적용
- Edge 기본 검색엔진 Google
- 바탕화면 아이콘 5개 표시와 탐색기 재시작
- 시작 및 검색 결과 개선 끄기, 업데이트 재시작 알림 켜기
- 원격 데스크톱 네트워크 수준 인증 켜기
- 인터넷 연결 시 Windows 업데이트 자동 설치, 완료 로그 기록
- 장치 이름: `silent-무작위6자`로 지정

## 참고

- 각 명령 설명은 XML 안 주석에 있음
- 비밀번호는 비어 있는 상태라 공개 저장소에 올려도 됨
