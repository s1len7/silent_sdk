---
name: synology-ops
description: Synology NAS(ds218plus, DSM 7.4)를 일상 조작·진단·보안 점검할 때 사용. 컨테이너 프로젝트 빌드·시작·중지·삭제, 작업 스케줄러 등록, NAS 파일 복사, DSM 접속 불가·부하 장애 진단, API 오류 코드·보안 점검. DSM이 관리하는 상태는 SSH로 직접 건드리지 말고 synowebapi 공식 API로 한다. 프로젝트 신설·이전은 nas-service-deploy 스킬이 담당한다.
metadata:
  author: silent
  origin: adapted
  source: https://github.com/akari-sora/synology-nas-cli
---

# Synology DSM 조작

대상 장비는 ds218plus(DSM 7.4)다. python 버전, docker 경로, sudo 허용 범위 같은 장비 사실은 이 장비 기준이며, 다른 Synology 장비에서는 먼저 확인한다.

## 원칙: API 우선, SSH는 통로

- DSM이 관리하는 상태(Container Manager 프로젝트, 작업 스케줄러)는 **공식 API(`synowebapi`)로만** 바꾼다. SSH로 설정 파일이나 DB를 직접 고치면 DSM GUI 표시와 실제 상태가 어긋나고, 이후 GUI 조작이 실패한다.
- SSH는 API 호출을 실어 나르는 통로, 읽기 전용 진단, 프로젝트 폴더 생성(`mkdir`)과 파일 복사에만 쓴다. `docker compose` 직접 실행과 `/var/packages/` 아래 파일 수정은 금지다.
- 공유 폴더, 사용자, 권한, 역방향 프록시, 인증서 같은 DSM 설정은 스크립트로 바꾸지 않는다. 지시자가 GUI에서 할 일로 안내하고, 인증서는 Synology 공식 기능으로만 발급·갱신한다.
- API로 안 되는 일은 우회하지 말고 멈추고 보고한다. 권한이 막힌 경우도 마찬가지다.

## 사전 확인과 승인 경계

1. 조작 전에 현재 상태를 조회한다. 프로젝트는 `list`·`get`, 작업은 TaskScheduler `list`로 확인하고 시작한다.
2. 삭제, 중지, 재시작처럼 되돌리기 어렵거나 서비스가 끊기는 동작은 지시자 승인을 받은 뒤 실행한다. 실행 중인 프로젝트에 시험 삼아 `stop`·`restart` 하지 않는다.
3. 실패하면 원래 상태로 되돌리는 순서를 먼저 정하고, 되돌린 결과까지 확인해 보고한다.

## API 호출 형태

```bash
sudo -n /usr/syno/bin/synowebapi --exec api=<API> method=<동작> version=1 <인자>=<JSON 값>
```

- 인자 값은 JSON으로 넣는다. 문자열도 따옴표를 포함한다 (예: `id='"<프로젝트 ID>"'`).
- 결과는 출력 마지막 JSON의 `success`, `error.code`, `data`로 판단한다. `*_stream` 동작은 진행 로그 뒤에 JSON이 온다.
- 이 장비는 `synowebapi` 하나만 무비밀번호 sudo가 허용돼 있다(2026-12-28 확인). 다른 명령에 sudo가 필요하면 그 설계를 다시 본다.
- 오류 원인은 NAS `/var/log/messages`에서 해당 API 이름으로 검색한다.

## 확인된 API

### Container Manager 프로젝트: `SYNO.Docker.Project`

도우미 스크립트 `devices/ds218plus/scripts/synoproj.py`를 SSH stdin으로 보내 실행하는 것이 표준이다. 도우미는 프로젝트 이름으로 부르고, 내부에서 `id`로 바꿔 API를 호출한다.

```bash
ssh -o BatchMode=yes silent-nas.local 'python3 - list' < devices/ds218plus/scripts/synoproj.py
ssh -o BatchMode=yes silent-nas.local 'python3 - build_stream <프로젝트>' < devices/ds218plus/scripts/synoproj.py
```

`create`·`update`는 compose 파일 경로를 인자로 받으므로, 스크립트와 compose를 NAS에 먼저 복사한 뒤 NAS에서 실행한다.

- 조회: `list`(인자 없음), `get`(`id`, compose 내용 `content`와 상태 `status`)
- 생성: `/volume1/docker/<프로젝트>` 폴더를 SSH `mkdir`로 먼저 만들고 `create`(`name`, `share_path`=`/docker/<프로젝트>`, `content`=compose 내용, `enable_service_portal`=false, `service_portal_name`="", `service_portal_port`=0, `service_portal_protocol`="")
- 수정: `update`(`id`, `content`) — 폴더의 `compose.yaml`도 함께 바뀐다. 컨테이너에 반영하려면 이어서 `build_stream`을 실행한다
- 빌드: 반드시 `build_stream`(`id`). `build`는 컨테이너 프로필을 만들지 않아 이후 `start`·`stop`·`restart`가 오류 1202로 실패한다
  - 기존 프로젝트에 서비스를 새로 넣으면 첫 `build_stream`이 컨테이너는 띄우고 1202로 끝날 수 있다. 약 20초 기다렸다 한 번 더 실행하고, 성공 여부는 새 이미지로 컨테이너가 실제로 도는지로 판단한다
  - `build_stream`은 이미지를 새로 받지 않는다. 업데이트는 `docker pull` 후 `build_stream`
- 시작·중지·재시작: `start`, `stop`, `restart`(`id`)
- 삭제: `delete`(`id`) — 프로젝트·컨테이너와 **그 프로젝트가 쓰던 이미지까지** 지우고 폴더와 `compose.yaml`은 남는다. 폴더 이동·이름 변경은 `delete` → 이동 → `create` → `build_stream` 순서

