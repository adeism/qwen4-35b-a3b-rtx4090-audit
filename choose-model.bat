@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Local Model Selector - RTX 4090
set "REPO=D:\Github\qwen4-35b-a3b-rtx4090-audit"
set "PY=%LOCALAPPDATA%\Strata\components\control\0.1.89\python\python.exe"
set "PYW=%LOCALAPPDATA%\Strata\components\control\0.1.89\python\pythonw.exe"
set "SWLOG=%REPO%\scripts\switch_log.py"
if exist "%PYW%" if exist "%REPO%\scripts\perf_logger.py" start "" "%PYW%" "%REPO%\scripts\perf_logger.py"
set "NONINTERACTIVE="
set "TARGET=%~1"
if defined TARGET goto :dispatch

:menu
cls
echo ============================================================
echo  Local Model Selector - RTX 4090 24 GB (one model at a time)
echo ============================================================
echo.
echo  QWEN4-35B-A3B - Strata :18099  (engine 0.1.89)
echo    1) Swift IQ3_S + MTP, 262K           [qwen4-swift-iq3s-262k]
echo    2) Swift IQ3_S + MTP, 524K           [qwen4-swift-iq3s-524k]
echo    3) UD-IQ4_XS + DFlash2, 262K         [qwen4-iq4xs-262k]
echo    4) GSQ-RCO-Q4_K_S + DFlash2, 262K   [qwen4-gsq4ks-262k]
echo    5) UD-Q4_K_XL + DFlash2, 262K       [qwen4-q4kxl-262k]
echo   21) FASTEST 64K: IQ4_XS + DFlash2    [qwen4-fast-64k]
echo   22) FASTEST 128K: IQ4_XS + DFlash2   [qwen4-fast-128k]
echo.
echo  BASALT-RTX40 :18098
echo    6) Basalt v0.3.12 RadixArk NVFP4 262K [basalt-qwen4/qwen4-basalt-*]
echo.
echo  MUSE GLIMMER 1.5 30B - llama.cpp :18097
echo    7) chat-fast (Q4_K_XL 32K)           [strata-muse/muse-q4kxl-32k]
echo    8) coding-fast (Q4_K_XL 32K DFlash)  [strata-muse/muse-q4kxl-32k]
echo    9) quality-q5 (Q5_K_XL 32K)          [strata-muse/muse-q5kxl-32k]
echo   10) long-context-q4 (Q4_K_XL 262K)    [strata-muse/muse-q4kxl-262k]
echo   11) long-context-q5 (Q5_K_XL 131K)    [strata-muse/muse-q5kxl-131k]
echo   12) q5-dflash-experimental (Q5 32K)   [strata-muse/muse-q5kxl-32k]
echo.
echo  MUSE GLIMMER 1.5 30B - Strata 0.2.44 :18097
echo   24) Strata chat Q4_K_XL 262K CPU vision   [strata-muse/muse-strata-q4kxl-262k]
echo   25) Strata vision Q4_K_XL 262K GPU vision [strata-muse/muse-strata-q4kxl-vision-262k]
echo   26) Strata fast Q4_K_XL 64K GPU vision    [strata-muse/muse-strata-q4kxl-64k]
echo   27) Strata GSQ-RCO IQ3_S 262K GPU vision [strata-muse/muse-strata-gsq-iq3s-262k]
echo.
echo  NEMOCHONK / MISTRAL 5 NANO 95B :18096
echo   13) NemoChonk Compact 128K + DMTP-5   [strata-nemochonk/nemochonk-compact-128k]
echo   14) NemoChonk Compact 256K (MTP off)  [strata-nemochonk/nemochonk-compact-256k]
echo   15) NemoChonk Compact 256K + DMTP-5   [strata-nemochonk/nemochonk-compact-256k-mtp]
echo   16) NemoChonk llama.cpp UD-Q8_K_XL 32K [llamacpp-nemochonk/nemochonk-q8kxl-32k]
echo   17) Loyal 6GB (llama.cpp, 262K)       [llamacpp-loyal/loyal-6gb]
echo   23) NemoChonk GSQ-RCO IQ3_S 256K + DMTP-5 [strata-nemochonk/nemochonk-gsq-rco-iq3s-256k]
echo.
echo  UTILITY
echo   18) Status (ports, VRAM, serving models)
echo   19) Stop all local model servers
echo   20) Show OpenCode model mapping
echo    0) Exit
echo.
echo  Logs: logs\model-switch.log  ^|  logs\model-perf-1s-YYYYMMDD.csv (per second)
echo.
set "CHOICE="
set /p "CHOICE=Select option [0-27]: "
if not defined CHOICE goto :menu
set "TARGET=%CHOICE%"
goto :dispatch

