# The practice voice and ear of a Windows PC, for the live talk where neither his own voice nor Kokoro and faster-whisper are installed (the laptop).
# It uses only what Windows brings along (System.Speech, signed by Microsoft, nothing leaves the PC, nothing is written to a disk). One JSON line in, one out:
#
#     {"speak": "three x plus five", "voice": "Microsoft David Desktop", "rate": 0}   ->  {"wav": base64, "seconds": 1.2}
#     {"voices": true}                                                               ->  {"voices": [{"name": "Microsoft David Desktop", "culture": "en-US"}]}
#     {"hear": base64 of 16 bit, 16,000 a second, one channel}                       ->  {"text": "what does three x mean", "sure": 0.64}
#
# Practice only: these are not his voice and not the ear of the rented GPU. Only plain letters in this file, because old PowerShell reads others wrongly.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$ear = $null

function Speak($m) {
    $name = [string]$m.voice
    if ($name -and $voice.Voice.Name -ne $name) { $voice.SelectVoice($name) }
    $voice.Rate = [int]$m.rate
    $out = New-Object System.IO.MemoryStream
    $voice.SetOutputToWaveStream($out)
    $voice.Speak([string]$m.speak)
    $voice.SetOutputToNull()
    $bytes = $out.ToArray()
    return @{ wav = [Convert]::ToBase64String($bytes); seconds = [math]::Round(($bytes.Length - 44) / 32000.0, 3) }
}

function Hear($m) {
    if ($null -eq $script:ear) {
        $script:ear = New-Object System.Speech.Recognition.SpeechRecognitionEngine(New-Object System.Globalization.CultureInfo("en-US"))
        $script:ear.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
        $script:ear.InitialSilenceTimeout = [TimeSpan]::FromSeconds(2)
        $script:ear.EndSilenceTimeout = [TimeSpan]::FromSeconds(0.4)
    }
    $sound = [Convert]::FromBase64String([string]$m.hear)
    $script:ear.SetInputToAudioStream((New-Object System.IO.MemoryStream(, $sound)), $format)
    $words = @(); $sure = @()
    for ($i = 0; $i -lt 8; $i++) {
        try { $r = $script:ear.Recognize() } catch { break }  # the end of the sound takes the input away
        if ($null -eq $r) { break }
        $words += $r.Text; $sure += $r.Confidence
    }
    try { $script:ear.SetInputToNull() } catch { }
    $mean = 0.0
    if ($sure.Count) { $mean = ($sure | Measure-Object -Average).Average }
    return @{ text = ($words -join " "); sure = [math]::Round($mean, 3) }
}

[void](Speak @{ speak = "Hello."; rate = 0 })
Write-Output "ready"
while ($null -ne ($line = [Console]::In.ReadLine())) {
    try {
        $m = $line | ConvertFrom-Json
        if ($m.voices) {
            $out = @{ voices = @($voice.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { @{ name = $_.VoiceInfo.Name; culture = $_.VoiceInfo.Culture.Name } }) }
        } elseif ($m.speak) { $out = Speak $m } elseif ($null -ne $m.hear) { $out = Hear $m } else { $out = @{ problem = "unknown" } }
    } catch {
        $out = @{ problem = $_.Exception.GetType().Name + ": " + $_.Exception.Message }
    }
    Write-Output ($out | ConvertTo-Json -Compress -Depth 4)
}
