# Crea un acceso directo "PMC" en el escritorio que ejecuta abrir_pmc.cmd.
# Uso: powershell -ExecutionPolicy Bypass -File scripts\crear_shortcut.ps1

param(
    [string]$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path,
    [string]$Nombre = 'PMC'
)

$Desktop = [Environment]::GetFolderPath('Desktop')
$ShortcutPath = Join-Path $Desktop "$Nombre.lnk"
$Target = Join-Path $Repo 'abrir_pmc.cmd'

if (-not (Test-Path $Target)) {
    Write-Host "No existe $Target" -ForegroundColor Red
    exit 1
}

$WshShell = New-Object -ComObject WScript.Shell
$sc = $WshShell.CreateShortcut($ShortcutPath)
$sc.TargetPath = $Target
$sc.WorkingDirectory = $Repo
$sc.IconLocation = "shell32.dll, 220"   # ícono de carpeta con engranaje
$sc.Description = 'Plan Mensual de Compras'
$sc.WindowStyle = 1
$sc.Save()

Write-Host "Acceso directo creado: $ShortcutPath" -ForegroundColor Green
