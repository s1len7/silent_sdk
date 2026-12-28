#!/bin/sh
# PhoneBox 에이전트(uid 1000)가 다른 계정 연결을 거부해 프록시 워커를 같은 uid로 맞춤
adduser -D -H -u 1000 phonebox 2>/dev/null || true
