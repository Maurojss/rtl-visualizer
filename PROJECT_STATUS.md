# PROJECT STATUS

Data da verificação: 2026-12-12.

Caveat de ambiente: o `podman` do host continua inutilizável (runtime `crun`
ausente após a atualização do sistema, com um container de toolbox ainda
referenciando-o), e as imagens `rtlv-yosys:0.1` / `rtlv-sim:0.1` não estão
construídas. Por isso a linha *sandboxed* de síntese e simulação aparece como
`unavailable`, com o motivo. As linhas marcadas "sem sandbox" foram medidas com
`RTLV_ALLOW_UNSANDBOXED_*=1` num host confiável — deliberadamente, não por
acidente. Máquina: Linux 7.3.0, Python 3.14.8 (venv do backend), Node 26.13.1,
Yosys 0.66 e Icarus 13.0 instalados no host.

## Evidências executadas nesta sessão

| Verificação | Comando | Resultado |
|---|---|---|
| Testes backend (host) | `cd backend && .venv/bin/python -m pytest -q` | **132 passed, 1 skipped** |
| Tipos frontend | `cd frontend && npm run typecheck` | sem erros |
| Testes frontend | `cd frontend && npx vitest run` | **46 passed** (7 arquivos) |
| Build produção | `cd frontend && npm run build` | `dist/` gerado, 429 kB JS / 38 kB CSS |
| Sondas de ambiente | `./scripts/env-report.sh` | yosys 0.66, iverilog 13.0, pyslang 12.2; sandbox `ready=false` (imagem ausente + podman/crun) |
| Síntese sem sandbox | `RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1` sobre `examples/` | `counter`: FF RTL 4 = FF Yosys 4; `mux`: 0 = 0, `status=ok` |
| Simulação sem sandbox | `RTLV_ALLOW_UNSANDBOXED_SIMULATION=1`, 6 ciclos | `counter`: `ok`, 3 sinais, 10 bordas; `mux`: `ok`, 4 sinais, 10 bordas |
| Simulação com a política padrão | sem a flag, sem imagem | `unavailable`, motivo: Icarus existe mas executar fora de container é bloqueado |
| API viva | `curl /api/health` | (medido em 2026-12-07; imagem de sandbox ainda ausente agora) |
| Síntese em sandbox | `podman run` com `--network none` | **não reexecutado**: podman/crun quebrado no host e imagem ausente |

## Estado por funcionalidade

| Funcionalidade | Estado | Evidência |
|---|---|---|
| Upload validado | pronto | `tests/test_security.py` (20 casos) |
| Parser SV/Verilog (subconjunto) | pronto | `tests/test_analyzer.py` (16 casos) |
| Registradores + reset + enable | pronto | `test_counter_has_incrementer_and_reset`, `test_register_with_enable` |
| FSM (estado + combinacional) | pronto | `test_fsm_separates_state_register_from_combinational_logic` |
| Hierarquia (2 módulos) | pronto | `test_hierarchical_instance_is_resolved` |
| `for` em `always` e `generate for` | pronto | `test_for_loop_unrolls_into_per_bit_register_logic`; `test_generate_for_instantiates_once_per_value`; exemplo `generate_for` |
| IR + integridade | pronto | validador em `models/ir.py` |
| Esquemático React Flow | pronto | `npm run build` + `layout.test.ts` |
| Register Explorer | pronto | UI + clique → seleção |
| Relatório RTL × síntese | pronto | `test_structural_and_synthesis_stats_are_separate` + seletor RTL/netlist |
| Síntese real | pronto (sandbox pendente) | Yosys 0.66 no host: `counter` 4 FF = 4 FF; sandbox não reexecutado (podman/crun) |
| Verificação por frontend independente | pronto | `pyslang` 12.2; `tests/test_slang_crosscheck.py` |
| Netlist → IR (`kind="instance"`) | pronto | `app/synthesis/netlist.py`; aba **netlist** no canvas; testes em `test_synthesis.py` |
| Diff RTL × netlist | pronto | `app/analyzers/crosscheck.py`; `SV3001`–`SV3004`; 7 exemplos `ok` em `test_crosscheck.py` |
| Sandbox de execução | validado em 2026-12-07 | podman rootless, rede desligada, rootfs read-only; imagens ausentes hoje |
| Simulação funcional (fase A) | pronto | `app/simulation/`; aba **Simulação**; `tests/test_simulation.py`; 10 bordas em `counter`/`mux` |
| Formas de onda interativas | pronto | `Waveform.tsx`; zoom, cursor, `←`/`→`, bits expandidos, janela de reset, CSV, **nova aba** (`?wave=1`) e filtro por sinal |
| Navegação por diagnóstico | pronto | clique em `arquivo:linha` abre a aba **Código** na linha, com realce e rolagem |
| Layout manual do diagrama | pronto | arrastar nós; posição salva por módulo em `rtlv.positions.v1`; **reorganizar** volta ao automático |
| Busca no projeto | pronto | filtro de arquivos/módulos no sidebar |
| Cursor de tempo no canvas | pronto | `liveValues` em `RtlNode`; pino sem dump fica sem valor |
| Área / atraso / consumo | não iniciado | depende de biblioteca tecnológica real (liberty) + STA; não é estimado hoje |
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
