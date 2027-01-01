# Make web copies in an ignored folder, without audio, subtitles or source metadata.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$ffmpeg = if ($env:FFMPEG) { $env:FFMPEG } else { 'ffmpeg' }
$dest = Join-Path $root '.scene-inspection/store-samples'
New-Item -ItemType Directory -Path $dest -Force | Out-Null
foreach ($id in 1..5) {
    $source = Join-Path $root "video/CAM $id.mp4"
    $web = Join-Path $dest "cam-$id.mp4"
    if (!(Test-Path $web)) {
        & $ffmpeg -nostdin -loglevel error -n -i $source -map 0:v:0 -an -map_metadata -1 -map_chapters -1 -vf 'fps=15,scale=960:540' -c:v libx264 -preset veryfast -crf 27 -maxrate 750k -bufsize 1500k -pix_fmt yuv420p -threads 5 -movflags +faststart "$dest/part-$id.mp4"
        if ($LASTEXITCODE) { throw "Encoding failed for camera $id" }
        Move-Item -LiteralPath "$dest/part-$id.mp4" -Destination $web
    }
    if (!(Test-Path "$dest/cam-$id.jpg")) {
        & $ffmpeg -nostdin -loglevel error -n -i $web -frames:v 1 -q:v 3 "$dest/cam-$id.jpg"
        if ($LASTEXITCODE) { throw "Poster failed for camera $id" }
    }
    Get-Item $web | Select-Object Name,Length
}
