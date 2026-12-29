$ErrorActionPreference = 'Stop'
$env:PATH = 'C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib;' + $env:PATH
$model = 'D:\StrataModels\agent-venus-35ba3b\Agent-Venus-35BA3B-IQ4_XS.gguf'
$mmproj = 'D:\StrataModels\agent-venus-35ba3b\mmproj-Agent-Venus-35BA3B-f16.gguf'
$exe = 'D:\llama-b13806\llama-server.exe'
$logDir = 'D:\Github\qwen4-35b-a3b-rtx4090-audit\logs\venus'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$argsList = @(
    '-m', $model,
    '--mmproj', $mmproj,
    '--no-mmproj-offload',
    '--host', '127.0.0.1',
    '--port', '8080',
    '--alias', 'Agent-Venus-35BA3B-IQ4_XS',
    '-c', '32768',
    '-ngl', '99',
    '-t', '16',
    '--flash-attn', 'on',
    '--cache-type-k', 'q8_0',
    '--cache-type-v', 'q8_0',
    '--jinja',
    '--temp', '1.0',
    '--top-p', '0.95',
    '--top-k', '20',
    '--metrics',
    '--spec-type', 'draft-mtp',
    '--spec-draft-n-max', '2',
    '--load-mode', 'none',
    '--lazy-mode', 'off',
    '--fit', 'on',
    '--fit-target', '1024',
    '-ot', 'per_layer_token_embd=CPU'
)
$proc = Start-Process -FilePath $exe -ArgumentList $argsList -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput "$logDir\llama-server.out.log" `
    -RedirectStandardError "$logDir\llama-server.err.log"
Set-Content -Path "$logDir\llama-server.pid" -Value $proc.Id -Encoding ascii
Write-Host "Started llama-server PID $($proc.Id)"
