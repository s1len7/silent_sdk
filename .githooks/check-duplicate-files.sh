#!/bin/sh
# 같은 기능 파일 중복 경고: 같은 이름의 스크립트가 여러 폴더에 있으면
# 복사본일 수 있으니 공용 모듈로 합칠지 확인하라고 경고만 출력한다.
# 차단하지 않는다. setup-*.ps1처럼 장비별 동명이 정상인 파일은 제외한다.
git ls-files -- '*.ps1' '*.py' '*.sh' | awk -F/ '
  { name = $NF }
  name ~ /^setup[-_.]/ || name ~ /^lib[-_.]/ || name ~ /^test_/ || name ~ /_test\./ { next }
  name == "conftest.py" || name == "__init__.py" || name == "run.ps1" || name == "run.sh" { next }
  name == "server.py" || name == "bridge.py" || name == "register-task.ps1" { next }
  name == "silent_log.py" { next }  # 배포 복사본, 정합성은 check-silent-log-drift가 보장
  { count[name]++; paths[name] = paths[name] " " $0 }
  END {
    for (n in count) if (count[n] > 1)
      printf "warn: duplicate file name %s:%s (consider a shared module)\n", n, paths[n]
  }' >&2
exit 0
