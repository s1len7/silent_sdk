# platform-windows

Windows 트레이 전용 구현입니다. 코어는 상위 폴더에 있습니다.

`tray-status.ps1`은 `tray-config.json`의 `services`를 읽어 `process`(실행 파일 이름)와 `match`(명령줄 글자)로 실행 중 여부를 판정하고, `launch`가 있는 프로그램이 죽어 있으면 다시 띄웁니다.

모니터 페이지에서 `launch` 서비스를 중지하면 저장소 `tmp/stopped-<name>.flag` 파일이 생기고, 그 파일이 있는 동안 `tray-status.ps1`은 다시 띄우지 않습니다. `core_service._stopped_flag`와 같은 경로를 씁니다.
