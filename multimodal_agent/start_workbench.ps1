# 多模态客服智能体工作台 - 一键启动
# 用法: .\start_workbench.ps1

$ErrorActionPreference = "Stop"
$env:HF_HUB_OFFLINE = "1"
$projectRoot = "E:\com\multimodal_agent"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  多模态客服智能体工作台" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 启动后端 API
Write-Host "[1/2] 启动后端 API (127.0.0.1:8000) ..." -ForegroundColor Yellow

$apiProcess = Start-Process `
    -FilePath "$projectRoot\.venv39\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $projectRoot `
    -PassThru

Write-Host "      后端 PID: $($apiProcess.Id)" -ForegroundColor Gray

# 等待 API 就绪
Write-Host "      等待 API 就绪 ..." -ForegroundColor Gray
$ready = $false
for ($i = 0; $i -lt 15; $i++) {
    Start-Sleep -Seconds 1
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2 -ErrorAction SilentlyContinue
        if ($r.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {}
}

if ($ready) {
    Write-Host "      API 就绪 ✓" -ForegroundColor Green
} else {
    Write-Host "      API 可能仍在加载（首次较慢），请关注 API 窗口" -ForegroundColor DarkYellow
}

# 启动前端
Write-Host "[2/2] 启动前端开发服务器 ..." -ForegroundColor Yellow
Set-Location "$projectRoot\web"

$viteCmd = Join-Path $projectRoot "web\node_modules\.bin\vite.cmd"
if (-not (Test-Path "$projectRoot\web\index.html")) {
    throw "找不到前端入口: $projectRoot\web\index.html"
}
if (-not (Test-Path $viteCmd)) {
    throw "找不到本地 Vite: $viteCmd。请先进入 web 目录执行 npm install。"
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  前端就绪后请打开浏览器访问:" -ForegroundColor White
Write-Host "  http://127.0.0.1:5173" -ForegroundColor White
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

& $viteCmd --host 127.0.0.1 --port 5173

# 清理
Write-Host ""
Write-Host "正在停止后端 API ..." -ForegroundColor Yellow
if (-not $apiProcess.HasExited) {
    Stop-Process -Id $apiProcess.Id -Force
}
Write-Host "工作台已关闭。" -ForegroundColor Cyan
