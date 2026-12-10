param([ValidateSet(10,50,100)][int]$Quantidade = 10)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Path resultados -Force | Out-Null
$arquivo = "resultados/escalabilidade-$Quantidade.jsonl"
if (Test-Path $arquivo) { throw "O arquivo $arquivo já existe. Renomeie-o antes de repetir." }
try {
    foreach ($workers in 1,2,3) {
        docker compose up -d --no-deps --scale pagamentos=$workers pagamentos
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao ajustar os workers.' }
        Start-Sleep -Seconds 12
        $resultado = docker compose exec -T web python manage.py benchmark --quantidade $Quantidade --workers $workers
        if ($LASTEXITCODE -ne 0) { throw 'Benchmark interrompido. Confira as filas e os logs.' }
        $resultado | Out-File -FilePath $arquivo -Append -Encoding utf8
        Write-Host $resultado
        Start-Sleep -Seconds 8
    }
} finally {
    docker compose up -d --no-deps --scale pagamentos=1 pagamentos
}
Write-Host "Resultados medidos em $arquivo"
