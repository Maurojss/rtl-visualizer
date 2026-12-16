# TASKS

Formato: `[P]` prioridade (1 maior), `[área]`. Tarefa só fecha com evidência.

## Aberto — alta prioridade

- [ ] `[P1][segurança]` Fixar a imagem `rtlv-yosys` por digest e reconstruí-la em
      CI (hoje é tag local `0.1`, Yosys 0.23 do Debian 12).
- [x] `[P1][netlist]` Converter o `netlist.json` do Yosys em IR
      (`provenance="synthesis"`) e exibir a netlist no canvas. Evidência: teste
- [x] `[P1][netlist]` diff estrutural RTL × netlist com diagnósticos
      `SV3001`–`SV3004` e aba própria. Evidência:
      `tests/test_crosscheck.py` (7 exemplos reais).
      comparando células `$adff`/`$add` com a contagem de `synthesis.stats`.
- [ ] `[P1][parser]` Suporte a `generate for` (desdobramento com limite explícito).
      Evidência: teste com 4 instâncias e largura correta.

## Aberto — média

- [ ] `[P2][parser]` `function`/`task` combinacionais como componente opaco.
- [ ] `[P2][ui]` Expansão hierárquica no mesmo canvas (subcircuito agrupado).
- [ ] `[P2][ui]` Roteamento e agrupamento por módulo sem sobreposição em > 40 nós.
- [ ] `[P2][qa]` Fuzz do parser (Hypothesis) com orçamento de tempo por entrada.
- [ ] `[P2][qa]` Teste de regressão comparando IR serializado de todos os exemplos.
- [ ] `[P2][backend]` Persistência opcional com escopo por projeto e TTL.
- [ ] `[P2][security]` `pip-audit` e `npm audit` no CI, com SBOM.

## Aberto — baixa

- [ ] `[P3][parser]` `casez`/`casex` com máscaras reais.
- [ ] `[P3][parser]` `struct`/`union` empacotados.
- [ ] `[P3][ui]` Tema claro, atalhos de teclado, busca de sinal.
- [ ] `[P3][docs]` Tutorial em vídeo/GIF no README.
- [ ] `[P3][infra]` Deploy de referência com reverse proxy e TLS.

## Concluído

- [x] `[P1][parser]` lexer com posição e números com base
- [x] `[P1][parser]` recursive descent para o subconjunto documentado
- [x] `[P1][rtl]` inferência de DFF/DFFE/SDFF/DFFR/LATCH
- [x] `[P1][rtl]` reset assíncrono com polaridade e valor
- [x] `[P1][rtl]` enable como mux de realimentação
- [x] `[P1][irt]` IR v1 com validação de integridade
- [x] `[P1][api]` `/api/analyze` com erros estruturados
- [x] `[P1][security]` validação de upload (11 códigos UP1xxx) + 20 testes
- [x] `[P1][ui]` canvas React Flow com pinos e inspeção
- [x] `[P1][ui]` Register Explorer e relatório RTL × síntese
- [x] `[P2][rtl]` hierarquia com largura de pino vinda do submódulo
- [x] `[P2][ui]` exportação PNG e JSON
- [x] `[P1][síntese]` adaptador Yosys validado contra binário real (0.66, toolbox):
      estatísticas lidas do `netlist.json`, FF por bit, não por instância.
      Evidência: `tests/test_synthesis.py` + tabela em `docs/ENVIRONMENT.md`.
- [x] `[P1][qa]` testes passam com e sem Yosys instalado (55 nos dois ambientes)
- [x] `[P1][síntese]` contagem de FF RTL = FF síntese em counter, hierarchical,
      register_enable e fsm
- [x] `[P2][env]` `requirements.txt` com faixas compatíveis com Python 3.11 e 3.14
- [x] `[P2][env]` `scripts/dev-toolbox.sh` e `docs/ENVIRONMENT.md`
- [x] `[P1][sim]` testbench automático determinístico (clock, reset, enable,
      dados com seed) em `app/simulation/testbench.py`
- [x] `[P1][sim]` Icarus isolado em `rtlv-sim` + parser de VCD com aliases e
      x/z preservados
- [x] `[P1][sim]` `POST /api/simulate` + aba **Simulação** com valores por borda
      e testbench visível. Evidência: `tests/test_simulation.py` (7 casos) e
      `tests/test_testbench.py` + `tests/test_vcd.py` (17 casos)
- [x] `[P1][ui]` visualizador de onda (zoom, cursor, barramentos, `←`/`→`).
      Evidência: `circuit/wave.test.ts` (8 casos) e capturas no README
- [x] `[P1][ui]` cursor de tempo ligado ao canvas via `liveValues`; pino sem net
      despejada não recebe valor inventado
- [x] `[P2][env]` `scripts/stop.sh` encerra API e UI por linha de comando
      (porta não basta dentro de user namespace)
- [x] `[P1][ui]` barramento expandido bit a bit, janela de reset sombreada e
      rolagem que mantém o cursor visível. Evidência: `circuit/wave.test.ts`
      (12 casos) e captura `counter-simulation.png`
- [x] `[P1][ui]` ciclos e semente na aba, `cycles` no relatório (IR 1.3.1),
      exportação CSV e clique na tabela movendo o cursor do canvas
- [x] `[P2][qa]` relatório de erro carrega os valores pedidos, não os padrões
      (`test_every_report_carries_the_requested_cycles_and_seed`)
- [x] `[P2][ui]` copiar o testbench gerado, com `falhou` quando o navegador
      nega a área de transferência
- [x] `[P1][ui]` sinais internos do dump na onda e no canvas (`role=internal`,
      `direction=null`), sem duplicar portas. Evidência: FSM `state`/`next_state`
- [x] `[P1][ui]` particionamento ignora arestas de retorno (FSM saiu de nós de
      28 px para ~52–77 px). Evidência: `layout.test.ts` com laço de acumulador
- [x] `[P2][sim]` mesma seed e mesmos ciclos reproduzem o mesmo traço; `state`
      interno confere com a porta `state_out` em toda borda
- [x] `[P1][qa]` CI Windows monta o pacote portátil, verifica dependências
      DLL/VPI e roda `/api/analyze` + `/api/simulate` no `counter.sv` com o
      Python e o Yosys/Icarus embutidos. Evidência:
      `.github/workflows/windows-smoke.yml` + `scripts/smoke_test.py`

## Bloqueado

- Compose de produção: arquivos escritos, não executados (o sandbox via podman
  foi validado; o compose não).
- `slang`/`surelog` como binário: exigem compilação C++ e a máquina tem 3 GB de
  RAM. `pyslang` cobre a verificação independente.
