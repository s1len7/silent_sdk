# wallpad-ezville (ds218plus)

EzVille 월패드(RS485) 제어 프로젝트다. EW11 TCP 8899로 패킷을 받아 MQTT로 Home Assistant에 전달하며, 로컬 Dockerfile(`python:3.11-slim` + `paho-mqtt`)로 `wallpad-ezville:latest`를 빌드한다. 패킷 구조는 [PACKETS.md](PACKETS.md), 마운트 데이터는 [data/](data/README.md), 원본 소스는 [upstream/](upstream/README.md), compose는 [compose.yaml](compose.yaml). 용도·포트 표는 [ds218plus README](../../README.md)에 있다.
