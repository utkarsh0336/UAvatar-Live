param([switch]$Rehearsal, [switch]$NoPrewarm, [switch]$VideoRehearsal, [switch]$NoLocalRouter, [switch]$CpuSpeech)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:SALES_NANCY='1'
$env:DEPLOY_MODE='local'
$env:BACKEND_HOST='127.0.0.1'
$env:BACKEND_PORT='8787'
$env:WHISPER_DEVICE='cpu'
$env:WHISPER_CPU_THREADS='4'
$env:KOKORO_CPU_THREADS='4'
$env:LIVE_GPU='none'
$env:LIVE_AVATAR=if($VideoRehearsal){'local-fixture'}else{'none'}
$env:LIVE_SPEECH_PORT='0'
$env:VIDEO_RENDERER='none'
$env:SALES_PILOT_PREWARM=if($NoPrewarm) {'0'} else {'1'}
$env:GROQ_BASE_URL='https://api.groq.com/openai/v1'
# Read these only from the machine-private env file; don't carry keys/approvals from another project.
Remove-Item Env:GROQ_API_KEY,Env:GROQ_FREE_PLAN_CONFIRMED -ErrorAction SilentlyContinue
$env:WHISPER_MODEL_DIR=Join-Path $HOME '.cache\uavatar-live\models\whisper\base.en'
$env:KOKORO_MODEL=Join-Path $HOME '.cache\uavatar-live\models\kokoro\kokoro-v1.0.onnx'
$env:KOKORO_VOICES=Join-Path $HOME '.cache\uavatar-live\models\kokoro\voices-v1.0.bin'
$pilotPortrait=Join-Path $env:LOCALAPPDATA 'UAvatarLivePhase2/media/nancy-pilot-portrait.png'
if(Test-Path -LiteralPath $pilotPortrait -PathType Leaf){$env:PRESENTER_IMAGE=$pilotPortrait}
$env:SALES_REFERENCE_INDEX=Join-Path $env:LOCALAPPDATA 'UAvatarLivePhase2/sales-kb-pdf.sqlite'
$env:SALES_FULL_REFERENCE_INDEX=Join-Path $env:LOCALAPPDATA 'UAvatarLivePhase2/sales-kb-full.sqlite'
$py=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if(-not (Test-Path -LiteralPath $py)) { $py=(Get-Command python -ErrorAction Stop).Source }
# Speech on this PC's GPU: Whisper 549 -> 90 ms, Kokoro 0.66-2.2 s -> 0.16-0.41 s (2026-12-22). CPU if CUDA fails.
$speechGpu=Join-Path $env:LOCALAPPDATA 'UAvatarLivePhase2\speech-gpu'
if(-not $CpuSpeech -and (Test-Path -LiteralPath (Join-Path $speechGpu 'onnxruntime'))) {
  $env:WHISPER_DEVICE='cuda'
  $env:WHISPER_COMPUTE_TYPE='float16'
  $env:KOKORO_DEVICE='cuda'
  $env:PYTHONPATH=if($env:PYTHONPATH){"$speechGpu;$env:PYTHONPATH"}else{$speechGpu}
}
# Local router: Qwen3.5-0.8B fine-tuned on this PC (~0.1 s a turn, no Groq request). Unsure (<0.9) or down -> Groq router.
$routerDir=Join-Path $env:LOCALAPPDATA 'UAvatarLivePhase2\router-ft'
$routerPy=Join-Path $routerDir 'venv\Scripts\python.exe'
$router=$null
if(-not $Rehearsal -and -not $NoLocalRouter -and (Test-Path -LiteralPath $routerPy) -and (Test-Path -LiteralPath (Join-Path $routerDir 'out-cls\head.pt'))) {
  $env:SALES_ROUTER_PROVIDER='local'
  $env:SALES_ROUTER_URL='http://127.0.0.1:11500'
  $env:ROUTER_MIN_CONF='0.9'
  $env:USE_HUB_KERNELS='NO'
  $script=Join-Path $PSScriptRoot '..\benchmark\local_llm\router_cls.py'
  try {
    $router=Start-Process -FilePath $routerPy -ArgumentList @($script,'serve',(Join-Path $routerDir 'base-0.8b'),(Join-Path $routerDir 'out-cls'),'11500') -WindowStyle Hidden -PassThru
  } catch { Write-Warning "local router not started; using the Groq router: $_" }
} else {
  $env:SALES_ROUTER_PROVIDER='groq'
}
try {
  if($Rehearsal) {
    & $py -m uav_backend.server --env-file '.nancy-pilot-no-env' --llm sales-pilot-local
  } else {
    & $py -m uav_backend.server --env-file '.env.sales-local' --llm groq-sales-local
  }
} finally {
  if($router) { Stop-Process -Id $router.Id -Force -ErrorAction SilentlyContinue }
}
exit $LASTEXITCODE
