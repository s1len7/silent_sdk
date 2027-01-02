---
name: messaging-ops
description: Discord·Slack·Telegram 메시징 채널 운영 절차 묶음. 채널 백업·아카이브·회전, Discord 봇 연결·운영 장애 진단, 텔레그램 메시지 전송·수정·정리·명령 메뉴를 다룬다.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-12-31 · 갱신일: 2027-01-03 · 기준 도구: Discord API·Slack API·Telegram Bot API(버전 미확인), Python 3.12.16, Node.js 22+(요구 사항), Bitwarden CLI bw(버전 미확인·환경 미설치) · 검증 환경: 장비별 스크립트 기준, 이번 갱신은 문서 검토만

# 메시징 채널 운영

| 문서 | 쓰는 때 |
| --- | --- |
| [references/channel-ops.md](references/channel-ops.md) | Discord·Slack 채널 일일 백업, 아카이브(이름 변경·삭제 금지), 새 채널 생성·안내 게시 자동화 |
| [references/discord-bot-ops.md](references/discord-bot-ops.md) | Discord 봇 초기 연결(최소 권한 초대, `MESSAGE_CONTENT` 인텐트, 허용 목록)과 운영·장애 진단 |
| [references/slack-ops.md](references/slack-ops.md) | Slack 브리지(`@Relay`) 재설치·복구(전제 도구, `agent-bridge` 설정, 토큰, 예약 작업 2개, 검증) |
| [references/telegram-ops.md](references/telegram-ops.md) | `tools/silent-hub/agent-bridge/telegram`과 장비별 알림 스크립트로 텔레그램 메시지 전송·수정·청소·고정·리액션·파일 전송·명령 메뉴 |