:dispatch
set "CHOICE=%TARGET%"
if defined TARGET if "%~1" NEQ "" set "NONINTERACTIVE=1"
if "%CHOICE%"=="0" exit /b 0
set "NEEDS_LOCK=1"
if "%CHOICE%"=="18" set "NEEDS_LOCK="
if "%CHOICE%"=="20" set "NEEDS_LOCK="
if not defined NEEDS_LOCK goto :lock_ok
call :AcquireSwitchLock
if errorlevel 1 (
  set "RC=1"
  goto :after_action
)
:lock_ok
if not defined LOCAL_MODEL_SWITCH_SOURCE if exist "%PY%" if exist "%SWLOG%" "%PY%" "%SWLOG%" begin --source bat --option %CHOICE% >nul 2>&1
if "%CHOICE%"=="1" goto :opt1
if "%CHOICE%"=="2" goto :opt2
if "%CHOICE%"=="3" goto :opt3
if "%CHOICE%"=="4" goto :opt4
if "%CHOICE%"=="5" goto :opt5
if "%CHOICE%"=="6" goto :opt6
if "%CHOICE%"=="7" goto :opt7
if "%CHOICE%"=="8" goto :opt8
if "%CHOICE%"=="9" goto :opt9
if "%CHOICE%"=="10" goto :opt10
if "%CHOICE%"=="11" goto :opt11
if "%CHOICE%"=="12" goto :opt12
if "%CHOICE%"=="13" goto :opt13
if "%CHOICE%"=="14" goto :opt14
if "%CHOICE%"=="15" goto :opt15
if "%CHOICE%"=="16" goto :opt16
if "%CHOICE%"=="17" goto :opt17
if "%CHOICE%"=="18" goto :opt18
if "%CHOICE%"=="19" goto :opt19
if "%CHOICE%"=="20" goto :opt20
if "%CHOICE%"=="21" goto :opt21
if "%CHOICE%"=="22" goto :opt22
if "%CHOICE%"=="23" goto :opt23
if "%CHOICE%"=="24" goto :opt24
if "%CHOICE%"=="25" goto :opt25
if "%CHOICE%"=="26" goto :opt26
if "%CHOICE%"=="27" goto :opt27
echo Invalid option: %CHOICE%
set "RC=2"
goto :after_action

:opt1
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO%\scripts\swift\start_strata_swift.ps1" -Label swift-mtp-262k -MaxContext 262144 -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-qwen4/qwen4-swift-iq3s-262k  (variant #high default, #off quick)
goto :after_action

:opt2
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO%\scripts\swift\start_strata_swift.ps1" -Label swift-mtp-524k -MaxContext 524288 -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-qwen4/qwen4-swift-iq3s-524k
goto :after_action

:opt3
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO%\scripts\swift\start_strata_dflash2.ps1" -Label strata-dflash2-262k -MaxContext 262144 -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-qwen4/qwen4-iq4xs-262k  (use variant #off for speed)
goto :after_action

:opt4
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO%\scripts\swift\start_strata_dflash2.ps1" -BaseConfig "%REPO%\logs\configs\base-gsq4ks-0.1.89.json" -Label strata-gsq4ks-262k -MaxContext 262144 -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-qwen4/qwen4-gsq4ks-262k  (variant #high default, #off throughput)
goto :after_action

:opt5
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO%\scripts\swift\start_strata_dflash2.ps1" -BaseConfig "%REPO%\logs\configs\base-q4kxl-0.1.89.json" -Label strata-q4kxl-262k -MaxContext 262144 -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-qwen4/qwen4-q4kxl-262k
goto :after_action

