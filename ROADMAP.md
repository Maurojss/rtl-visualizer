# ROADMAP

Marcos só fecham com evidência executável (teste, saída de comando ou captura de
comportamento), não com código escrito.

## Fase 1 — Fundação ✅

- [x] repositório e estrutura
- [x] backend FastAPI com limites e CORS
- [x] frontend React + Vite + TypeScript + Tailwind
- [x] contratos do IR versionados (v1.1.0)
- [x] suíte de testes configurada
- [x] documentação inicial

Marco: `pytest` e `vitest` verdes; `npm run build` produz `dist/`.

## Fase 2 — Análise RTL ✅

- [x] upload validado
- [x] tokenizer + parser recursivo
- [x] módulos, portas, sinais, parâmetros
- [x] registradores com largura, clock, reset, enable, latch
- [x] separação combinacional/sequencial
- [x] diagnósticos posicionais
- [x] relatório de estatísticas RTL

Marco: enviar `counter.sv` e receber `count` com 4 bits, `DFFR`, reset assíncrono
ativo alto. **Evidência:** `tests/test_analyzer.py::test_counter_has_incrementer_and_reset`.

## Fase 3 — Visualização de registradores ✅

- [x] componentes gráficos com pinos e handles
- [x] registrador como bloco e expansão em flip-flops
- [x] conexões pin-a-pin
- [x] Register Explorer com clique → seleção
- [x] inspeção de propriedades e código-fonte
- [x] layout em camadas com quebra de laço

Marco: alternar entre banco de 4 bits e quatro flip-flops no `counter`.

## Fase 4 — Síntese lógica ✅ (com ressalva de isolamento)

- [x] adaptador Yosys sem shell, com timeout e diretório privado
- [x] separação estatística RTL × síntese
- [x] estado `unavailable` honesto quando o binário falta
- [x] execução validada com Yosys 0.66 (toolbox): FF RTL = FF síntese
- [x] estatísticas lidas do `netlist.json`, largura em bits
- [x] parser de netlist → IR (`kind="instance"`/células)
- [x] comparação RTL × netlist na UI (seletor RTL / netlist, proveniência marcada)
- [x] diff estrutural automático RTL × netlist com diagnósticos `SV3001`–`SV3004`
- [x] execução em sandbox de container (podman, rede desligada, rootfs read-only)
- [x] segunda opinião de frontend independente (slang/pyslang)

## Fase 5 — Esquemático completo ⚠️ parcial

- [x] portas, muxes, somadores, comparadores, constantes
- [x] hierarquia por troca de módulo
- [x] exportação PNG e JSON
- [ ] agrupamento visual por subcircuito
- [ ] expansão hierárquica no mesmo canvas
- [ ] roteamento ortogonal com portas nomeadas

## Fase 6 — Segurança avançada ⚠️

- [x] validação de upload e limites
- [x] rate limit
- [x] cabeçalhos e CORS
- [x] threat model STRIDE
- [x] sandbox de execução em container (podman, validado com `counter.sv`)
- [ ] SAST (bandit/semgrep) e auditoria de dependências em CI
- [ ] fuzz do parser

## Fase 7 — Simulação e temporização 🟡

- [x] integração com simulador (Icarus, em container) e testbench automático
- [x] valores por borda de clock na aba **Simulação**
- [x] wave viewer interativo (zoom, cursor, barramentos, navegação por borda)
- [x] cursor de tempo ligado ao canvas (acender o valor de cada net)
- [ ] testbench fornecido pelo usuário
- [ ] temporização pós-síntese (SDF) — só com biblioteca real

## Fase 8 — Mapeamento tecnológico e custo ⬜

- [ ] bibliotecas de células (liberty) com digest fixado
- [ ] LUTs e FFs de FPGA
- [ ] área com fluxo real (`abc -g`, contagem de células × área da lib)
- [ ] atraso: caminho crítico com STA (OpenSTA) sobre a netlist mapeada
- [ ] consumo: atividade de chaveamento do VCD × tabelas de potência da lib
- [ ] faixa de incerteza explícita quando só existe contagem, não área

Regra: nada desta fase aparece na UI antes de existir medição real. Contagem de
células do Yosys **não** é área; sem liberty e sem STA, o painel deve dizer
`unavailable` com o motivo, como já faz a síntese.
