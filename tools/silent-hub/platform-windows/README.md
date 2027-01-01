# platform-windows

Windows 트레이 전용 구현입니다. 코어는 상위 폴더에 있습니다.

`tray-status.ps1`은 `tray-config.json`의 `services`를 읽어 `process`(실행 파일 이름)와 `match`(명령줄 글자)로 실행 중 여부를 판정하고, `launch`가 있는 프로그램이 죽어 있으면 다시 띄웁니다.