:opt6
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $eng=Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Strata\components\shapes\q4_lite\engine') -Directory | Where-Object { $_.Name -match 'cuda13' } | Sort-Object Name -Descending | Select-Object -First 1; $env:PATH=$eng.FullName + ';C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib;' + $env:PATH; $exe='D:\basalt-rtx40\v0.3.12\basalt-rtx40-v0.3.12-windows-x64\bin\basalt.exe'; $pack='D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt'; $bargs=@('serve',$pack,'--python','D:\basalt-rtx40\venv\Scripts\python.exe','--port','18098','--host','127.0.0.1','--max-context','262144','--kv','int8','--ple-io','ram','--vision','dynamic','--max-running','1','--spec','8','--reasoning-effort','high','--reasoning-budget-tokens','8192','--resident-experts'); $p=Start-Process -FilePath $exe -ArgumentList $bargs -WindowStyle Hidden -RedirectStandardOutput 'D:\basalt-rtx40\basalt-menu.log' -RedirectStandardError 'D:\basalt-rtx40\basalt-menu.err' -PassThru; $ok=$false; for($i=0;$i -lt 120;$i++){ Start-Sleep -Seconds 2; try { Invoke-RestMethod 'http://127.0.0.1:18098/health' -TimeoutSec 3 | Out-Null; $ok=$true; break } catch {} }; if($ok){ for($j=0;$j -lt 120;$j++){ $u=[int](nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1); if($u -ge 15000){ break }; Start-Sleep -Seconds 2 } }; if(-not $ok){ Write-Host 'Basalt failed to become healthy (see D:\basalt-rtx40\basalt-menu.log/.err)'; exit 1 }; Write-Host 'Basalt v0.3.12 READY on http://127.0.0.1:18098/v1'"
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: basalt-qwen4/qwen4-basalt-coding or basalt-qwen4/qwen4-basalt-fast
goto :after_action

:opt7
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_glimmer.ps1" -Preset chat-fast -Run
set "RC=%ERRORLEVEL%"
goto :after_action

:opt8
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_glimmer.ps1" -Preset coding-fast -Run
set "RC=%ERRORLEVEL%"
goto :after_action

:opt9
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_glimmer.ps1" -Preset quality-q5 -Run
set "RC=%ERRORLEVEL%"
goto :after_action

:opt10
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_glimmer.ps1" -Preset long-context-q4 -Run
set "RC=%ERRORLEVEL%"
goto :after_action

:opt11
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_glimmer.ps1" -Preset long-context-q5 -Run
set "RC=%ERRORLEVEL%"
goto :after_action

:opt12
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_glimmer.ps1" -Preset q5-dflash-experimental -Run
set "RC=%ERRORLEVEL%"
goto :after_action

:opt13
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\mistral-5-nano-nemochonk-95b-rtx4090-audit\nemochonk.ps1" 128k
set "RC=%ERRORLEVEL%"
goto :after_action

:opt14
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\mistral-5-nano-nemochonk-95b-rtx4090-audit\nemochonk.ps1" 256k
set "RC=%ERRORLEVEL%"
goto :after_action

:opt15
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\mistral-5-nano-nemochonk-95b-rtx4090-audit\nemochonk.ps1" 256k-mtp
set "RC=%ERRORLEVEL%"
goto :after_action

:opt16
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\mistral-5-nano-nemochonk-95b-rtx4090-audit\nemochonk.ps1" q8
set "RC=%ERRORLEVEL%"
goto :after_action

:opt17
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\loyal-6gb-rtx4090-audit\scripts\start_loyal.ps1" -Run
set "RC=%ERRORLEVEL%"
goto :after_action

:opt21
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO%\scripts\swift\start_strata_dflash2.ps1" -BaseConfig "%REPO%\logs\configs\base-fast-64k-0.1.89.json" -Label strata-fast-64k -MaxContext 65536 -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-qwen4/qwen4-fast-64k  (IQ4_XS + DFlash2, 64K ctx, vision)
goto :after_action

