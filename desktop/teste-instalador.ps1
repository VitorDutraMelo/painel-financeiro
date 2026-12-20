# Instala, atualiza e desinstala de verdade. Feito para a máquina descartável do CI: apaga dados do aplicativo.
param([Parameter(Mandatory)][string]$Antiga, [Parameter(Mandatory)][string]$Nova)
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'Este teste só roda no CI.' }
$url = 'http://127.0.0.1:8765'
$dir = "$env:LOCALAPPDATA\Programs\Painel Financeiro"
$dados = "$env:LOCALAPPDATA\Painel Financeiro"
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\PainelFinanceiro'
$atalhos = "$([Environment]::GetFolderPath('Desktop'))\Painel Financeiro.lnk", "$([Environment]::GetFolderPath('Programs'))\Painel Financeiro.lnk"
$site = New-Item -ItemType Directory -Force "$env:RUNNER_TEMP\site\app"; $log = "$env:RUNNER_TEMP\sinais.txt"
Set-Content "$($site.Parent.FullName)\index.html" '<title>Painel</title><h1>teste</h1>'
Copy-Item "$Nova\*" $site

function Conferir($nome, $teste) { if (-not $teste) { throw "FALHA: $nome" }; Write-Host "ok     $nome" }
function Esperar($nome, [scriptblock]$teste, $segundos = 60) {
  for ($i = 0; $i -lt $segundos; $i++) { if (& $teste) { Write-Host "ok     $nome"; return }; Start-Sleep 1 }
  Get-Content $log -ErrorAction SilentlyContinue; throw "FALHA: $nome"
}
function App { @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object CommandLine -match 'painel_desktop') }
function Python($codigo) { $r = & "$dir\runtime\python.exe" -c $codigo; if ($LASTEXITCODE) { throw "python: $r" }; $r }
function Versao { (Get-ItemProperty $reg).DisplayVersion }

$servidor = Start-Process python -ArgumentList "$PSScriptRoot\teste_servidor.py", $site.Parent.FullName, $log -PassThru -NoNewWindow
try {
  Start-Process "$Antiga\PainelFinanceiro-Setup.exe" '/S' -Wait
  Conferir 'instalação em silêncio, sem administrador' (Test-Path "$dir\runtime\pythonw.exe")
  Conferir 'atalhos na área de trabalho e no menu Iniciar' ((Test-Path $atalhos[0]) -and (Test-Path $atalhos[1]))
  Conferir 'aparece em Aplicativos instalados' ((Versao) -eq (Get-Content "$Antiga\versao.json" | ConvertFrom-Json).version)
  Conferir 'não inicia com o Windows sem pedir' (-not (Get-ItemProperty $run -ErrorAction SilentlyContinue).PainelFinanceiro)
  Conferir 'Python com assinatura válida' ((Get-AuthenticodeSignature "$dir\runtime\pythonw.exe").Status -eq 'Valid')

  Python "from conector.vault import store; from painel_desktop import windows; assert store('token:$url', 'vinculo-de-teste'); windows.set_autostart(True)"
  Conferir 'início com o Windows ligado pelo aplicativo' ((Get-ItemProperty $run).PainelFinanceiro -like "*$dir*--minimizado")
  Start-Process "$dir\runtime\pythonw.exe" "-m painel_desktop $url --minimizado"
  Esperar 'trabalha em segundo plano com o vínculo do cofre' { (Get-Content $log -ErrorAction SilentlyContinue) -match 'heartbeat Bearer vinculo-de-teste waiting_login' }
  Conferir 'minimizado não mostra janela' (-not (Get-Process pythonw | Where-Object MainWindowHandle -ne 0))
  Start-Process "$dir\runtime\pythonw.exe" "-m painel_desktop $url"
  Esperar 'abrir de novo mostra a janela que já existe' { Get-Process pythonw | Where-Object MainWindowTitle -eq 'Painel Financeiro' }
  Start-Sleep 3; Conferir 'uma instância só' ((App).Count -eq 1)
  $antes = (App)[0].ProcessId

  Python "from painel_desktop import updates as u; i = u.check('$url'); assert i['version'] == '99.0.0'; u.install(u.download('$url', i))"
  Esperar 'atualização baixada, conferida e instalada com o aplicativo aberto' { (Versao) -eq '99.0.0' }
  Esperar 'versão nova reabre sozinha' { (App).Count -eq 1 -and (App)[0].ProcessId -ne $antes }
  Conferir 'desinstalador leva a assinatura recebida' ((Get-AuthenticodeSignature "$dir\Desinstalar.exe").SignerCertificate.Subject -eq 'CN=Teste do CI')
  Conferir 'leva as licenças' ((Get-ChildItem "$dir\app\licencas").Count -gt 20)
  Conferir 'vínculo preservado' ((Python "from conector.vault import load; print(load('token:$url'))") -eq 'vinculo-de-teste')
  Conferir 'início com o Windows preservado' ((Get-ItemProperty $run).PainelFinanceiro)
  Conferir 'sem versão mais nova depois de atualizar' ((Python "from painel_desktop import updates as u; print(u.check('$url'))") -eq 'None')

  # A desinstalação apaga o acesso do painel de produção; aqui ele é de teste.
  Python "from conector.vault import store; from painel_desktop import PANEL_URL; assert store('token:' + PANEL_URL, 'x')"
  Start-Process "$dir\Desinstalar.exe" '/S'
  Esperar 'desinstalação fecha o aplicativo e remove os arquivos' { -not (Test-Path $dir) -and (App).Count -eq 0 }
  Esperar 'remove dados, atalhos e registro' { -not (Test-Path $dados) -and -not (Test-Path $atalhos[0]) -and -not (Test-Path $atalhos[1]) -and -not (Test-Path $reg) }
  Conferir 'não inicia mais com o Windows' (-not (Get-ItemProperty $run -ErrorAction SilentlyContinue).PainelFinanceiro)
  Conferir 'acesso apagado do cofre' (-not ((cmdkey /list) -match 'token:https://painel-financeiro'))
  Write-Host 'Instalação, atualização e desinstalação conferidas.'
} finally { Stop-Process $servidor -Force -ErrorAction SilentlyContinue }
