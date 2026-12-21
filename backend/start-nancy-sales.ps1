param([switch]$Rehearsal, [switch]$NoPrewarm, [switch]$VideoRehearsal)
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
if($Rehearsal) {
  & $py -m uav_backend.server --env-file '.nancy-pilot-no-env' --llm sales-pilot-local
} else {
  & $py -m uav_backend.server --env-file '.env.sales-local' --llm groq-sales-local
}
exit $LASTEXITCODE
