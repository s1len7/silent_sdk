"""tray-config.json JSON Schema 회귀 테스트.

tools/silent-hub/tray-config.schema.json이 실제 설정 파일의 모든 필드와
타입을 덮는지 확인한다. jsonschema 패키지가 설치되어 있으면 Draft 2020-12
검증기를 쓰고, 없으면 추가 의존성 없이 같은 규칙(type·enum·const·
required·properties·additionalProperties·items·minimum·maximum·minLength)을
검사하는 최소 검증기를 쓴다.
"""
import json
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
            {"voice": {"backend": "other"}},
            {"tui": {"theme": "neon"}},
            {"youtube": {"adSkip": {"enabled": True, "pollSeconds": 0}}},
            {"exemptTasks": [{"task": "Sandbox"}]},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertNotEqual(validate(case, schema), [])


if __name__ == "__main__":
    unittest.main()
