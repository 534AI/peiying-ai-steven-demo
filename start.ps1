# Steven 平台一键启动（前后端独立进程，关闭本窗口也不影响服务）
# 用法：PowerShell 中执行  .\start.ps1
$root = Split-Path -Parent $MyInvocation.MyCommand.Definition
$py   = "C:/Users/王生/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
if (-not (Test-Path $py)) { $py = "python" }

# 以独立进程启动 launch.py（服务跟着一起脱离父窗口，跨回合/关窗均存活）
Start-Process -FilePath $py -ArgumentList "$root/launch.py" -WorkingDirectory $root
Write-Output "已启动 Steven 平台（后台独立运行，不会因关闭窗口而掉线）。"
Write-Output "访问地址： http://localhost:3100   （演示账号 steven / steven123）"
