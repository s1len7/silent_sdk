# docker-entrypoint.d

nginx 진입점 스크립트 2개다. `05-phonebox-user.sh`는 uid 1000 `phonebox` 계정을 만들고, `15-phonebox-lan-ip.sh`는 기본 경로 인터페이스의 LAN IPv4를 찾아 템플릿의 `__LAN_IP__`를 바꿔 `/etc/nginx/conf.d/default.conf`를 만든다.
