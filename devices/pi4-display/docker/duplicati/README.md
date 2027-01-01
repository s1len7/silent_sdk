# duplicati

Duplicati 백업 compose다(`lscr.io/linuxserver/duplicati:latest`, 포트 8200, `network_mode: bridge`). `DUPLICATI_SETTINGS_ENCRYPTION_KEY`·`DUPLICATI_WEBSERVICE_PASSWORD`는 `.env`([.env.example](.env.example))에서 읽고, `/home` 등 백업 원본과 설정은 `./data`에 바인드된다. 장비 README의 `진행 예정` 항목이다.