:opt22
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO%\scripts\swift\start_strata_dflash2.ps1" -BaseConfig "%REPO%\logs\configs\base-fast-128k-0.1.89.json" -Label strata-fast-128k -MaxContext 131072 -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-qwen4/qwen4-fast-128k  (IQ4_XS + DFlash2, 128K ctx, vision)
goto :after_action

:opt23
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\mistral-5-nano-nemochonk-95b-rtx4090-audit\nemochonk.ps1" gsq
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-nemochonk/nemochonk-gsq-rco-iq3s-256k  (GSQ-RCO-IQ3_S, 256K, MTP on, reserve 4.0)
goto :after_action

:opt24
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_strata.ps1" -Preset strata-chat -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-muse/muse-strata-q4kxl-262k  (Muse Q4_K_XL Strata 262K, DFlash-2, CPU vision)
goto :after_action

:opt25
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_strata.ps1" -Preset strata-vision -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-muse/muse-strata-q4kxl-vision-262k  (Muse Q4_K_XL Strata 262K, DFlash-2, GPU vision)
goto :after_action

:opt26
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_strata.ps1" -Preset strata-fast -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-muse/muse-strata-q4kxl-64k  (Muse Q4_K_XL Strata 64K, DFlash-2, GPU vision)
goto :after_action

:opt27
call :StopAll
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\Github\muse-glimmer-1.5-30b-rtx4090-audit\scripts\start_muse_strata.ps1" -Preset strata-gsq -Run
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" echo OpenCode model: strata-muse/muse-strata-gsq-iq3s-262k  (Muse GSQ-RCO IQ3_S Strata 262K, DFlash-2, GPU vision)
goto :after_action

:opt18
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='SilentlyContinue'; $ports=@(18096,18097,18098,18099); foreach($p in $ports){ $c=Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue | Select-Object -First 1; if($c){ $pr=Get-CimInstance Win32_Process -Filter ('ProcessId=' + $c.OwningProcess); Write-Host ('Port ' + $p + ' : LISTEN pid=' + $c.OwningProcess + ' ' + $pr.Name) } else { Write-Host ('Port ' + $p + ' : free') } }; $v=(nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader); Write-Host ('GPU VRAM used,free: ' + $v); foreach($p in $ports){ try { $r=Invoke-RestMethod ('http://127.0.0.1:' + $p + '/v1/models') -Headers @{Authorization='Bearer local'} -TimeoutSec 2; Write-Host ('Port ' + $p + ' model: ' + (($r.data | ForEach-Object { $_.id }) -join ', ')) } catch {} }; exit 0"
set "RC=%ERRORLEVEL%"
echo.
echo --- model-switch.log (last 4) ---
if exist "%REPO%\logs\model-switch.log" powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Content '%REPO%\logs\model-switch.log' -Tail 4"
echo --- perf CSV latest (last 3) ---
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f=Get-ChildItem '%REPO%\logs' -Filter 'model-perf-1s-*.csv' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; if($f){ Write-Host $f.FullName; Get-Content $f.FullName -Tail 3 } else { Write-Host 'no perf CSV yet' }"
goto :after_action

:opt19
call :StopAll
set "RC=0"
goto :after_action

