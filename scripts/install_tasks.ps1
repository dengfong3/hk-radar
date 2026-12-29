# 创建「股你唔到」每日/每周自动任务（当前用户，无需管理员）
# 用法（PowerShell，普通权限）：
#   powershell -ExecutionPolicy Bypass -File scripts\install_tasks.ps1
# 卸载：
#   powershell -ExecutionPolicy Bypass -File scripts\install_tasks.ps1 -Uninstall

param([switch]$Uninstall)

$ErrorActionPreference = "Stop"
$Base = "E:\12-1-good\hk-radar-pwa"
$Wrapper = Join-Path $Base "scripts\run_scheduled_task.ps1"
$Pwsh = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$Python = "C:\Users\11341\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
$Pythonw = $Python -replace "python\.exe$", "pythonw.exe"
$Downloads = "D:\Users\11341\Downloads"

$tasks = @(
  @{ Name = "HKRadar-OpenEastmoney"; Task = "openEastmoney"; Time = "09:15"; Hours = 1;  Desc = "自动启动东方财富客户端" },
  @{ Name = "HKRadar-DataHealth";    Task = "datahealth";    Time = "08:18"; Hours = 1;  Desc = "盘前数据/任务/报告体检（08:15 盘前稿前）" },
  @{ Name = "HKRadar-OpenPWA-Pre";   Task = "openPWA";       Time = "08:20"; Hours = 1;  Desc = "盘前自动打开 PWA（08:20–09:00 盘前分析）" },
  @{ Name = "HKRadar-FocusPremarket"; Task = "focuspremarket"; Time = "08:15"; Hours = 1; Desc = "CPO/300308 盘前基础稿（08:15；08:25 前助手交付结论）" },
  @{ Name = "HKRadar-Intraday";      Task = "intraday";      Time = "09:20"; Hours = 7;  Desc = "盘中采集：竞价/盘口/资金流" },
  @{ Name = "HKRadar-TicksAuto";     Task = "ticks";         Time = "09:20"; Hours = 7;  Desc = "全自选自动分笔监控（腾讯3秒分笔；不依赖东财页面）" },
@{ Name = "HKRadar-OpenPWA";       Task = "openPWA";       Time = "09:25"; Hours = 1;  Desc = "自动打开 PWA 页面（观察记录）" },
  @{ Name = "HKRadar-FocusAuction";  Task = "focusauction";  Time = "09:26"; Hours = 1;  Desc = "CPO/300308 09:25 竞价确认（读 auction 记录）" },
@{ Name = "HKRadar-FocusOpen";     Task = "focusopen";     Time = "09:35"; Hours = 1;  Desc = "CPO/300308 09:35 开盘快照（盘前/竞价→开盘5分钟验证）" },
@{ Name = "HKRadar-ShadowLive";    Task = "shadowlive";    Time = "10:06"; Hours = 1;  Desc = "影子规则实时观察：10:05 二次冲高失败（不弹窗、不改规则）" },
@{ Name = "HKRadar-LevelWatch";     Task = "levelwatch";    Time = "09:25"; Hours = 6;  Desc = "300308 3秒关键位守护（386.75/381.47/375.65/365/393/400；只提醒不下单）" },
  @{ Name = "HKRadar-FocusMidday";   Task = "focusmidday";   Time = "11:35"; Hours = 1;  Desc = "CPO/300308 午间自动快照（3秒分笔+资金流）" },
  @{ Name = "HKRadar-OpenPWA-Pool";  Task = "openPWA";       Time = "14:45"; Hours = 1;  Desc = "自动打开 PWA 页面（14:35–15:05 观察池生成；收盘后补生成）" },
  @{ Name = "HKRadar-Announcements"; Task = "announcements"; Time = "18:30"; Hours = 1;  Desc = "公告采集：观察名单最近3天公告（巨潮公开接口）" },
@{ Name = "HKRadar-L2Daily";       Task = "l2";            Time = "15:05"; Hours = 1;  Desc = "L2 归档/解析/特征/日报" },
@{ Name = "HKRadar-CloseFlash";     Task = "closeflash";    Time = "15:00"; Hours = 1;  Desc = "300308 15:00 收盘快报（写 close_YYYYMMDD.md；15:02 前主动汇报）" },
@{ Name = "HKRadar-L2Watch";       Task = "l2watch";       Time = "09:15"; Hours = 6;  Desc = "300308 L2 实时缓存守护：每15秒复制，防临时缓存消失" },
@{ Name = "HKRadar-FocusReview";   Task = "focusreview";   Time = "15:12"; Hours = 1;  Desc = "CPO/300308 每日自动复盘（15:05 L2后 15:12 出日结，15:15 汇报读取）" },
@{ Name = "HKRadar-HistoryDaily";  Task = "history";       Time = "19:00"; Hours = 1;  Desc = "历史/收盘采集（19:00 后龙虎榜已发布；涨停/炸板/资金流）" }
)

