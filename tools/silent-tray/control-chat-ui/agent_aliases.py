"""한·영 에이전트 이름 별칭 정본(config/agent-aliases.json)으로 GUI 창 제목을 맞춘다.

창 탐색 코드가 "Pickle"/"피클" 같은 창 제목 문자열을 직접 비교하지 않고
이 모듈을 통해서만 별칭을 얻는다. 레지스트리에 없는 이름은 매칭하지 않는다.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY_PATH = HERE.parents[2] / "config" / "agent-aliases.json"


def load_registry(path: Path | None = None) -> dict:
    """별칭 레지스트리의 agents 사전. 파일이 없거나 깨지면 빈 사전."""
    source = Path(path) if path else REGISTRY_PATH
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    agents = data.get("agents") if isinstance(data, dict) else None
    return agents if isinstance(agents, dict) else {}


def resolve_agent(name: str, path: Path | None = None) -> str | None:
    """정본 키나 별칭(대소문자 무시)을 정본 키로 바꾼다. 미등록 이름은 None."""
    if not isinstance(name, str) or not name.strip():
        return None
    wanted = name.strip().lower()
    for agent, entry in load_registry(path).items():
        terms = [agent] + list((entry or {}).get("aliases") or [])
        if wanted in (str(term).strip().lower() for term in terms):
            return agent
    return None


def aliases_for(agent: str, path: Path | None = None) -> list[str]:
    """에이전트 키 또는 별칭으로 등록된 창 제목 별칭 목록. 미등록이면 빈 목록."""
    key = resolve_agent(agent, path)
    if not key:
        return []
    entry = load_registry(path).get(key) or {}
    return [str(alias) for alias in (entry.get("aliases") or []) if str(alias).strip()]


def matches_title(title: str, agent: str, path: Path | None = None) -> bool:
    """창 제목에 에이전트 별칭이 들어 있는지 대소문자 무시로 본다.

    agent에는 정본 키("pickle")뿐 아니라 별칭("피클", "Pickle")도 줄 수 있어
    "피클"로 "Pickle" 창을, "Pickle"로 "피클" 창을 찾는 양방향 매칭이 된다.
    """
    if not isinstance(title, str) or not title.strip():
        return False
    lowered = title.lower()
    return any(alias.lower() in lowered for alias in aliases_for(agent, path))
