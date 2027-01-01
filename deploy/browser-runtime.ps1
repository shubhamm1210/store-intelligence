# Load the browser runtime only when the site is packaged with video analysis.
$ErrorActionPreference = 'Stop'
$assets = Join-Path (Split-Path $PSScriptRoot) '.scene-inspection/browser-vision'
New-Item -ItemType Directory -Path $assets -Force | Out-Null
$runtime = "$assets/node_modules/@mediapipe/tasks-vision"
if (!(Test-Path "$runtime/vision_bundle.mjs") -or (Get-Content "$runtime/package.json" -Raw | ConvertFrom-Json).version -ne '0.10.35') {
    Copy-Item "$PSScriptRoot/browser-vision/package*.json" $assets
    npm.cmd ci --prefix $assets --ignore-scripts --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'MediaPipe installation failed' }
}
$model = "$assets/people.tflite"
if (!(Test-Path $model)) {
    Invoke-WebRequest 'https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite' -OutFile $model
}
if ((Get-FileHash $model).Hash -ne '0720BF247BD76E6594EA28FA9C6F7C5242BE774818997DBBEFFC4DA460C723BB') {
    throw 'Unexpected EfficientDet model checksum'
}
$vision = New-Item -ItemType Directory "$stage/public/vision"
Copy-Item "$runtime/vision_bundle.mjs",$model,"$PSScriptRoot/browser-vision/LICENSE.txt" $vision
Copy-Item "$runtime/wasm/vision_wasm_internal.*","$runtime/wasm/vision_wasm_nosimd_internal.*" $vision
