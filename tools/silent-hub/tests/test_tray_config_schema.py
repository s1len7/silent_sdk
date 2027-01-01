"""tray-config.json JSON Schema 회귀 테스트.

tools/silent-hub/tray-config.schema.json이 실제 설정 파일의 모든 필드와
타입을 덮는지 확인한다. jsonschema 패키지가 설치되어 있으면 Draft 2020-12
검증기를 쓰고, 없으면 추가 의존성 없이 같은 규칙(type·enum·const·
required·properties·additionalProperties·items·minimum·maximum·minLength)을
검사하는 최소 검증기를 쓴다.
"""
import json
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
SCHEMA_PATH = HERE / "tray-config.schema.json"
CONFIG_PATH = HERE / "tray-config.json"


def _type_ok(value, expected):
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True


def _validate_basic(value, schema, path="$"):
    """jsonschema가 없을 때 쓰는 최소 검증기. 이 스키마가 쓰는 키워드만 지원한다."""
    errors = []
    expected = schema.get("type")
    if expected is not None:
        types = expected if isinstance(expected, list) else [expected]
        if not any(_type_ok(value, kind) for kind in types):
            errors.append(f"{path}: expected {expected}, got {type(value).__name__}")
            return errors
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} is not one of {schema['enum']!r}")
    if isinstance(value, str) and "pattern" in schema and not re.search(schema["pattern"], value):
        errors.append(f"{path}: {value!r} does not match pattern {schema['pattern']!r}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value!r} < minimum {schema['minimum']!r}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value!r} > maximum {schema['maximum']!r}")
    if isinstance(value, str) and "minLength" in schema and len(value) < schema["minLength"]:
        errors.append(f"{path}: string shorter than minLength {schema['minLength']!r}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required property {key!r}")
        properties = schema.get("properties", {})
        for key, item in value.items():
            if key in properties:
                errors.extend(_validate_basic(item, properties[key], f"{path}.{key}"))
            elif schema.get("additionalProperties", True) is False:
                errors.append(f"{path}: unexpected property {key!r}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            errors.extend(_validate_basic(item, schema["items"], f"{path}[{index}]"))
    if "anyOf" in schema:
        branches = [_validate_basic(value, sub, path) for sub in schema["anyOf"]]
        if all(branch_errors for branch_errors in branches):
            errors.append(f"{path}: does not satisfy any of the allowed alternatives")
    return errors


def validate(instance, schema):
    """Return a list of validation error messages (empty when valid)."""
    try:
        import jsonschema  # type: ignore
    except ImportError:
        return _validate_basic(instance, schema)
    validator_cls = jsonschema.validators.validator_for(schema)
    validator_cls.check_schema(schema)
    validator = validator_cls(schema)
    return [error.message for error in validator.iter_errors(instance)]


def load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def load_repo_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))


