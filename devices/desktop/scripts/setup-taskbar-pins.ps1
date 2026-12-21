# Pin apps to the taskbar. Run as admin, in the user session.
# Keeps existing pins including Edge in its original position, and
# appends Chrome, VS Code and PuTTY at the right end.
# Method: a taskbar layout policy appends Chrome, VS Code and PuTTY, then the
# Shortcut files alone do not change the taskbar on Windows 11.

$ErrorActionPreference = 'Stop'
# The LockedStartLayout policy only applies on Pro and above; Home ignores it,
# so writing the registry there would report success without pinning anything.
# Check the edition directly, like setup-rdp.ps1.
$edition = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').EditionID
if ($edition -like 'Core*') {
    Write-Host "Taskbar layout policy is not supported on Windows Home ($edition), skipped"
    $global:SetupStepSkipped = $true
    return
}

$layout = "$env:TEMP\taskbar-layout.xml"
@'
<?xml version="1.0" encoding="utf-8"?>
<LayoutModificationTemplate xmlns="http://schemas.microsoft.com/Start/2014/LayoutModification" xmlns:defaultlayout="http://schemas.microsoft.com/Start/2014/FullDefaultLayout" xmlns:taskbar="http://schemas.microsoft.com/Start/2014/TaskbarLayout" Version="1">
  <CustomTaskbarLayoutCollection>
    <defaultlayout:TaskbarLayout>
      <taskbar:TaskbarPinList>
        <taskbar:DesktopApp DesktopApplicationLinkPath="%ALLUSERSPROFILE%\Microsoft\Windows\Start Menu\Programs\Google Chrome.lnk"/>
        <taskbar:DesktopApp DesktopApplicationLinkPath="%ALLUSERSPROFILE%\Microsoft\Windows\Start Menu\Programs\Visual Studio Code\Visual Studio Code.lnk"/>
        <taskbar:DesktopApp DesktopApplicationLinkPath="%ALLUSERSPROFILE%\Microsoft\Windows\Start Menu\Programs\PuTTY (64-bit)\PuTTY.lnk"/>
      </taskbar:TaskbarPinList>
    </defaultlayout:TaskbarLayout>
  </CustomTaskbarLayoutCollection>
</LayoutModificationTemplate>
'@ | Set-Content $layout -Encoding UTF8

$policy = 'HKCU:\Software\Policies\Microsoft\Windows\Explorer'
New-Item $policy -Force | Out-Null
Set-ItemProperty $policy LockedStartLayout 1
Set-ItemProperty $policy StartLayoutFile $layout
Write-Host 'Taskbar layout policy set: append Chrome, VS Code and PuTTY'
Write-Host 'Restart Explorer to apply the taskbar pins'
