param(
  [Parameter(Mandatory = $true)]
  [ValidateSet('intraday','ticks','l2','l2watch','history','weekly','openEastmoney','openPWA','announcements','datahealth','focusreview','focusmidday','focusweekly','focuspremarket','focusauction','focusopen','shadowlive','afternoonwatch','levelwatch','closeflash')]
  [string]$Task
)

$ErrorActionPreference = "Continue"
$Base = "E:\12-1-good\hk-radar-pwa"
$Research = Join-Path $Base "research"
$Downloads = "D:\Users\11341\Downloads"
$LogDir = Join-Path $Research "forward_data\logs"
$Node = "C:\Program Files\nodejs\node.exe"
$Python = "C:\Users\11341\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
$Edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
$Eastmoney = "D:\eastmoney\swc8\mainfree.exe"
$PwaUrl = "https://dengfong3.github.io/hk-radar/"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir ("{0}_{1}.log" -f $Task, (Get-Date -Format "yyyyMMdd_HHmmss"))

function Write-Log($msg) {
  $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
  Write-Output $line
  Add-Content -Path $Log -Value $line -Encoding UTF8
}

function Invoke-Logged([string]$exe, [string[]]$cmdArgs) {
  Write-Log ("RUN " + $exe + " " + ($cmdArgs -join " "))
  & $exe @cmdArgs 2>&1 | ForEach-Object { Add-Content -Path $Log -Value $_ -Encoding UTF8; Write-Output $_ }
}

Set-Location $Base
Write-Log "TASK=$Task start"

switch ($Task) {
  "intraday" {
    Invoke-Logged $Node @("research\collect_intraday_v4.mjs")
  }
  "announcements" {
    Invoke-Logged $Python @("research\sync_pwa_watchlist.py", "--downloads", $Downloads)
    Invoke-Logged $Python @("research\collect_announcements.py", "--days=3")
  }
  "datahealth" {
    Invoke-Logged $Python @("scripts\data_health_check.py")
  }
  "focusreview" {
    Invoke-Logged $Python @("scripts\ml\sync_alert_ledger.py")
    Invoke-Logged $Python @("scripts\ml\shadow_outcome.py")
    Invoke-Logged $Python @("scripts\ml\shadow_validation.py")
    Invoke-Logged $Python @("scripts\ml\focus_review.py")
    Invoke-Logged $Python @("scripts\ml\plan_watch_300308.py")
    Invoke-Logged $Python @("scripts\ml\alert_shadow_1218.py", "--date", (Get-Date -Format "yyyyMMdd"))
  }
  "focuspremarket" {
    Invoke-Logged $Python @("scripts\ml\focus_premarket.py")
  }
  "focusauction" {
    Invoke-Logged $Python @("scripts\ml\focus_auction.py")
  }
  "focusmidday" {
    Invoke-Logged $Python @("scripts\ml\sync_alert_ledger.py")
    Invoke-Logged $Python @("scripts\ml\shadow_outcome.py")
    Invoke-Logged $Python @("scripts\ml\shadow_validation.py")
    Invoke-Logged $Python @("scripts\ml\focus_review.py", "--midday")
    Invoke-Logged $Python @("scripts\ml\plan_watch_300308.py")
  }
  "focusopen" {
    Invoke-Logged $Python @("scripts\ml\sync_alert_ledger.py")
    Invoke-Logged $Python @("scripts\ml\focus_review.py", "--open", "--partial-ok")
  }
  "shadowlive" {
    Invoke-Logged $Python @("scripts\ml\alert_shadow_live.py", "--loop", "--until=10:30:00")
    Invoke-Logged $Python @("scripts\ml\shadow_outcome.py")
    Invoke-Logged $Python @("scripts\ml\shadow_validation.py")
  }
  "afternoonwatch" {
    Invoke-Logged $Python @("scripts\ml\watch_afternoon_300308.py", "--until=15:00:00")
  }
  "levelwatch" {
    Invoke-Logged $Python @("scripts\ml\level_watch_300308.py", "--until=15:00:00", "--interval=3")
  }
  "closeflash" {
    Invoke-Logged $Python @("scripts\ml\close_flash_300308.py")
  }
  "focusweekly" {
    Invoke-Logged $Python @("scripts\ml\focus_weekly.py")
    Invoke-Logged $Python @("scripts\ml\shadow_validation.py")
    Invoke-Logged $Python @("scripts\ml\alert_shadow_summary.py")
  }
  "ticks" {
    Invoke-Logged $Python @("research\collect_ticks_auto.py", "--loop", "--until=15:05")
  }
  "l2" {
    Invoke-Logged $Python @("research\run_l2_daily.py")
  }
  "l2watch" {
    Invoke-Logged $Python @("scripts\watch_l2_focus.py", "--until=15:05:30")
  }
  "history" {
    Invoke-Logged $Python @("research\collect_history_v4.py", "--days=2", "--lhb-retries=6", "--lhb-wait=60")
  }
  "weekly" {
    Invoke-Logged $Python @("research\collect_history_v4.py", "--days=7", "--lhb-retries=6", "--lhb-wait=60")
    $Backup = Join-Path $Research "forward_data\backups"
    New-Item -ItemType Directory -Force -Path $Backup | Out-Null
    $zip = Join-Path $Backup ("forward_data_{0}.zip" -f (Get-Date -Format "yyyyMMdd"))
    $src = Join-Path $Research "forward_data"
    try {
      Compress-Archive -Path $src -DestinationPath $zip -Force
      Write-Log "BACKUP $zip"
    } catch {
      Write-Log ("BACKUP FAILED: " + $_.Exception.Message)
    }
  }
  "openEastmoney" {
    $p = Get-Process -Name "mainfree" -ErrorAction SilentlyContinue
    if ($p) {
      Write-Log "Eastmoney already running; skip launch"
    } else {
      Start-Process -FilePath $Eastmoney -WorkingDirectory (Split-Path $Eastmoney)
      Write-Log "Started Eastmoney"
    }
  }
  "openPWA" {
    Start-Process -FilePath $Edge -ArgumentList @("--new-window", $PwaUrl)
    Write-Log "Opened PWA in Edge"
  }
}

Write-Log "TASK=$Task done"
