---
name: signup-service
description: 무료 서비스에 가입하고 키를 발급받아 Vaultwarden에 저장한다 (`/signup-service`).
metadata:
  author: silent
  origin: custom
---

# `/signup-service`

무료 서비스 가입부터 키 등록까지의 반복 절차이다.

1. 가입은 개인 Google 계정을 쓴다. 이메일 인증 메일은 직접 읽어 처리한다.
2. 발급된 키는 Vaultwarden에 정해진 이름 규칙으로 저장한다. 키 값 자체는 채팅·로그·공개 파일에 적지 않는다.
3. 등록 대상이 있으면(FreeLLMAPI 등) 등록 후 실제 호출로 검증한다. 검증 전에는 완료로 보고하지 않는다.
4. 관리자 승인 대기, 지역 제한, 카드 요구처럼 막힌 지점은 사유와 다음 확인 시점을 보고한다.
5. 보고: 서비스 이름, 가입·인증 상태, 키 저장 여부, 호출 검증 결과를 적는다.