function Remove-TaskByName($name) {
  $t = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
  if ($t) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host "已删除任务: $name"
  }
}

if ($Uninstall) {
  foreach ($t in $tasks) { Remove-TaskByName $t.Name }
Remove-TaskByName "HKRadar-Weekly"
Remove-TaskByName "HKRadar-FocusWeekly"
Remove-TaskByName "HKRadar-WatchlistWatcher"
  Write-Host "全部 HKRadar 任务已删除。"
  exit 0
}

if (-not (Test-Path $Wrapper)) { throw "缺少脚本: $Wrapper" }

$principal = New-ScheduledTaskPrincipal -UserId ("{0}\{1}" -f $env:USERDOMAIN, $env:USERNAME) -LogonType Interactive -RunLevel Limited

foreach ($t in $tasks) {
  $action = New-ScheduledTaskAction -Execute $Pwsh -Argument ("-NoProfile -ExecutionPolicy Bypass -File `"{0}`" -Task {1}" -f $Wrapper, $t.Task) -WorkingDirectory $Base
  $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $t.Time
  $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours $t.Hours) -MultipleInstances IgnoreNew
  Register-ScheduledTask -TaskName $t.Name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description $t.Desc -Force | Out-Null
  Write-Host ("已创建 {0} 工作日 {1}：{2}" -f $t.Name, $t.Time, $t.Desc)
}

# 每周任务：周五 19:10 补 7 天龙虎榜 + 备份（避开龙虎榜发布前）
$actionW = New-ScheduledTaskAction -Execute $Pwsh -Argument ("-NoProfile -ExecutionPolicy Bypass -File `"{0}`" -Task weekly" -f $Wrapper) -WorkingDirectory $Base
$triggerW = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Friday -At "19:10"
$settingsW = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "HKRadar-Weekly" -Action $actionW -Trigger $triggerW -Settings $settingsW -Principal $principal -Description "每周五：补 7 天龙虎榜 + 备份 forward_data" -Force | Out-Null

$actionFW = New-ScheduledTaskAction -Execute $Pwsh -Argument ("-NoProfile -ExecutionPolicy Bypass -File `"{0}`" -Task focusweekly" -f $Wrapper) -WorkingDirectory $Base
$triggerFW = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Friday -At "15:30"
$settingsFW = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "HKRadar-FocusWeekly" -Action $actionFW -Trigger $triggerFW -Settings $settingsFW -Principal $principal -Description "每周五：CPO/300308 周报复盘（3秒分笔+资金流）" -Force | Out-Null
Write-Host "已创建 HKRadar-Weekly 每周五 19:10（7 天龙虎榜 + 备份）"

# 常驻任务：登录时启动 PWA 自选导出监控，点“同步公告”后立即采集。
# 用 pythonw 隐藏控制台；脚本自身写 research\forward_data\logs\watch_announcements.log。
if (-not (Test-Path $Pythonw)) { throw "缺少 pythonw.exe: $Pythonw" }
$watcherScript = Join-Path $Base "research\watch_announcement_exports.py"
$actionWatch = New-ScheduledTaskAction -Execute $Pythonw `
  -Argument ("`"{0}`" --downloads `"{1}`"" -f $watcherScript, $Downloads) -WorkingDirectory $Base
$triggerWatch = New-ScheduledTaskTrigger -AtLogOn -User $principal.UserId
$settingsWatch = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
  -ExecutionTimeLimit (New-TimeSpan -Days 3650) `
  -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$oldWatch = Get-ScheduledTask -TaskName "HKRadar-WatchlistWatcher" -ErrorAction SilentlyContinue
if ($oldWatch -and $oldWatch.State -eq "Running") {
  Stop-ScheduledTask -TaskName "HKRadar-WatchlistWatcher" -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 1
}
Register-ScheduledTask -TaskName "HKRadar-WatchlistWatcher" -Action $actionWatch `
  -Trigger $triggerWatch -Settings $settingsWatch -Principal $principal `
  -Description "登录时启动：监控 PWA 自选导出，点同步公告后立即采集" -Force | Out-Null
Start-ScheduledTask -TaskName "HKRadar-WatchlistWatcher"
Write-Host "已创建并启动 HKRadar-WatchlistWatcher（点同步公告后立即采集）"

Write-Host "`n完成。验证：Get-ScheduledTask -TaskName 'HKRadar-*' | Format-Table TaskName,State"
