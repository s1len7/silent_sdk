# Tailscale 규칙 (How)

> Tailscale 관련 업무에서만 여는 문서다. Joined 같은 개념은 Tailscale 전용이므로 일반 지침(`AGENTS.md`)에 두지 않는다. 충돌하면 `AGENTS.md`를 따르고 충돌 내용을 사용자에게 보고한다.

## 표시 상태 전제

- 사용자가 Tailscale 콘솔·앱의 표시 상태(Joined 등)를 말하면 그 표시를 전제로 답할 것. 반박하거나 같은 설명을 반복하기 전에 Tailscale 콘솔(Users·Machines 페이지)을 직접 확인하고, 확인 전 가설은 가설이라고 표시할 것.

## 사용자와 기기 등록 구분

- 초대 수락으로 생기는 것은 사용자 자격(Joined)이고, 기기 등록은 앱에서 로그인한 tailnet에 묶인다. Joined인데 Machines 목록에 기기가 없으면, 콘솔에서 사용자 상태와 기기 목록을 먼저 대조하고 기기 쪽 로그인 계정·tailnet을 확인할 것.
