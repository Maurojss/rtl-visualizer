# Ambiente de execução

Este projeto roda em dois lugares diferentes, e eles não são equivalentes.

Medido em **2026-12-08**, depois da atualização do sistema que trocou o Python
do host e instalou as ferramentas de EDA nele:

| | Host (Endless OS) | Toolbox (Debian) |
|---|---|---|
| `/usr` | somente leitura (imagem ostree) | gravável |
| `apt install` | não | sim |
| Python | 3.14.8 | 3.14.8 |
| Yosys | **0.66** | **0.66** |
| Verilator | **5.048** | **5.048** |
| Icarus Verilog | **13.0** | **13.0** |
| GTKWave | **3.3.127** | presente |
| podman | 5.8.6 (hoje sem `crun`; ver abaixo) | herdado do host |
| Docker | ausente | ausente |

Antes dessa atualização o host tinha Python 3.11.2 e nenhuma ferramenta de EDA;
a tabela antiga está preservada no histórico do git. Um `.venv` criado com 3.11
para de funcionar quando o interpretador some — recrie com `python3 -m venv`.

O `$HOME` é compartilhado: o repositório é o mesmo arquivo nos dois lados.
`/tmp` também é visível dos dois lados nesta instalação.

## O que muda de verdade

1. **Síntese.** O `yosys` está nos dois lados. Com a política liberada,
   `synthesis.status` passa de `unavailable` para `ok` e o relatório traz
   contagens de netlist reais.
2. **Dependências Python.** O `pydantic==2.10.4` fixado antigamente não tem
   wheel para cp314, então o `pip install` falhava na toolbox. O
   `backend/requirements.txt` agora usa faixas (`>=x,<y`) que resolvem nos dois
   interpretadores. Para reprodutibilidade, congele depois de instalar:
   `pip freeze > requirements.lock.txt`.
3. **Simulação.** Icarus 13 nos dois lados. Com
   `RTLV_ALLOW_UNSANDBOXED_SIMULATION=1` a simulação roda direto; o caminho
   preferido continua sendo a imagem `rtlv-sim` (Icarus 11 do Debian 12), que
   produz a mesma onda para o mesmo código e a mesma seed.
4. **Nada mais.** Parser, elaborador, IR, API e frontend são idênticos. A
   suíte passa nos dois lados.

## Imagens de sandbox

| Imagem | Dockerfile | Conteúdo | Verificação |
|---|---|---|---|
| `rtlv-yosys:0.1` | `docker/Dockerfile.sandbox` | Yosys 0.23 | `./scripts/sandbox-check.sh` |
| `rtlv-sim:0.1` | `docker/Dockerfile.simulation` | Icarus 11.0 | `./scripts/simulation-check.sh` |

Nenhuma das duas tem rede, shell de login ou usuário root em execução. As duas
são construídas localmente e ainda não têm digest fixado.

**Estado em 2026-12-08:** o `podman` do host está inutilizável porque o
runtime `crun` sumiu na atualização do sistema e um container de toolbox em
execução ainda o referencia (`OCI Runtime crun is in use ... but is not
available`). Enquanto isso não for resolvido (reinstalar `crun` ou reiniciar),
`podman build/run` falha, `image_present` volta `false` e a API responde
`unavailable` com esse motivo. Nada é inventado: o relatório diz que o binário
existe mas a política de sandbox não permite usá-lo sem container.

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

## Subir no host (sem sandbox)

```bash
./scripts/dev.sh
```

As ferramentas existem no host hoje, mas sem container a política bloqueia:
síntese e simulação aparecem como `unavailable` com o motivo textual (binário
presente, política bloqueando). Nenhum número é inventado. Para habilitar as
duas em RTL seu, numa máquina confiável:

```bash
RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1 RTLV_ALLOW_UNSANDBOXED_SIMULATION=1 \
  backend/.venv/bin/uvicorn app.main:app --app-dir backend --port 8000
```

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

O host não tem `docker`, mas tem `podman` 5.8.6 rootless. Isso permitiu fechar a
lacuna de isolamento: o Yosys roda num container descartável, não no processo da
API. (Verificação feita em 2026-12-07, com as imagens construídas; em
2026-12-08 o `crun` do host está ausente e os containers não sobem.)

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

- Python 3.14 é mais novo que o alvo original do projeto (3.11); a suíte passa,
  mas não há lock único entre os dois lados.
- `toolbox` depende do `podman`; se o container parar, `toolbox run` o reinicia.
- `slang` e `surelog` continuam ausentes; instalar exigiria compilar C++ e a
  máquina tem 3 GB de RAM.
