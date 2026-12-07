# PROJECT STATUS

Data da verificação: 2026-12-07. Máquina: Linux, Python 3.11.2, Node 26.13.1.

## Evidências executadas nesta sessão

| Verificação | Comando | Resultado |
|---|---|---|
| Testes backend (host, sem Yosys) | `cd backend && .venv/bin/python -m pytest -q` | **55 passed** |
| Testes backend (toolbox, com Yosys) | `toolbox run ... .venv-tb/bin/python -m pytest -q` | **55 passed** |
| Tipos frontend | `cd frontend && npm run typecheck` | sem erros |
| Testes frontend | `cd frontend && npm run test` | **8 passed** |
| Build produção | `cd frontend && npx vite build` | `dist/` gerado, 384 kB JS |
| API viva | `curl /api/health` | `200`, `yosys.available=false` no host |
| Análise via HTTP | `curl -F files=@examples/counter/counter.sv /api/analyze` | `200`, `count` 4b `DFFR` |
| Proxy Vite | `curl :5173/api/health` | `200` |
| Síntese real (toolbox) | `RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1` + Yosys 0.66 | `status=ok`, FF RTL = FF Yosys nos 4 exemplos |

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
| Relatório RTL × síntese | pronto | `test_structural_and_synthesis_stats_are_separate` |
| Síntese real | pronto em toolbox | Yosys 0.66; FF RTL = FF síntese em counter/hierarchical/register_enable/fsm |
| Netlist → IR (`kind="instance"`) | não iniciado | síntese já produz o JSON, falta consumir |
| Sandbox de execução | não executado | `docker` ausente; `podman` presente |
| Simulação/timing | não iniciado | — |
| Mapeamento tecnológico | não iniciado | — |

## O que a UI diz ao usuário

- selo `yosys: ausente` no dashboard;
- selo `síntese: unavailable` no workspace;
- painel de relatório com o motivo textual, não um número falso;
- diagnósticos com arquivo e linha.

## Riscos abertos

1. Parser sem fuzz contínuo (DoS por entrada patológica é limitado, não provado).
2. Isolamento real de execução não executado: a toolbox compartilha rede e
   `$HOME`, então a síntese segue atrás de flag explícita.
3. Docker/compose não executados aqui (`podman` existe e pode ser usado no lugar).
4. Sem autenticação — adequado a uso local, não a exposição pública.
5. Duas versões de Python em uso (3.11 no host, 3.14 na toolbox); a suíte passa
   nas duas, mas não há lock único.

## Próximo passo recomendado

Consumir o `netlist.json` que o Yosys já produz e exibi-lo como IR
(`provenance="synthesis"`), permitindo comparar lado a lado a estrutura RTL e a
netlist mapeada no mesmo canvas.
