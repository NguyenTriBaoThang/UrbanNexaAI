# Local Windows x64 runtime for the native API. No global installation or cloud credentials.
param(
    [ValidateRange(1024,65535)][int]$Port = $(if ($env:QWEN_PORT) { [int]$env:QWEN_PORT } else { 11435 }),
    [string]$Directory = (Join-Path $env:LOCALAPPDATA 'UrbanNexaAI\qwen'),
    [switch]$InstalledOnly
)
$ErrorActionPreference = 'Stop'
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    throw "Port $Port already in use. Check the running Qwen server before starting another."
}
$version = 'b13810'
$archive = "llama-$version-bin-win-cpu-x64.zip"
$model = 'Qwen3-1.7B-Q4_K_M.gguf'
$runtime = Join-Path $Directory "llama-$version"
if ($InstalledOnly -and (
    !(Test-Path -LiteralPath (Join-Path $runtime 'llama-server.exe') -PathType Leaf) -or
    !(Test-Path -LiteralPath (Join-Path $Directory $model) -PathType Leaf)
)) {
    throw 'Qwen is not installed. Run scripts/start-qwen.ps1 manually once to install it.'
}
New-Item -ItemType Directory -Force -Path $Directory | Out-Null

function Get-VerifiedQwenFile([string]$Name, [string]$Url, [string]$Digest) {
    $file = Join-Path $Directory $Name
    if (-not (Test-Path -LiteralPath $file)) {
        if ($InstalledOnly) { throw "Missing local Qwen file: $Name" }
        Write-Host "Downloading $Name ..."
        curl.exe --fail --location --retry 3 --continue-at - --output "$file.part" $Url
        if ($LASTEXITCODE -ne 0) { throw "Download failed for $Name. Run this script again to resume." }
        if ((Get-FileHash -LiteralPath "$file.part" -Algorithm SHA256).Hash -ne $Digest) {
            throw "SHA256 mismatch for $Name.part. Remove the incomplete file before retrying."
        }
        Move-Item -LiteralPath "$file.part" -Destination $file
    } elseif ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $Digest) {
        throw "Unexpected SHA256 for $Name."
    }
    return $file
}

$server = Join-Path $runtime 'llama-server.exe'
if (-not (Test-Path -LiteralPath $server)) {
    $zip = Get-VerifiedQwenFile $archive "https://github.com/ggml-org/llama.cpp/releases/download/$version/$archive" '569042e4175c4c478a426aed1d6493c658fe41ae4217b60791125d998faa8e88'
    Expand-Archive -LiteralPath $zip -DestinationPath $runtime -Force
}
$weights = Get-VerifiedQwenFile $model "https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/d7f544eead698dbd1f15126ef60b45a1e1933222/$model" 'b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897'
Write-Host "Starting Qwen3-1.7B at http://127.0.0.1:$Port/v1 (Ctrl+C to stop)"
& $server --model $weights --alias qwen3-1.7b --host 127.0.0.1 --port $Port --ctx-size 8192 --parallel 1 --jinja --reasoning off --no-webui --log-disable
if ($LASTEXITCODE -ne 0) { throw "llama-server failed. Check the port and available memory." }
