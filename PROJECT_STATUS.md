# PROJECT STATUS

Data da verificação: 2026-12-08.

Caveat de ambiente: nesta data o `podman` do host está inutilizável (runtime
`crun` ausente após a atualização do sistema, com um container de toolbox ainda
referenciando-o). Por isso as imagens `rtlv-yosys:0.1` e `rtlv-sim:0.1` não
sobem, e as linhas que dependem delas aparecem como `unavailable` — com o
motivo, não com um resultado inventado. As verificações `sandboxed=true` acima
foram medidas em 2026-12-07, antes dessa quebra. Máquina: Linux, Python 3.11.2, Node 26.13.1.

## Evidências executadas nesta sessão

| Verificação | Comando | Resultado |
|---|---|---|
| Testes backend (host) | `cd backend && .venv/bin/python -m pytest -q` | **119 passed, 1 skipped** (sandbox: podman sem `crun`) |
| Testes backend (toolbox, Yosys 0.66, Icarus 13) | `toolbox run ... .venv-tb/bin/python -m pytest -q` | **119 passed, 1 skipped** (sem podman dentro do container) |
| Tipos frontend | `cd frontend && npm run typecheck` | sem erros |
| Testes frontend | `cd frontend && npm run test` | **27 passed** |
| Build produção | `cd frontend && npx vite build` | `dist/` gerado, 384 kB JS |
| API viva | `curl /api/health` | `200`, `yosys.available=true`, `sandbox.ready=true`, `slang=12.2.0` |
| Análise via HTTP | `curl -F files=@examples/counter/counter.sv /api/analyze` | `200`, `count` 4b `DFFR`, netlist Yosys de 6 componentes |
| Exemplo mux | `curl -F files=@examples/mux/mux.sv /api/analyze` | `200`, bloco `mux` 8b, 0 FF; netlist `$mux`, 5 nós |
| Simulação via HTTP | `curl -F files=@examples/mux/mux.sv -F cycles=10 /api/simulate` | `status=ok`, `sandboxed=true`, Icarus 11.0, 14 bordas (medido em 2026-12-07, com podman funcionando) |
| Simulação sem sandbox | mesmo `curl` em 2026-12-08 | `status=unavailable`, motivo: Icarus existe em `/usr/bin/iverilog` mas a política bloqueia fora de container |
| Imagem de simulação | `podman build -f docker/Dockerfile.simulation` + `scripts/simulation-check.sh` | VCD real gerado no container isolado |
| Proxy Vite | `curl :5173/api/health` | `200` |
| Síntese real (toolbox) | `RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1` + Yosys 0.66 | `status=ok`, FF RTL = FF Yosys nos 4 exemplos |
| Síntese em sandbox | `podman run` com `--network none` | `status=ok`, `sandboxed=true`, FF RTL = FF Yosys |
| Frontend independente | `pyslang` 12.2 | 6 exemplos válidos aceitos; 2 inválidos rejeitados com linha |

## Estado por funcionalidade

| Funcionalidade | Estado | Evidência |
|---|---|---|
| Upload validado | pronto | `tests/test_security.py` (20 casos) |
| Parser SV/Verilog (subconjunto) | pronto | `tests/test_analyzer.py` (16 casos) |
| Registradores + reset + enable | pronto | `test_counter_has_incrementer_and_reset`, `test_register_with_enable` |
| FSM (estado + combinacional) | pronto | `test_fsm_separates_state_register_from_combinational_logic` |
| Hierarquia (2 módulos) | pronto | `test_hierarchical_instance_is_resolved` |
| IR + integridade | pronto | validador em `models/ir.py` |
| Esquemático React Flow | pronto | `npm run build` + `layout.test.ts` |
| Register Explorer | pronto | UI + clique → seleção |
| Relatório RTL × síntese | pronto | `test_structural_and_synthesis_stats_are_separate` + seletor RTL/netlist |
| Síntese real | pronto | Yosys 0.66 (toolbox) e 0.23 (sandbox podman); FF RTL = FF síntese |
| Verificação por frontend independente | pronto | `pyslang` 12.2; `tests/test_slang_crosscheck.py` |
| Netlist → IR (`kind="instance"`) | pronto | `app/synthesis/netlist.py`; aba **netlist** no canvas; testes em `test_synthesis.py` |
| Diff RTL × netlist | pronto | `app/analyzers/crosscheck.py`; `SV3001`–`SV3004`; 7 exemplos `ok` em `test_crosscheck.py` |
| Sandbox de execução | validado | podman rootless, rede desligada, rootfs read-only |
| Simulação funcional (fase A) | pronto | `app/simulation/`; aba **Simulação**; `tests/test_simulation.py` |
| Formas de onda interativas | pronto | `components/Waveform.tsx` + `circuit/wave.ts`; zoom, cursor, `←`/`→`, bits expandidos, janela de reset, CSV |
| Cursor de tempo no canvas | pronto | `liveValues` em `RtlNode`; pino sem dump fica sem valor |
| Temporização pós-síntese | não iniciado | — |
| Mapeamento tecnológico | não iniciado | — |
| Exemplo mux | pronto | `examples/mux`; capturas em `docs/screenshots/` |

## O que a UI diz ao usuário

- selos `yosys`, `slang`, `síntese: ok · sandbox`, `RTL×net: ok` e
  `sim: ok · N bordas` no dashboard/workspace;
- selo `síntese: unavailable` no workspace;
- painel de relatório com o motivo textual, não um número falso;
- diagnósticos com arquivo e linha.

## Riscos abertos

1. Parser sem fuzz contínuo (DoS por entrada patológica é limitado, não provado).
2. Imagem de sandbox ainda é tag local (`0.1`), sem digest fixado nem rebuild
   em CI.
3. Compose de produção não executado; o fluxo validado é podman local.
4. Sem autenticação — adequado a uso local, não a exposição pública.
5. Duas versões de Python em uso (3.11 no host, 3.14 na toolbox); a suíte passa
   nas duas, mas não há lock único.
6. Duas versões de Icarus: 11.0 na imagem Debian 12 e 13.0 na toolbox. O
   testbench usa apenas `-g2012`, `$dumpvars` e `@(negedge)`, estáveis nas duas.
7. A simulação é funcional, não temporal: não há atrasos de células nem SDF.

## Próximo passo recomendado

Split view RTL | netlist com seleção sincronizada e destaque de net, seguido de
layout em camadas (ELK/dagre) para reduzir cruzamentos e rótulos sobrepostos.
O diff estrutural já garante que as duas visões concordam antes de mostrá-las
lado a lado.