class TrayConfigSchemaTest(unittest.TestCase):
    def test_schema_uses_draft_2020_12(self):
        schema = load_schema()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["type"], "object")

    def test_schema_itself_is_well_formed(self):
        try:
            import jsonschema  # type: ignore
        except ImportError:
            return
        schema = load_schema()
        validator_cls = jsonschema.validators.validator_for(schema)
        validator_cls.check_schema(schema)

    def test_repo_config_declares_schema(self):
        config = load_repo_config()
        self.assertEqual(config.get("$schema"), "./tray-config.schema.json")

    def test_repo_tray_config_validates_against_schema(self):
        schema = load_schema()
        config = load_repo_config()
        errors = validate(config, schema)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_minimal_setup_config_validates(self):
        # setup-silent-hub.ps1 creates this minimal file when tray-config.json is missing.
        schema = load_schema()
        self.assertEqual(validate({"pollSeconds": 60}, schema), [])

    def test_all_known_sections_validate(self):
        schema = load_schema()
        sample = {
            "$schema": "./tray-config.schema.json",
            "appName": "silent-hub",
            "taskName": "silent-hub",
            "pollSeconds": 60,
            "monitorPort": 8777,
            "services": [
                {
                    "name": "agent-bridge",
                    "process": "pythonw",
                    "match": "middleware.py",
                    "port": 14674,
                    "task": "",
                    "source": "tools/silent-hub/agent-bridge",
                    "launch": {"file": "pythonw", "args": "agent-bridge\\middleware.py --config agent-bridge\\config.json"},
                }
            ],
            "periodicTasks": [{"task": "SilentAgentAutoResumePoll", "name": "Agent Auto Resume Poll"}],
            "exemptSources": [{"source": "tools/silent-hub/agent-bridge/slack", "reason": "manual"}],
            "exemptMatches": [{"match": "program files\\tool.exe", "reason": "outside repo"}],
            "exemptTasks": [{"task": "Sandbox", "reason": "one-shot"}],
            "exemptProcesses": [{"process": "monitor-server.py", "reason": "tray child"}],
            "shortcuts": [{"name": "Autoruns", "target": "%ProgramFiles%\\Sysinternals\\Autoruns64.exe", "installUrl": "https://example.com/autoruns", "source": "devices/desktop/scripts/setup-sysinternals.ps1"}],
            "youtube": {
                "url": "https://www.youtube.com/watch?v=abc",
                "adSkip": {"enabled": True, "pollSeconds": 1},
                "autoResume": {
                    "enabled": True,
                    "pollSeconds": 1,
                    "retrySeconds": 10,
                    "adMaxDurationSeconds": 180,
                    "adTitlePatterns": ["\\b\\d+s\\b.*\\b\\d{3,4}x\\d{3,4}\\b"],
                },
                "resumePrompt": {
                    "enabled": True,
                    "retrySeconds": 10,
                    "adMaxDurationSeconds": 180,
                    "adTitlePatterns": ["\\b\\d+s\\b.*\\b\\d{3,4}x\\d{3,4}\\b"],
                },
            },
            "sshStatus": {"file": "ssh-status.json", "staleSeconds": 180},
            "voice": {
                "backend": "builtin",
                "backends": {"builtin": {"service": "wakeword@control-chat-ui"}, "glassist": {"service": "glassist"}},
            },
            "tui": {
                "theme": "crt-green",
                "rain": True,
                "chatHeight": 12,
                "keybindings": {"prevView": "left", "nextView": "right"},
                "shell": {"menuBar": True, "tabBar": True, "statusBar": True},
            },
            "monitor": {"tailscaleAllowedUsers": ["user@example.com"], "allowOsAuth": True},
            "macros": {"webApply": False},
            "scrcpy": {"devices": [{"name": "phone", "serial": "R3KL"}]},
            "homeAssistant": {"url": "http://127.0.0.1:8123"},
        }
        errors = validate(sample, schema)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_schema_rejects_invalid_values(self):
        schema = load_schema()
        cases = [
            {"pollSeconds": "60"},
            {"pollSeconds": -1},
            {"monitorPort": 70000},
            {"unknownKey": True},
            {"services": [{"process": "python"}]},
            {"services": [{"name": "svc", "port": "14674"}]},
            {"services": [{"name": "svc", "launch": {"args": "x"}}]},
            {"services": [{"name": "svc"}]},
            {"services": [{"name": "svc", "port": 0}]},
            {"services": [{"name": "svc", "process": "python", "match": "", "port": 0, "task": ""}]},
            {"services": [{"name": "svc", "port": 0, "match": "   "}]},
            {"services": [{"name": "svc", "port": 0, "task": "   "}]},
            {"voice": {"backend": "other"}},
            {"tui": {"theme": "neon"}},
            {"youtube": {"adSkip": {"enabled": True, "pollSeconds": 0}}},
            {"youtube": {"autoResume": {"enabled": True, "pollSeconds": 0}}},
            {"exemptTasks": [{"task": "Sandbox"}]},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertNotEqual(validate(case, schema), [])

    def test_all_theme_and_voice_backend_values_validate(self):
        schema = load_schema()
        for theme in ("crt-green", "ega", "codec"):
            self.assertEqual(validate({"tui": {"theme": theme}}, schema), [], theme)
        for backend in ("builtin", "glassist"):
            self.assertEqual(validate({"voice": {"backend": backend}}, schema), [], backend)

    def test_service_requires_a_liveness_signal(self):
        schema = load_schema()
        valid = (
            {"name": "port-only", "process": "", "match": "", "port": 8000},
            {"name": "task-only", "task": "SomeTask"},
            {"name": "match-only", "process": "python", "match": "bridge.py", "port": 0},
        )
        for svc in valid:
            with self.subTest(svc=svc):
                self.assertEqual(validate({"services": [svc]}, schema), [])
        invalid = (
            {"name": "empty"},
            {"name": "empty", "process": "", "match": "", "port": 0, "task": ""},
            {"name": "empty", "process": "python", "match": "", "port": 0},
            {"name": "blank-match", "match": "   ", "port": 0},
            {"name": "blank-task", "task": "   ", "port": 0},
        )
        for svc in invalid:
            with self.subTest(svc=svc):
                self.assertNotEqual(validate({"services": [svc]}, schema), [])

    def test_boundary_values_are_accepted(self):
        schema = load_schema()
        cases = [
            {"pollSeconds": 0},
            {"monitorPort": 1},
            {"monitorPort": 65535},
            {"services": [{"name": "svc", "port": 0, "task": "svc-task"}]},
            {"services": [{"name": "svc", "port": 0, "match": "svc.py"}]},
            {"services": [{"name": "svc", "port": 0, "task": "svc-task", "match": ""}]},
            {"services": [{"name": "svc", "port": 65535}]},
            {"youtube": {"adSkip": {"enabled": True, "pollSeconds": 1}}},
            {"sshStatus": {"staleSeconds": 1}},
            {"tui": {"chatHeight": None}},
            {"tui": {"chatHeight": 4}},
            {"services": []},
            {"monitor": {"tailscaleAllowedUsers": []}},
            {"youtube": {"autoResume": {"enabled": False, "pollSeconds": 1, "adTitlePatterns": []}}},
            {"youtube": {"resumePrompt": {"enabled": False, "adTitlePatterns": []}}},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(validate(case, schema), [])

    def test_nested_unknown_properties_are_rejected(self):
        schema = load_schema()
        cases = [
            {"tui": {"bogus": 1}},
            {"tui": {"keybindings": {"prevView": "left", "other": "x"}}},
            {"tui": {"shell": {"menuBar": True, "extra": False}}},
            {"voice": {"backends": {"other": {"service": "x"}}}},
            {"voice": {"backends": {"builtin": {"service": "x", "extra": 1}}}},
            {"services": [{"name": "svc", "extra": True}]},
            {"services": [{"name": "svc", "launch": {"file": "x", "extra": "y"}}]},
            {"youtube": {"adSkip": {"enabled": True, "extra": 1}}},
            {"youtube": {"autoResume": {"enabled": True, "extra": 1}}},
            {"youtube": {"resumePrompt": {"enabled": True, "extra": 1}}},
            {"sshStatus": {"file": "x.json", "extra": 1}},
            {"monitor": {"allowOsAuth": True, "extra": 1}},
            {"macros": {"webApply": True, "extra": 1}},
            {"scrcpy": {"devices": [{"name": "p", "serial": "S1", "extra": 1}]}},
            {"homeAssistant": {"url": "http://x", "extra": 1}},
            {"shortcuts": [{"target": "x", "extra": 1}]},
            {"periodicTasks": [{"task": "T", "extra": 1}]},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertNotEqual(validate(case, schema), [])

    def test_missing_nested_required_fields_are_rejected(self):
        schema = load_schema()
        cases = [
            {"periodicTasks": [{"name": "x"}]},
            {"exemptSources": [{"source": "x"}]},
            {"exemptMatches": [{"reason": "x"}]},
            {"exemptProcesses": [{"reason": "x"}]},
            {"shortcuts": [{"name": "x"}]},
            {"services": [{"name": "svc", "launch": {"args": "x"}}]},
            {"scrcpy": {"devices": [{"name": "p"}]}},
            {"scrcpy": {"devices": [{"serial": "S1"}]}},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertNotEqual(validate(case, schema), [])

    def test_more_invalid_types_and_ranges_are_rejected(self):
        schema = load_schema()
        cases = [
            {"pollSeconds": True},
            {"pollSeconds": 1.5},
            {"monitorPort": 0},
            {"monitorPort": True},
            {"appName": 5},
            {"appName": ""},
            {"services": {"name": "svc"}},
            {"services": [{"name": ""}]},
            {"services": [{"name": "svc", "launch": {"file": ""}}]},
            {"exemptTasks": [{"task": "T", "reason": ""}]},
            {"tui": {"keybindings": {"prevView": ""}}},
            {"tui": {"shell": {"menuBar": "yes"}}},
            {"tui": {"chatHeight": 3}},
            {"tui": {"chatHeight": "12"}},
            {"voice": {"backends": {"builtin": {"service": 5}}}},
            {"youtube": {"autoResume": {"enabled": True, "pollSeconds": True}}},
            {"youtube": {"autoResume": {"enabled": True, "retrySeconds": 0}}},
            {"youtube": {"autoResume": {"enabled": True, "adTitlePatterns": [1]}}},
            {"youtube": {"autoResume": {"enabled": True, "adTitlePatterns": "x"}}},
            {"youtube": {"resumePrompt": {"enabled": True, "adTitlePatterns": [1]}}},
            {"youtube": {"resumePrompt": {"enabled": True, "adTitlePatterns": "x"}}},
            {"macros": {"webApply": "yes"}},
            {"shortcuts": [{"target": ""}]},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertNotEqual(validate(case, schema), [])

    def test_stdlib_fallback_validator_works_without_jsonschema(self):
        """jsonschema가 설치된 CI에서도 추가 의존성 없는 대체 검증기의 규칙을 고정한다."""
        schema = load_schema()
        self.assertEqual(_validate_basic(load_repo_config(), schema), [])
        self.assertEqual(_validate_basic({"pollSeconds": 60}, schema), [])
        for case in (
            {"pollSeconds": "60"},
            {"unknownKey": True},
            {"tui": {"bogus": 1}},
            {"voice": {"backends": {"other": {}}}},
            {"services": [{"name": "svc", "launch": {"args": "x"}}]},
            {"services": [{"name": "svc", "port": 0}]},
            {"services": [{"name": "svc", "process": "", "match": ""}]},
            {"scrcpy": {"devices": [{"name": "p"}]}},
            {"tui": {"chatHeight": 3}},
            {"tui": {"theme": "neon"}},
        ):
            with self.subTest(case=case):
                self.assertNotEqual(_validate_basic(case, schema), [], case)

    def test_schema_uses_only_keywords_supported_by_stdlib_fallback(self):
        supported = {
            "$schema", "title", "description", "type", "additionalProperties",
            "properties", "items", "required", "minimum", "maximum", "minLength",
            "enum", "const", "pattern", "anyOf",
        }
        used = set()

        def walk(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in ("properties",):
                        for sub in value.values():
                            walk(sub)
                        continue
                    used.add(key)
                    walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(load_schema())
        self.assertEqual(used - supported, set())


if __name__ == "__main__":
    unittest.main()
