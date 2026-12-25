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

CONFIG_PATH=/data/options.json
SHARE_DIR=/share

CUSTOM_FILE=$(jq --raw-output ".customfile" $CONFIG_PATH)
MODEL=$(jq --raw-output ".model" $CONFIG_PATH)
TYPE=$(jq --raw-output ".type" $CONFIG_PATH)
JS_FILE=$MODEL"_"$TYPE"_wallpad.js"

if [ -f $SHARE_DIR/$CUSTOM_FILE ]; then
	log_console 'run' "[Info] Initializing with Custom file: $CUSTOM_FILE"
	JS_FILE=$CUSTOM_FILE
else
  	if [ ! -f $SHARE_DIR/$JS_FILE ]; then
		LS_RESULT=`ls $SHARE_DIR | grep wallpad`
		if [ $? -eq 0 ]; then
			rm $SHARE_DIR/*wallpad.js
		fi
        cp /js/$MODEL"_"$TYPE".js" $SHARE_DIR/$JS_FILE
	fi
fi

# start server
log_console 'run' "[Info] Wallpad Controller stand by... : $JS_FILE"

JS_FILE=/$SHARE_DIR/$JS_FILE
node $JS_FILE

#while true; do echo "still live"; sleep 1800; done
