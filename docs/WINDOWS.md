# Rodando e compilando no Windows

A interface gráfica do RTL Visualizer é o frontend React que já está no
repositório. No Windows há três formas de abrir:

## 1. Jeito mais fácil: duplo clique em `iniciar.bat`

O pacote portátil (`rtl-visualizer-windows-portable.zip`) já inclui o Python
3.12 embutido (`python\`), as dependências e o frontend compilado (`dist`):
não precisa instalar Python nem Node.js e não usa internet.

Se estiver rodando direto do código-fonte (sem a pasta `python\`), os
requisitos são Python 3.11+ com `Add python.exe to PATH` e Node.js 20+ apenas
se `frontend\dist\index.html` ainda não existir.

O `iniciar.bat` sobe a API em `127.0.0.1` (porta livre) e abre a interface no
navegador padrão; no pacote portátil ele usa o `python\python.exe` embutido.

## 2. Janela desktop nativa: `iniciar-desktop.bat`

Mesmo procedimento, mas instala também o `pywebview`
(`backend\requirements-desktop.txt`) e abre o app numa janela própria usando o
WebView2 que já vem no Windows 10/11. Se o `pywebview` não instalar, cai para
o navegador automaticamente.

Alternativa manual (PowerShell):

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\pip install -r requirements-desktop.txt
cd ..
.\backend\.venv\Scripts\python desktop.py
```

Para abrir só no navegador sem `pywebview`:

```powershell
.\backend\.venv\Scripts\python desktop.py --browser
```

## 3. Gerar um `.exe` (PyInstaller)

O `.exe` precisa ser gerado **no Windows** (PyInstaller não faz cross-compile a
partir do Linux). No Windows com Python 3.11/3.12 e Node.js 20+:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1
```

Saída:

- `dist-windows\RTLVisualizer\RTLVisualizer.exe` (pasta onedir);
- `dist-windows\RTLVisualizer-windows-x64.zip` (para distribuir).

O workflow `.github/workflows/build-windows.yml` também gera esse zip em um
runner `windows-latest`: rode pela aba **Actions** (workflow_dispatch) ou crie
uma tag `v*`; o zip fica nos artifacts do workflow.

O workflow `.github/workflows/windows-smoke.yml` monta o pacote portátil com
`scripts/build_portable.py`, verifica as DLLs/VPI e roda
`scripts/smoke_test.py`: sobe a API com o `python\python.exe` embutido, analisa
o `counter.sv` (netlist Yosys) e simula o mesmo módulo (VCD do Icarus). Se uma
dependência do pacote faltar, o CI falha antes da release.

## Síntese e simulação (netlist e testbench) no Windows

O pacote portátil inclui Yosys e Icarus Verilog para Windows em `tools\bin`;
o `iniciar.bat` detecta esses binários e liga a síntese e a simulação locais.
Sem eles (ou no código-fonte), a netlist e a simulação ficam `unavailable`.

No Windows não há container: a execução é local, sem isolamento. Use apenas
com RTL próprio ou confiável. Se você instalar Yosys/Icarus por conta própria,
aponte as variáveis abaixo antes de abrir o app:

```powershell
$env:RTLV_ALLOW_UNSANDBOXED_SYNTHESIS = "1"
$env:RTLV_ALLOW_UNSANDBOXED_SIMULATION = "1"
$env:RTLV_YOSYS_BIN = "C:\caminho\yosys.exe"
$env:RTLV_IVERILOG_BIN = "C:\caminho\iverilog.exe"
.\backend\.venv\Scripts\python desktop.py
```

Sem isso, o relatório mostra `unavailable` com o motivo — a análise, o
esquemático, os registradores e os exemplos funcionam normalmente.

## Página de documentação

Com a API rodando, a documentação interativa fica em
`http://127.0.0.1:<porta>/docs` (a porta é mostrada no console quando fixa;
use `--port 8000` para fixar).
