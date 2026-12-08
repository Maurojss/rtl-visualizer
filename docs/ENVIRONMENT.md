# Ambiente de execução

Este projeto roda em dois lugares diferentes, e eles não são equivalentes.

| | Host (Endless OS) | Toolbox (Debian) |
|---|---|---|
| `/usr` | somente leitura (imagem ostree) | gravável |
| `apt install` | não | sim |
| Python | 3.11.2 | 3.14.8 |
| Yosys | ausente | **0.66** |
| Verilator | ausente | **5.048** |
| Icarus Verilog | ausente | **13.0** |
| GTKWave | ausente | presente |
| Docker | ausente | ausente (mas `podman` 4.3.1 no host) |

O `$HOME` é compartilhado: o repositório é o mesmo arquivo nos dois lados.
`/tmp` também é visível dos dois lados nesta instalação.

## O que muda de verdade

1. **Síntese.** Só dentro da toolbox existe `yosys`. Com ele presente e a
   política liberada, `synthesis.status` passa de `unavailable` para `ok` e o
   relatório traz contagens de netlist reais.
2. **Dependências Python.** O `pydantic==2.10.4` fixado antigamente não tem
   wheel para cp314, então o `pip install` falhava na toolbox. O
   `backend/requirements.txt` agora usa faixas (`>=x,<y`) que resolvem nos dois
   interpretadores. Para reprodutibilidade, congele depois de instalar:
   `pip freeze > requirements.lock.txt`.
3. **Simulação.** A toolbox tem Icarus 13; o host não tem. Com
   `RTLV_ALLOW_UNSANDBOXED_SIMULATION=1` a toolbox simula direto; no host o
   caminho é a imagem `rtlv-sim` (Icarus 11 do Debian 12). As duas produzem a
   mesma onda para o mesmo código e a mesma seed.
4. **Nada mais.** Parser, elaborador, IR, API e frontend são idênticos. A
   suíte passa nos dois lados.

## Imagens de sandbox

| Imagem | Dockerfile | Conteúdo | Verificação |
|---|---|---|---|
| `rtlv-yosys:0.1` | `docker/Dockerfile.sandbox` | Yosys 0.23 | `./scripts/sandbox-check.sh` |
| `rtlv-sim:0.1` | `docker/Dockerfile.simulation` | Icarus 11.0 | `./scripts/simulation-check.sh` |

Nenhuma das duas tem rede, shell de login ou usuário root em execução. As duas
são construídas localmente e ainda não têm digest fixado.

## Toolbox NÃO é sandbox de segurança

Isto importa para a política de síntese:

- a rede é `host` — o container vê a rede da máquina;
- `$HOME` é montado com leitura e escrita;
- roda com o mesmo uid do usuário e sem *seccomp* extra.

Ela resolve **empacotamento** (instalar ferramentas que o host imutável não
aceita), não **isolamento**. Por isso a síntese continua atrás de
`RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1`: é aceitável para RTL seu, em máquina
local; não é aceitável para RTL de terceiros. Isolamento real exige o serviço
descrito em `docker/docker-compose.yml` (`network none`, `read_only`, sem caps).

## Subir tudo dentro da toolbox

```bash
toolbox run -c debian-toolbox-unstable bash -lc '
  cd "$HOME/Projetos/rtl-visualizer/backend" &&
  python3 -m venv .venv-tb &&
  .venv-tb/bin/pip install -q -r requirements.txt'

./scripts/dev-toolbox.sh
```

O script sobe backend e frontend dentro do container, com a síntese habilitada.
As portas 8000 e 5173 ficam acessíveis do navegador do host porque a rede é
compartilhada.

## Subir no host (sem síntese)

```bash
./scripts/dev.sh
```

Síntese aparece como `unavailable` com o motivo textual. Nenhum número é
inventado.

## Verificar a síntese

```bash
cd backend
RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1 .venv-tb/bin/python - <<'PY'
from pathlib import Path
from app.analyzers.engine import analyze_sources
for case in ("counter", "hierarchical", "fsm"):
    files = [(p.name, p.read_text()) for p in sorted((Path("../examples")/case).glob("*.sv"))]
    r = analyze_sources(files, case, run_synthesis=True)
    print(case, r.synthesis.status, "rtl_ff=", r.rtl_stats.flip_flops,
          "syn_ff=", r.synthesis.stats.flip_flops)
PY
```

Resultado medido nesta máquina (2026-12-07):

| Exemplo | status | FF RTL | FF Yosys |
|---|---|---|---|
| counter | ok | 4 | 4 |
| hierarchical | ok | 8 | 8 |
| register_enable | ok | 8 | 8 |
| fsm | ok | 2 | 2 |

## Verificação independente (pyslang)

```bash
cd backend && .venv/bin/pip install -r requirements-optional.txt
```

`pyslang` 12.2.0 é wheel abi3: instala em 3.11 e em 3.14 sem compilar C++. Com
ele, cada análise traz `independent_check` (slang) e a UI mostra o selo
`slang: ok`. Sem ele, o campo volta `unavailable` e nada mais muda.

## Sandbox de síntese (podman)

O host não tem `docker`, mas tem `podman` 4.3.1 rootless. Isso permitiu fechar a
lacuna de isolamento: o Yosys roda num container descartável, não no processo da
API.

```bash
podman build -t rtlv-yosys:0.1 -f docker/Dockerfile.sandbox docker/
```

Imagem: Debian 12 + `yosys` 0.23, usuário 10001, 395 MB. Cada análise sobe e
derruba o container; nada é reaproveitado entre requisições.

O adaptador usa esta ordem:

1. sandbox disponível (`podman` + imagem) → roda isolado, **sem** precisar de
   flag de política;
2. senão, `yosys` local + `RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1` → processo local;
3. senão, `yosys` local sem a flag → `unavailable` com motivo de política;
4. senão → `unavailable` com "não instalado".

Restrições aplicadas ao container: `--network none`, `--read-only`,
`--cap-drop ALL`, `no-new-privileges`, `--pids-limit 64`, `--memory 512m`,
fontes montadas `ro`, apenas `out/` gravável, timeout de 60 s.

Verificação medida:

| Exemplo | status | sandboxed | FF RTL | FF Yosys |
|---|---|---|---|---|
| counter | ok | true | 4 | 4 |
| hierarchical | ok | true | 8 | 8 |
| register_enable | ok | true | 8 | 8 |
| fsm | ok | true | 2 | 2 |

Sem a imagem, nada quebra: o relatório volta a `unavailable` com o motivo.

## Limitações da toolbox

- Python 3.14 é mais novo que o alvo do projeto (3.11); a suíte passa, mas
  `requirements.lock.txt` do host não serve para ela.
- `toolbox` depende do `podman`; se o container parar, `toolbox run` o reinicia.
- `slang` e `surelog` continuam ausentes; instalar exigiria compilar C++ e a
  máquina tem 3 GB de RAM.