:opt20
echo.
echo OpenCode model mapping (provider/model):
echo   strata-qwen4/qwen4-swift-iq3s-262k   = option 1  (daily; #high default, #off quick)
echo   strata-qwen4/qwen4-swift-iq3s-524k   = option 2  (long context 384K-512K)
echo   strata-qwen4/qwen4-iq4xs-262k        = option 3  (JSON/code bursts; #off)
echo   strata-qwen4/qwen4-gsq4ks-262k       = option 4  (quality-first; #high/#off)
echo   strata-qwen4/qwen4-q4kxl-262k        = option 5  (legacy Q4_K_XL)
echo   strata-qwen4/qwen4-fast-64k          = option 21 (fastest 64K; IQ4_XS + DFlash2)
echo   strata-qwen4/qwen4-fast-128k         = option 22 (fastest 128K; IQ4_XS + DFlash2)
echo   basalt-qwen4/qwen4-basalt-coding     = option 6  (or qwen4-basalt-fast)
echo   strata-muse/muse-q4kxl-32k           = options 7,8
echo   strata-muse/muse-q5kxl-32k           = options 9,12
echo   strata-muse/muse-q4kxl-262k          = option 10
echo   strata-muse/muse-q5kxl-131k          = option 11
echo   strata-muse/muse-strata-q4kxl-262k       = option 24 (Strata 262K CPU vision)
echo   strata-muse/muse-strata-q4kxl-vision-262k = option 25 (Strata 262K GPU vision)
echo   strata-muse/muse-strata-q4kxl-64k        = option 26 (Strata 64K GPU vision)
echo   strata-muse/muse-strata-gsq-iq3s-262k     = option 27 (Strata GSQ-RCO IQ3_S 262K GPU vision)
echo   strata-nemochonk/nemochonk-compact-128k    = option 13
echo   strata-nemochonk/nemochonk-compact-256k    = option 14
echo   strata-nemochonk/nemochonk-compact-256k-mtp = option 15
echo   llamacpp-nemochonk/nemochonk-q8kxl-32k = option 16
echo   llamacpp-loyal/loyal-6gb              = option 17
echo   strata-nemochonk/nemochonk-gsq-rco-iq3s-256k = option 23 (GSQ-RCO-IQ3_S, best quality, MTP on reserve 4.0)
echo.
set "RC=0"
goto :after_action

:AcquireSwitchLock
set "LOCKED_HERE="
if defined LOCAL_MODEL_SWITCH_LOCKED exit /b 0
if not exist "%PY%" exit /b 0
if not exist "%SWLOG%" exit /b 0
"%PY%" "%SWLOG%" lock --timeout 900 >nul 2>&1
if errorlevel 1 exit /b 1
set "LOCKED_HERE=1"
exit /b 0

:StopAll
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='SilentlyContinue'; $ports=@(18096,18097,18098,18099); $pids=@(); foreach($p in $ports){ $c=Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue; if($c){ $pids += $c.OwningProcess } }; $all=Get-CimInstance Win32_Process | Where-Object { ($pids -contains $_.ProcessId) -or ($_.Name -in @('strata.exe','strata-vision.exe','strata-nemochonk.exe','strata-glimmer.exe') -and $_.CommandLine -match 'qwen4|nemochonk|Muse-Glimmer') -or ($_.Name -eq 'llama-server.exe' -and $_.CommandLine -match 'muse|nemochonk|loyal') -or ($_.Name -eq 'basalt.exe' -and $_.CommandLine -match 'serve|RadixArk|Qwen4') -or ($_.Name -eq 'python.exe' -and (($_.CommandLine -match 'serve\\server\.py' -and $_.CommandLine -match '1809[6-9]') -or $_.CommandLine -match 'basalt' -or $_.CommandLine -match 'strata_control\.runtime')) }; foreach($pr in $all){ if($pr.ProcessId -ne $PID){ Stop-Process -Id $pr.ProcessId -Force -ErrorAction SilentlyContinue } }; for($i=0;$i -lt 60;$i++){ Start-Sleep -Milliseconds 500; $u=[int](nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1); $busy=Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in $ports }; if($u -lt 2000 -and -not $busy){ break } }; $u=[int](nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1); Write-Host ('Stopped local model servers. VRAM used: ' + $u + ' MiB')"
exit /b 0

:after_action
set "FINAL_RC=%RC%"
if not defined LOCAL_MODEL_SWITCH_SOURCE if exist "%PY%" if exist "%SWLOG%" "%PY%" "%SWLOG%" end --source bat --option %CHOICE% --exit-code %FINAL_RC% >nul 2>&1
if defined LOCKED_HERE if exist "%PY%" if exist "%SWLOG%" "%PY%" "%SWLOG%" unlock >nul 2>&1
set "LOCKED_HERE="
if not "%FINAL_RC%"=="0" echo Action failed with exit code %FINAL_RC%.
if defined NONINTERACTIVE exit /b %FINAL_RC%
echo.
pause
goto :menu
