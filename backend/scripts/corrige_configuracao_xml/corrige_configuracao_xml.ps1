# Conserta Zeus\configuracao.xml que dá "not well-formed (invalid token)".
# Colocar ao lado do botFaturamento.exe (ou do app) e rodar pelo RODAR.bat.
# Só trata os dois defeitos comuns: arquivo salvo em ANSI e "&" solto.
# Faz backup antes e só grava se o resultado for um XML válido.
param([string]$Arquivo = (Join-Path $PSScriptRoot 'Zeus\configuracao.xml'))
$ErrorActionPreference = 'Stop'

function Testar([byte[]]$b) {
    $ms = New-Object IO.MemoryStream(, $b)
    try { (New-Object Xml.XmlDocument).Load($ms); return '' }
    catch { return $_.Exception.GetBaseException().Message }
    finally { $ms.Dispose() }
}

try {
    Write-Host "Arquivo: $Arquivo"
    $bytes = [IO.File]::ReadAllBytes($Arquivo)
    $erro = Testar $bytes
    if (-not $erro) { Write-Host 'Este arquivo está certo. O erro vem de outro lugar.' -ForegroundColor Yellow; exit 0 }
    Write-Host "Defeito: $erro" -ForegroundColor Yellow

    try { $txt = (New-Object Text.UTF8Encoding($false, $true)).GetString($bytes) }
    catch { Write-Host 'Estava em ANSI: convertendo para UTF-8.'; $txt = [Text.Encoding]::GetEncoding(1252).GetString($bytes) }

    $novo = [regex]::Replace($txt, '&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)', '&amp;')
    if ($novo -ne $txt) { Write-Host 'Tinha & solto: trocado por &amp;.' }

    $saida = (New-Object Text.UTF8Encoding($false)).GetBytes($novo)
    $erro = Testar $saida
    if ($erro) {
        Write-Host "NÃO alterei nada. Ainda há defeito: $erro" -ForegroundColor Red
        exit 1
    }
    $bak = "$Arquivo.$(Get-Date -Format 'yyyyMMdd_HHmmss').bak"
    [IO.File]::Copy($Arquivo, $bak)
    [IO.File]::WriteAllBytes($Arquivo, $saida)
    Write-Host "Corrigido. Backup: $bak" -ForegroundColor Green
}
catch { Write-Host "ERRO: $($_.Exception.GetBaseException().Message)" -ForegroundColor Red; exit 1 }
