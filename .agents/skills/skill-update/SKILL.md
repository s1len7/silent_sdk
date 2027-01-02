---
name: skill-update
description: 설치된 외부 스킬·플러그인의 업데이트를 확인해 원본으로 덮어써 적용할 때 사용. skills-lock.json·전역 락·Claude 플러그인 목록과 대조하고 커스텀 스킬은 제외. "스킬 업데이트해", "스킬 최신인지 확인해" 요청에 사용.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2027-01-01 · 갱신일: 2027-01-03 · 기준 도구: skills CLI(npx skills, 버전 미확인·환경 미설치), Claude Code CLI(claude plugin, 버전 미확인), clawhub·kilo CLI(버전 미확인), Python 3.12.16 · 검증 환경: Node.js·npm 미설치 환경, 이번 갱신은 문서 검토만

# skill-update

외부 스킬은 로컬 수정 없이 원본 그대로 쓰는 것이 전제다. 따라서 로컬 수정
보호·병합은 하지 않고, 업데이트는 원본으로 덮어쓴다. 수정 대상은 커스텀
스킬뿐이며, 커스텀 스킬은 이 절차의 업데이트 대상에서 제외한다.

구조는 기존 오픈소스 스킬 Skill Updater(cpalaka, SkillMD 게시본)의
탐지(detect)→분류→적용→재확인→보고 흐름을 참조해 우리 구조에 맞게 조정했다.
원본 라이선스가 명시되지 않아 코드와 문구는 가져오지 않았고, 스크립트는
직접 작성해 검토한 것만 포함한다. 로컬 수정 보호를 전제로 한 Skills Safe
Update(caneff)와 dotfiles 부트스트랩 전제의 Skills Maintenance(bengous)는
우리 전제와 달라 채택하지 않았다.

## 기준값

| 기준값 | 위치 | 용도 |
| --- | --- | --- |
| 프로젝트 락 | 저장소 루트 `skills-lock.json` | 프로젝트 범위 외부 스킬 목록·해시 |
| 전역 락 | `~/.agents/.skill-lock.json` | 전역 범위 외부 스킬 (예외 항목 포함) |
| 플러그인 목록 | `~/.claude/plugins/installed_plugins.json`, `claude plugin list --json` | 플러그인 버전·범위(project/user) |
| 자체 기록 | `.silent/skills-lock.json` | external/adapted 스킬 출처·라이선스 기록 |

## 구분

- 외부(external): 락에 있거나 frontmatter `origin: external`. 업데이트 대상.
- 각색(adapted): 원본을 고쳐 쓰는 스킬. 자동 덮어쓰기 금지, 보고만 한다.
- 커스텀(custom): frontmatter `origin: custom`. 업데이트 제외, 개수만 보고.

## 절차

1. 탐지 (읽기 전용): `python3 scripts/check_skills.py --repo <저장소 루트>`로
   기준값과 설치 폴더를 대조하고, `npx skills check`(프로젝트는 저장소
   루트에서, 전역은 `-g`)와 `claude plugin list --json`으로 최신 여부를
   확인한다. 네트워크 조회가 있음을 먼저 알린다.
2. 분류: 업데이트 가능 / 최신 / 각색·커스텀 제외 / 기준값 없음(보고만)으로
   나눠 이름별로 보고한다. 코드 실행 항목(설치 스크립트·플러그인 명령 실행)은
   승인 후 분리해 실행한다.
3. 적용 (승인 후): 프로젝트 `npx skills update -p -y`, 전역
   `npx skills update -g -y`, 플러그인 `claude plugin update <id>`
   (프로젝트 범위는 저장소 루트에서 실행), OpenClaw는
   `clawhub update --workdir <저장소 루트> --dir .agents/skills`,
   Kilo 플러그인은 저장소 루트에서 `kilo plugin <모듈>` 재실행.
   외부 스킬 본문은 원본으로 덮어쓰며, 라이선스 파일이 함께 오는지 확인한다.
4. 재확인: 탐지를 다시 돌려 적용된 항목이 최신으로 읽히는지, 락 파일과
   `.agents/skills/` 본문 변경이 커밋 대상에 잡히는지 확인한다.
5. 보고: 적용·제외·실패를 이름별로 나누고, 커밋은 지시가 있을 때만 한다.
   에이전트 재시작이 필요하면 마지막에 알린다.
