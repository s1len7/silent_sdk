"""회귀 방지: 한·영 에이전트 이름 차이("피클" ↔ "Pickle")로 창 탐색이 실패하지 않는지 검사한다.

- 별칭 정본은 `config/agent-aliases.json` 한 곳이고, 값은 실제로 확인된 이름만 둔다.
- GUI 창 탐색 코드는 제목 문자열을 직접 비교하지 않고 이 레지스트리를 읽는다.
- 등록되지 않은 이름은 매칭하지 않는다.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[2]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import agent_aliases  # noqa: E402

SERVER_PATH = HERE / "server.py"
SERVER_SPEC = importlib.util.spec_from_file_location("control_chat_ui_server_alias", SERVER_PATH)
SERVER = importlib.util.module_from_spec(SERVER_SPEC)
assert SERVER_SPEC and SERVER_SPEC.loader
SERVER_SPEC.loader.exec_module(SERVER)

WORKER_PATH = HERE / "control_chat_ui.ps1"
KAKAO_PATH = HERE / "backends" / "kakao_win32.py"
SANDBOX_PATH = ROOT / "devices" / "desktop" / "scripts" / "setup-sandbox.ps1"

# (정본 키, 영어 이름, 한글 이름)
PAIRS = [
    ("pickle", "Pickle", "피클"),
    ("muse", "Muse", "뮤즈"),
    ("kakao", "KakaoTalk", "카카오톡"),
]


class AliasRegistryTests(unittest.TestCase):
    def test_registry_holds_verified_names(self) -> None:
        registry = agent_aliases.load_registry()
        self.assertEqual(set(registry), {"pickle", "muse", "kakao"})
        for key, english, korean in PAIRS:
            self.assertEqual(agent_aliases.aliases_for(key), [english, korean], key)

    def test_registry_process_names(self) -> None:
        registry = agent_aliases.load_registry()
        self.assertEqual(registry["pickle"]["process"], "PickleWindows")
        self.assertEqual(registry["muse"]["process"], "Muse.Root")
        self.assertEqual(registry["kakao"]["process"], "KakaoTalk")

    def test_resolve_agent_accepts_key_and_both_languages(self) -> None:
        for key, english, korean in PAIRS:
            self.assertEqual(agent_aliases.resolve_agent(key), key)
            self.assertEqual(agent_aliases.resolve_agent(english), key)
            self.assertEqual(agent_aliases.resolve_agent(english.lower()), key)
            self.assertEqual(agent_aliases.resolve_agent(korean), key)

    def test_title_matches_both_ways(self) -> None:
        for _, english, korean in PAIRS:
            # 한글 이름으로 영어 창 제목을, 영어 이름으로 한글 창 제목을 찾는다.
            self.assertTrue(agent_aliases.matches_title(english, korean), (english, korean))
            self.assertTrue(agent_aliases.matches_title(korean, english), (korean, english))
            self.assertTrue(agent_aliases.matches_title(f"{english} - 대화", korean))
            self.assertTrue(agent_aliases.matches_title(f"{korean} 창", english))

    def test_unregistered_name_does_not_match(self) -> None:
        for name in ("hermes", "헤르메스", "Hermes", "slack", "Slack"):
            self.assertIsNone(agent_aliases.resolve_agent(name), name)
            self.assertEqual(agent_aliases.aliases_for(name), [], name)
            self.assertFalse(agent_aliases.matches_title(name, name), name)
        self.assertFalse(agent_aliases.matches_title("Pickle", "hermes"))
        self.assertFalse(agent_aliases.matches_title("Pickle", "pickle", path=Path("missing-registry.json")))
        self.assertFalse(agent_aliases.matches_title("", "pickle"))

    def test_every_profile_has_registered_aliases(self) -> None:
        for profile_name in SERVER.list_profiles():
            with self.subTest(profile=profile_name):
                aliases = agent_aliases.aliases_for(profile_name)
                self.assertTrue(aliases, profile_name)
                self.assertEqual(SERVER.load_profile(profile_name)["agent_aliases"], aliases)

    def test_registry_is_valid_json_with_agents(self) -> None:
        data = json.loads((ROOT / "config" / "agent-aliases.json").read_text(encoding="utf-8"))
        self.assertIn("agents", data)
        for entry in data["agents"].values():
            self.assertTrue(entry.get("aliases"))


class WindowLookupUsesRegistryTests(unittest.TestCase):
    def test_control_chat_ui_worker_reads_alias_registry(self) -> None:
        ps1 = WORKER_PATH.read_text(encoding="utf-8-sig")
        self.assertIn("function Get-AgentAliasList", ps1)
        self.assertIn("function Test-AgentAliasTitle", ps1)
        self.assertIn("agent-aliases.json", ps1)
        self.assertIn("agent_aliases", ps1)
        for literal in ("'*피클*'", "'*Pickle*'", "'*Muse*'"):
            self.assertNotIn(literal, ps1)

    def test_kakao_backend_reads_alias_registry(self) -> None:
        src = KAKAO_PATH.read_text(encoding="utf-8")
        self.assertIn("aliases_for", src)
        self.assertNotIn("MAIN_TITLES", src)

    def test_sandbox_setup_reads_alias_registry(self) -> None:
        ps1 = SANDBOX_PATH.read_text(encoding="utf-8-sig")
        self.assertIn("Get-AgentWindow @('pickle')", ps1)
        self.assertIn("Get-AgentWindow @('muse')", ps1)
        self.assertIn("agent-aliases.json", ps1)
        self.assertIn("'config\\agent-aliases.json'", ps1)
        for literal in ("'*피클*'", "'*Pickle*'", "'*Muse*'"):
            self.assertNotIn(literal, ps1)


if __name__ == "__main__":
    unittest.main()
