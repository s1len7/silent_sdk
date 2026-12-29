# safe-delete

되돌리기 어려운 삭제를 백업 검증 뒤에만 수행하는 래퍼다.

## 예약 작업 삭제

```powershell
# 백업만 (삭제 안 함)
powershell -File tools\safe-delete\remove-scheduled-task.ps1 -TaskName '작업 이름' -BackupOnly

# 백업 확인 후 삭제
powershell -File tools\safe-delete\remove-scheduled-task.ps1 -TaskName '작업 이름1','작업 이름2'
```

- 각 작업의 XML을 `tmp/task-backup/`에 내보내고, 파일이 있고 비어 있지 않을 때만 삭제한다.
- 하나라도 백업에 실패하면 그 작업은 지우지 않고 전체를 중단한다.
- 복원: `Register-ScheduledTask -TaskName '이름' -Xml (Get-Content 백업.xml -Raw)`
