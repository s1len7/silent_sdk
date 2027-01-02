---
name: print-friendly-docs
description: 인쇄·게시용 안내문·장표·슬라이드·문서(사용금지 안내, 게시용 장표, Google Slides/Docs 템플릿, 인쇄용 PDF)를 만들거나 고칠 때 프린터 토너·잉크 소모를 최소로 줄이는 흰 배경·얇은 선·진한 글자 레이아웃과 검증 절차.
metadata:
  author: silent
  origin: custom
---

# `print-friendly-docs`

인쇄·게시해서 읽을 문서는 흰 배경·얇은 선·진한 글자만으로 짜서 프린터 토너와 잉크 소모를 최소화한다. 상위 원칙은 [SOUL.md](../../../SOUL.md)의 "리소스 소모를 최소화한다 (원칙)"를 따른다.

## 1. 핵심 원칙 — 토너·잉크 최소화

- **흰 배경 기본**: 바탕은 `#FFFFFF` 또는 투명. 꼭 필요한 곳만 채운다.
- **얇은 선**: 테두리·구분선은 1~2pt 실선.
- **진한 글자**: 제목·본문은 `#111111`, 보조 설명은 `#444444` 안팎의 진회색.
- **넓은 채움 금지**: 진한 빨강·검정 배너, 연한 색 채움 박스, 큰 그림자처럼 잉크를 넓게 먹는 요소를 두지 않는다.
- **흑백 인쇄 대비**: 흑백 레이저 인쇄에서도 제목·항목·값이 또렷이 구분돼야 한다. 색만으로 구분하지 말고 굵기·크기·선으로 나눈다.
- 색 강조는 가는 선이나 작은 글자에만 제한적으로 쓰고, 꼭 필요하면 `#B71C1C`처럼 어두운 색 1가지로 좁힌다.

## 2. 편집성 유지

- 시작시간·종료시간, 담당자, 사유처럼 사용자가 매번 채우는 템플릿 값은 이미지로 굽지 않는다.
- 텍스트·도형은 슬라이드·문서의 **네이티브 편집 가능 요소**로 만든다. 사용자가 값 부분을 눌러 바로 고칠 수 있어야 한다.

## 3. 검증 절차

1. 만든 뒤 썸네일·미리보기 이미지를 내려받는다(`gog --readonly slides thumbnail ... --out <path>`).
2. 이미지를 직접 열어 **흰 배경 여부, 한글 깨짐, 이모지 렌더링, 정렬, 겹침·넘침**을 눈으로 확인한다.
3. 고친 뒤에는 같은 경로에 다시 내려받아 이전 요소(배너·채움 박스)가 남지 않았는지 비교한다.

## 4. `gog slides` 실측 참고 사항 (2027-01-02 「사용금지」 1페이지 장표 파일럿)

- 새 프레젠테이션 첫 슬라이드에는 빈 자리표시자 `i0`·`i1`이 기본으로 들어 있다. `gog slides element delete <presentationId> i0 i1 --force`로 지운다(삭제는 `--force` 필요).
- `gog slides`에는 슬라이드 배경색을 지정하는 명령이 없다. 흰 기본 배경 위에 선·테두리 도형을 얹어 디자인한다.
- `style-text`의 `--range`는 UTF-16 기준 `start:end`가 필수다. 한글 1글자=1칸, `🚫` 같은 이모지=2칸으로 계산한다.
- `thumbnail --out <path>`로 같은 경로에 다시 저장할 때는 `--overwrite`가 필요하다.
- 파일럿에서 확인한 적용 순서: 채움 도형은 `gog slides element style ... --fill-color=#FFFFFF --outline-color=#222222 --outline-weight=1.5`, 구분선은 `gog slides element create-line ... --category=STRAIGHT ...` 뒤 `gog slides element style ... --kind=line --outline-color=#B71C1C --outline-weight=1.5`, 글자색은 `gog slides style-text ... --range=0:8 --text-color=#111111`로 바꿨다.
