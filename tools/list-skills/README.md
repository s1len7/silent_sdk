# list-skills

`.agents/skills/*/SKILL.md` frontmatter와 `docs/agent/skills-lock.json`, 저장소 루트 `skills-lock.json`에서 스킬 목록을 읽어 출처(`external`·`adapted`·`custom`)별 표 또는 JSON으로 출력하고, [스킬 README](../../.agents/skills/README.md)를 생성·검사하는 도구다. 표준 라이브러리만 쓰며 다른 도구에 의존하지 않는다.

- 출처는 `SKILL.md` frontmatter의 `metadata.origin`을 먼저 본다.
- `metadata.origin`이 없어도 루트 `skills-lock.json`(skills CLI 프로젝트 범위 설치 기록)에 이름이 있으면 원본 그대로 설치한 외부 스킬로 보고 `external`·락 등록으로 분류한다. 출처가 `owner/repo` 형식이면 `https://github.com/owner/repo`로 편다.
- `공식 사이트` 열은 `list_skills.py`의 `OFFICIAL_SITES` 표(각 원본 저장소의 GitHub 홈페이지·README에서 확인한 값)에서 읽는다. 별도 사이트가 없는 원본은 `— (GitHub가 공식)`, 표에 없는 출처는 `—`로 표시한다. skills CLI로 설치한 external 스킬은 원본 그대로 두어(폴더 해시 보존) 공식 사이트를 `SKILL.md`에 넣을 수 없기 때문에 이 표가 생성 README의 공식 사이트 열 정본이다.
- 출처가 있으나 라이선스가 비어 있으면 `라이선스 미기재 (소스 저장소 기준)`으로 표시한다.

| 파일 | 역할 |
| --- | --- |
| `list_skills.py` | 스킬 목록 조회(`--origin`, `--format`), 스킬 README 생성(`--write`)·최신성 검사(`--check`) |

## 사용

저장소 루트에서 실행한다.

```bash
python3 tools/list-skills/list_skills.py                  # 전체 표
python3 tools/list-skills/list_skills.py --origin adapted # 출처별 필터
python3 tools/list-skills/list_skills.py --format json    # JSON
python3 tools/list-skills/list_skills.py --write          # README 재생성
python3 tools/list-skills/list_skills.py --check          # 불일치 시 exit 1
```

- `--origin` 값: `all`(기본), `external`, `adapted`, `custom`.
- `--format` 값: `markdown`(기본), `json`.
- `--write`와 `--check`는 서로 배타적이며, `--write`는 항상 전체 출처를 쓴다.
- 그룹 순서는 `external` → `adapted` → `custom`, 그룹 안은 이름 오름차순이다.
- `--check`는 [`.githooks/check-skill-metadata.sh`](../../.githooks/check-skill-metadata.sh)에서도 실행한다.
