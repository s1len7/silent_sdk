# 공용 결정 요약 (`SHARED.md`)

정제된 공용 핵심 결정만 날짜순으로 쌓는다. 규칙·금지·절차는 정본([AGENTS.md](../../AGENTS.md)·[.silent/rules/](../rules/README.md))이, 설계 이유는 [docs/architecture/](../../docs/architecture/README.md)가 맡는다. 여기에는 **정본 링크와 1~3줄 요약만** 둔다. 쓰는 법은 [README.md](README.md).

- 2027-01-01 — 에이전트 자산을 3분할했다: `.agents/`(de-jure 표준) · `.silent/`(저장소 전용 de-facto 설정) · `docs/agent/`(사람이 읽는 안내). 근거: [docs/agent/README.md](../../docs/agent/README.md) (PR #118, `d73682a2`)
- 2027-01-01 — 슬래시 명령 28개를 별칭 포함 `.agents/skills/<이름>/SKILL.md` 스킬로 통합했다. 근거: [docs/agent/README.md](../../docs/agent/README.md)
- 2027-01-02 — `.silent/memory/`를 신설했다. 정제된 공용 파일(`README.md`·`TEMPLATE.md`·`SHARED.md`)만 Git 추적하고, 계속 쌓이는 일지·로컬 캐시는 `.gitignore` 허용 목록 밖이라 기본 무시된다. 근거: [README.md](README.md)
