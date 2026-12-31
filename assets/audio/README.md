# audio

효과음·알림음·배경음악. 음원(MP3)은 저장소에 커밋하지 않고, 아래 스크립트로 공식 사이트에서 내려받는다.
파일마다 출처와 라이선스를 이 표에 적을 것

## 내려받기

저장소를 `~/silent_sdk`에 받아 두었다고 가정한다.

macOS·Linux:

```sh
~/silent_sdk/assets/audio/download.sh
```

다시 받기: `~/silent_sdk/assets/audio/download.sh --force`

Windows(PowerShell):

```powershell
& "$HOME\silent_sdk\assets\audio\download.ps1"
```

다시 받기: `& "$HOME\silent_sdk\assets\audio\download.ps1" -Force`

이미 받은 파일은 건너뛴다. 받은 MP3는 `.gitignore`로 커밋되지 않는다.

| 파일 | 곡 · 작곡가 | 출처 (원본 URL) | 라이선스 | 크레딧 (표시 필수인 경우) |
| --- | --- | --- | --- | --- |
| `kevin-macleod-carefree.mp3` | Carefree · Kevin MacLeod (3:25, 원본 파일 그대로) | [incompetech](https://incompetech.com/music/royalty-free/mp3-royaltyfree/Carefree.mp3) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | "Carefree" Kevin MacLeod (incompetech.com) Licensed under Creative Commons: By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/ |
| `kevin-macleod-monkeys-spinning-monkeys.mp3` | Monkeys Spinning Monkeys · Kevin MacLeod (2:05, 원본 파일 그대로) | [incompetech](https://incompetech.com/music/royalty-free/mp3-royaltyfree/Monkeys%20Spinning%20Monkeys.mp3) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | "Monkeys Spinning Monkeys" Kevin MacLeod (incompetech.com) Licensed under Creative Commons: By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/ |
