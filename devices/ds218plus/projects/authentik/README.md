# authentik (ds218plus)

SSO(통합 로그인) 프로젝트다(내부망 전용, 포트 39000). `postgres:16-alpine`과 `ghcr.io/goauthentik/server`(기본 태그 `2026.5.4`)를 띄우고, env 값은 같은 폴더 `.env`([.env.example](.env.example))에 둔다. compose는 [compose.yaml](compose.yaml). 용도·포트 표는 [ds218plus README](../../README.md)에 있다.
