[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$root = 'C:\Users\<user>\silent_sdk'
foreach ($line in Get-Content "$root\.env") {
  if ($line -match '^REMOTE_BRIDGE_TOKEN=(.+)$') { $env:REMOTE_BRIDGE_TOKEN = $Matches[1].Trim() }
}
Set-Location "$root\tools\remote-bridge"
& 'C:\Users\<user>\AppData\Local\Programs\Python\Python312\python.exe' server.py
