param([switch]$IncludeStoreVideos)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$stage = Join-Path ([IO.Path]::GetTempPath()) ("storeiq-" + [guid]::NewGuid().ToString("N").Substring(0,8))
New-Item -ItemType Directory -Path "$stage/api","$stage/backend/routes" | Out-Null
Copy-Item "$PSScriptRoot/index.py" "$stage/api/"
Copy-Item "$PSScriptRoot/vercel.json","$root/store_db.py","$root/api/requirements.txt" $stage
Copy-Item "$root/api/main.py","$root/api/database.py" "$stage/backend/"
Copy-Item "$root/api/routes/*.py" "$stage/backend/routes/"
New-Item -ItemType Directory -Path "$stage/backend/observations" | Out-Null
foreach ($clip in "gallery","crossing") {
    $file = "$PSScriptRoot/observations/$clip.json"
    $data = Get-Content $file -Raw | ConvertFrom-Json
    $hash = (Get-FileHash "$root/frontend/public/samples/$clip.mp4").Hash
    if ($hash -ne $data.sha256) { throw "Mismatched sample $clip" }
    Copy-Item $file "$stage/backend/observations/"
}
Push-Location "$root/frontend"
$previous = $env:VITE_API_URL
$previousSamples = $env:VITE_PUBLIC_SAMPLES
$previousStore = $env:VITE_STORE_VIDEOS
try {
    $env:VITE_STORE_VIDEOS = if ($IncludeStoreVideos) { "true" } else { "false" }
    $env:VITE_PUBLIC_SAMPLES = "true"
    $env:VITE_API_URL = "/api"
    npm.cmd run build -- --outDir "$stage/public" | Out-Host
    if ($LASTEXITCODE) { throw "React build failed" }
    if ($IncludeStoreVideos) {
        & "$PSScriptRoot/browser-runtime.ps1"
        $dest = New-Item -ItemType Directory "$stage/public/store"
        foreach ($n in 1..5) {
            $file = "$root/.scene-inspection/store-samples/cam-$n"
            $sample = Get-Content "$file.json" -Raw | ConvertFrom-Json
            if ($sample.sha256 -ne (Get-FileHash "$file.mp4").Hash -or
                $sample.clip -ne "cam-$n" -or $sample.frames.Count -ne [Math]::Ceiling($sample.duration * $sample.fps - 0.00001)) {
                throw "Stale or incomplete tracking data for camera $n"
            }
            foreach ($ext in "mp4","jpg","json") {
                Copy-Item -LiteralPath "$root/.scene-inspection/store-samples/cam-$n.$ext" -Destination $dest
            }
        }
    }
} finally {
    $env:VITE_STORE_VIDEOS = $previousStore
    $env:VITE_API_URL = $previous
    $env:VITE_PUBLIC_SAMPLES = $previousSamples
    Pop-Location
}
Write-Output $stage
