param(
    [switch]$Silent
)

$coreCmdPaths = @(
    "C:\Program Files\CoreFTP\corecmd.exe",
    "C:\Program Files (x86)\CoreFTP\corecmd.exe"
)

$corecmd = $coreCmdPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $corecmd) {
    Write-Error "Core FTP corecmd.exe not found in Program Files or Program Files (x86)."
    exit 1
}

$args = @(
    "-OA",
    "-site", $env:RADIOTRON_FTP_SITE,
    "-u", "C:\Users\xbb\Whisper\web\*",
    "-p", "public_html/radiotron/"
)

if ($Silent) {
    $args = @("-s") + $args
}

& $corecmd @args
exit $LASTEXITCODE
