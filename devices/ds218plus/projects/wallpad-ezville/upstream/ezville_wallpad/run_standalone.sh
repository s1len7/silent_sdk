#!/bin/sh

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다 (bash 전용).
# sh로 실행되거나 라이브러리를 못 찾으면(컨테이너 단독 배포 등) 기존 echo와 같은 출력으로 계속한다.
if ! command -v log_console >/dev/null 2>&1; then
    if [ -n "${BASH_VERSION:-}" ]; then
        # shellcheck source=/dev/null
        . "$(dirname "$0")/../../../../../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    command -v log_console >/dev/null 2>&1 || log_console() { printf '%s\n' "${2:-}"; }
fi

ADDON_FILE=ezville_wallpad.py
OPTION_FILE=options_standalone.json
GENERATE_OPTION_SCRIPT=generate_options_standalone.py

if which sudo >/dev/null; then
	SUDO=sudo
else
	SUDO=
fi

if which apk >/dev/null; then
	$SUDO apk add --no-cache python3
	$SUDO apk add --no-cache py3-pip
elif which apt >/dev/null; then
	$SUDO apt install -y python3
	$SUDO apt install -y python3-pip
fi

python3 -m pip install --upgrade pip
python3 -m pip install pyserial
python3 -m pip install paho-mqtt

if [ ! -f $OPTION_FILE ]; then
	python3 $GENERATE_OPTION_SCRIPT $OPTION_FILE
	log_console 'run_standalone' "$OPTION_FILE is generated! please modify it then start this script again."
	exit 1
fi

python3 $ADDON_FILE $OPTION_FILE
