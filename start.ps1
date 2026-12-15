# Windows PowerShell 5.1 / PowerShell 7
# Place this file in A:\projet-mcp. No tokens are saved to disk.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Test-LocalPort([int]$Port) {
    $tcp = New-Object System.Net.Sockets.TcpClient
    try { $tcp.Connect('127.0.0.1', $Port); return $true }
    catch { return $false }
    finally { $tcp.Dispose() }
}

function Import-McpToken([string]$Secret, [string]$Variable) {
    $encoded = kubectl --context=minikube -n default get secret $Secret -o 'jsonpath={.data.token}'
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($encoded)) {
        throw "Impossible de charger le secret $Secret."
    }
    $token = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([string]$encoded))
    if ([string]::IsNullOrWhiteSpace($token)) { throw "Token vide : $Secret" }
    [Environment]::SetEnvironmentVariable($Variable, $token, 'Process')
    Write-Host "${Variable} : OK" -ForegroundColor Green
}

if (-not (Test-Path -LiteralPath 'app.py')) { throw 'Place start.ps1 dans le dossier du projet (avec app.py).' }
foreach ($cmd in @('kubectl', 'uv', 'minikube')) { Get-Command $cmd -ErrorAction Stop | Out-Null }
Write-Host 'Verification de Minikube...' -ForegroundColor Cyan
minikube status
if ($LASTEXITCODE -ne 0) { throw 'Minikube non operationnel. Demarre Docker Desktop puis minikube start.' }
$ready = kubectl --context=minikube --request-timeout=15s get --raw='/readyz'
if ($LASTEXITCODE -ne 0 -or ([string]$ready).Trim() -ne 'ok') { throw 'API Kubernetes non disponible.' }
foreach ($name in @('mcp-kubernetes-read','mcp-kubernetes-write','mcp-minio')) {
    kubectl --context=minikube -n default rollout status "deployment/$name" --timeout=60s
    if ($LASTEXITCODE -ne 0) { throw "Deployment non disponible : $name" }
}

if (Test-LocalPort 8501) { throw 'Port 8501 deja occupe. Arrete ton ancien Streamlit avant de relancer ce script.' }
Import-McpToken 'mcp-read-auth' 'MCP_READ_KEY'
Import-McpToken 'mcp-write-auth' 'MCP_WRITE_KEY'
Import-McpToken 'mcp-minio-auth' 'MCP_MINIO_KEY'
$env:MCP_WRITE_PORT = '8012'
$env:OLLAMA_MODEL = 'qwen3:1.7b'
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:OLLAMA_NUM_CTX = '8192'
$env:OLLAMA_NUM_PREDICT = '256'
$env:MCP_LLM_SUMMARY = '0'
try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 10 }
catch { throw 'Ollama ne repond pas. Demarre Ollama puis relance le script.' }

# Local-only forwards. Existing listeners are not killed or replaced.
# Each missing tunnel opens a visible PowerShell window that reconnects on failure.
$tunnels = @(
    @{Name='K8s READ'; Target='deployment/mcp-kubernetes-read'; Mapping='8001:8000'; Ports=@(8001)},
    @{Name='K8s WRITE'; Target='deployment/mcp-kubernetes-write'; Mapping='8012:8000'; Ports=@(8012)},
    @{Name='MCP MinIO'; Target='deployment/mcp-minio'; Mapping='8003:8000'; Ports=@(8003)},
    @{Name='MinIO API'; Target='svc/minio'; Mapping='9000:9000 9001:9001'; Ports=@(9000,9001)}
)
foreach ($t in $tunnels) {
    $opened = @($t.Ports | Where-Object { Test-LocalPort $_ })
    if ($opened.Count -eq $t.Ports.Count) {
        Write-Host "$($t.Name) : port(s) deja ouvert(s), verification ensuite."
        continue
    }
    if ($opened.Count -gt 0) { throw "Tunnel partiellement ouvert : $($t.Name). Verifie les ports existants." }
    $command = "`$Host.UI.RawUI.WindowTitle = '$($t.Name)'; while (`$true) { kubectl --context=minikube -n default port-forward --address=127.0.0.1 $($t.Target) $($t.Mapping); Start-Sleep -Seconds 5 }"
    Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile','-Command',$command)
    Write-Host "Tunnel lance : $($t.Name)"
}
$deadline = (Get-Date).AddSeconds(60)
do {
    $missing = @(8001,8012,8003,9000,9001 | Where-Object { -not (Test-LocalPort $_) })
    if ($missing.Count -eq 0) { break }
    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $deadline)
if ($missing.Count -gt 0) { throw "Ports indisponibles : $($missing -join ', '). Verifie les fenetres des tunnels." }

Write-Host 'Verification authentifiee des 13 outils MCP...' -ForegroundColor Cyan
@'
import asyncio
from assistant.mcp_client import MCPClient

async def main():
    expected = {"kubernetes_read": 4, "kubernetes_write": 3, "minio": 6}
    ok = True
    for name, count in expected.items():
        try:
            client = MCPClient(name)
            if name == "kubernetes_write" and ":8012/" not in client.url:
                raise RuntimeError("Port WRITE attendu : 8012. Verifier assistant/mcp_client.py.")
            tools = await client.list_tools()
            if len(tools) != count:
                raise RuntimeError(f"{len(tools)} outils au lieu de {count}")
            print(f"{name} OK : {len(tools)} outils")
        except Exception as exc:
            print(f"{name} ERREUR : {exc}")
            ok = False
    return 0 if ok else 1

raise SystemExit(asyncio.run(main()))
'@ | uv run python -
if ($LASTEXITCODE -ne 0) { throw 'Decouverte MCP incomplete. Streamlit non lance.' }
Write-Host '13/13 outils. Demarrage Streamlit...' -ForegroundColor Green
uv run streamlit run app.py --server.address 127.0.0.1 --server.port 8501
