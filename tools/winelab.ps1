# Run from the repository root with PowerShell on the prepared WineLab machine.
[CmdletBinding()]
param([ValidateSet("start","status","forward","grafana")][string]$Action="status")
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
function Invoke-WineLabKubectl {
    & wsl.exe -d WineLab --exec /usr/local/bin/k3s kubectl @args
    if ($LASTEXITCODE -ne 0) { throw "kubectl failed" }
}
if ($Action -eq "start") {
    & wsl.exe -d WineLab --exec /bin/sh -c 'test -x /opt/wine-k8s/run-k3s.sh'
    if ($LASTEXITCODE -ne 0) { throw "WineLab is not prepared. See k8s/README.md." }
    # K3s also ships kubectl. An active port-forward is not the server.
    & wsl.exe -d WineLab --exec /bin/sh -c 'grep -qsx k3s-server /proc/[0-9]*/comm || k3s kubectl get --raw=/readyz --request-timeout=3s >/dev/null 2>&1'
    if ($LASTEXITCODE -ne 0) {
        Start-Process -FilePath wsl.exe -ArgumentList @(
            '-d','WineLab','--cd','/opt/wine-k8s','--exec','/bin/sh','/opt/wine-k8s/run-k3s.sh'
        ) -WindowStyle Hidden
    }
    $deadline = (Get-Date).AddSeconds(120)
    do {
        & wsl.exe -d WineLab --exec /bin/sh -c 'k3s kubectl get --raw=/readyz --request-timeout=3s >/dev/null 2>&1'
        if ($LASTEXITCODE -eq 0) { break }
        if ((Get-Date) -gt $deadline) { throw "K3s did not become ready" }
        Start-Sleep -Seconds 3
    } while ($true)
    Invoke-WineLabKubectl apply -k k8s/local
    Invoke-WineLabKubectl -n wine-mlops rollout status deployment/wine-quality --timeout=120s
    Invoke-WineLabKubectl -n wine-mlops rollout status deployment/wine-monitor --timeout=180s
}
if ($Action -eq "forward") {
    Invoke-WineLabKubectl -n wine-mlops port-forward --address=127.0.0.1 service/wine-quality 8011:80
} elseif ($Action -eq "grafana") {
    Invoke-WineLabKubectl -n wine-mlops port-forward --address=127.0.0.1 service/grafana 3000:3000
} else {
    Invoke-WineLabKubectl get nodes
    Invoke-WineLabKubectl -n wine-mlops get 'deployment,pods,svc,pvc'
}
