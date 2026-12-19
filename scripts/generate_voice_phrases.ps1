param([string]$OutputDirectory = ".local/voice-phrases")

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$directory = (Resolve-Path $OutputDirectory).Path
$phrases = @{
    options = "Please tell me the delivery options and any refund."
    omit = "Please send the order without the starter."
    yesOmit = "Yes, I confirm sending the order without the starter."
    cancel = "Yes, please cancel the entire order. I confirm the full cancellation."
}
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
$speaker.Rate = -1
try {
    foreach ($phrase in $phrases.GetEnumerator()) {
        $speaker.SetOutputToWaveFile((Join-Path $directory "$($phrase.Key).wav"))
        $speaker.Speak($phrase.Value)
        $speaker.SetOutputToNull()
    }
} finally {
    $speaker.Dispose()
}