### 컨테이너 단위: `SYNO.Docker.Container`

- `stop`, `start` (인자 `name`). Home Assistant `.storage/` 수정처럼 컨테이너 하나만 멈출 때 쓴다. `.storage/` 파일은 HA 컨테이너를 멈춘 상태에서만 수정하고, 수정 뒤 `docker exec home-assistant python3 -m homeassistant --script check_config -c /config`로 검사한 뒤 시작한다.

### 작업 스케줄러: `SYNO.Core.TaskScheduler` (version 1, 2026-12-22·24 실측)

- `list`, `get`(`id`), `create`, `set`(`id`). 문자열 인자는 JSON 따옴표 필수
- 스케줄에 `monthly_week`를 넣으면 오류 4800으로 거부된다
- `create`의 schedule 구조는 기존 작업 하나를 `get`으로 읽어 그 형태를 복사해 만든다

### 포트포워딩: `SYNO.Core.PortForwarding.Rules` (2026-12-19 실측)

- `load`로 조회만 된다. `set`은 오류 103(메서드 없음)으로 실패하니 쓰지 않는다.

### 공통 DSM Web API 오류 코드 (참고: `synology-nas-cli`)

| 코드 | 의미 · 대응 |
| --- | --- |
| `103` | 메서드 없음 / 미지원 API (우회하지 말고 보고) |
| `105` | 권한 부족 (계정·sudo 범위 확인) |
| `106` / `107` / `119` | 세션 만료·중복·SID 불일치 → 재로그인 필요 |
| `400` / `403` / `404` | 인증 실패 / 차단 / 2FA(OTP) 필요 |
| `407` | IP 차단 (`AutoBlock` 확인) |
| `499` | 신뢰 기기·세션 상태 확인 필요 |
| `1202` | Docker 프로젝트 프로필 누락/기동 지연 (`build_stream` 재실행) |

## 보안 점검 & 원격 대안

- **보안·랜섬웨어 점검**: 외부 노출 여부(`QuickConnect`·포트포워딩), `AutoBlock`·방화벽 활성, 실패/외부 로그인 로그, DSM 보안 패치(예: `SA-26:13`·`SA-26:18`·`SA-26:19`) 적용 여부, 공유 폴더 내 `*.L0CK3D`·`*.LOCK3D`·`read-me3.txt` 흔적을 읽기 전용으로 점검한다.
- **SSH 불가 시 원격 HTTPS 대안**: [akari-sora/synology-nas-cli](https://github.com/akari-sora/synology-nas-cli)(Python 표준 라이브러리 전용, `MIT`)를 선택적으로 쓸 수 있다. 인증은 Bitwarden 우선(`bw get password`), 실 설정은 `coding-and-logging.md` §7에 따라 `~/silent_sdk` 내부에만 둔다.

## SSH로 해도 되는 것

- 읽기 전용 진단: `uptime`(load의 IO/CPU 분리 확인), `free`, `df`, 프로세스·포트 확인, 로그 읽기
- `docker` CLI는 PATH에 없다. `/usr/local/bin/docker`로 부른다. 조회(`ps`, `images`, `logs`, `inspect`)와 `pull`까지만 하고, 컨테이너 생성·재시작은 API로 한다
- NAS python3는 3.8이다. NAS에서 돌릴 스크립트는 3.8 호환으로 쓴다
- 파일 복사는 scp로 한다. PowerShell 파이프로 바이너리를 넘기면 인코딩 변환으로 조용히 깨진다. 복사 시작 1분 안에 도착 용량이 늘어나는지 확인하고, 원본·도착 용량 대조 전에는 완료로 보고하지 않는다
- scp는 레거시 모드(`scp -O`)가 필요하다. Synology sshd에 sftp 서브시스템이 없어 기본 scp는 실패한다
- `.env` 같은 비밀 파일은 scp로 NAS 프로젝트 폴더에 직접 배치하고, 값을 채팅·로그·저장소에 남기지 않는다

## 장애 진단 순서

1. SSH가 되는지 먼저 본다. SSH가 되면 NAS 자체는 살아 있는 것이다.
2. `uptime`으로 load를 IO 대기와 CPU로 나눠 본다. 이 장비(2코어)에서는 load 두 자릿수의 대부분이 디스크 대기였다.
3. DSM 포트가 NAS 내부(`curl http://127.0.0.1:5000/`)에서 응답하는지, 응답 시간은 얼마인지 본다. 내부에서 느리면 디스크 포화, 내부에서 빠른데 밖에서 안 되면 네트워크·프록시 문제다.
4. 디스크를 때리는 프로세스를 찾는다. Synology Drive 조각모음(`btrfs filesystem defragment -rf /volume1/@synologydrive`)이 대표적이며, 진행률은 알 수 없고 수십 분에서 몇 시간 걸릴 수 있다. 중단하면 DSM부터 살아나지만 중단 자체가 root 권한 작업이라, 지시자 결정으로 올린다.
5. RAID 상태는 `/proc/mdstat`의 `[UU]`와 resync 여부로 본다. 한쪽 디스크만 유난히 느리면 SMART 확인을 다음 단계로 제안한다.

## 프로젝트 운영 규칙

정본 위치, 비밀값, Homepage 등록, 자동 업데이트 허용 목록 같은 운영 규칙은 `devices/ds218plus/AGENTS.md`와 nas-service-deploy 스킬이 정본이다. 이 스킬에 다시 적지 않는다.

## 종료 조건

- 바꾼 상태가 DSM API 조회(`list`·`get`)와 실제 응답(포트·HTTP)으로 둘 다 확인된 상태.
- 확인 못 한 항목은 미확인으로 구분해 보고한다.
