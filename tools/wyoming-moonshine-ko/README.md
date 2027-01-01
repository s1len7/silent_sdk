# wyoming-moonshine-ko

> **상태:** 시험(trial) — HA 한국어 STT 파이프라인 채택 여부를 판정할 때까지 유지한다.

Moonshine tiny-ko(27M, 한국어 전용) STT를 HA Wyoming 연동으로 붙이는 시험 서버.

## 상태

- 정적 준비 완료 (2026-12-28): 프로토콜 골격, compose, 정적 테스트 통과
- 동적 테스트 전: decoder merged 그래프 입출력 확정, 모델 파일 배치, 실제 인식·속도 측정

## 동적 테스트 순서 (내일)

1. 모델 파일 받기: `onnx-community/moonshine-tiny-ko-ONNX`의
   `encoder_model_quantized.onnx`, `decoder_model_merged_quantized.onnx`, `tokenizer.json`을 `data/model/`에 배치
2. decoder 그래프 입력·출력 이름 확인 후 `MoonshineTranscriber.transcribe` 완성
3. desktop에서 먼저 기능 테스트: 합성 명령 4개 + 실제 호출, SenseVoice와 정확도·시간 비교
4. NAS 성능 테스트: 같은 음성으로 시간 측정, warmup 사이드카 적용 검토
5. 이기면 HA 파이프라인 STT 교체, 지면 폐기

## 비교 기준 (2026-12-28 측정)

| 모델 | desktop | NAS |
|---|---|---|
| SenseVoice | 0.25~0.35초 | 약 3초 (warmup 후 첫 호출 3.55초) |
