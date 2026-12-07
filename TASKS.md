# TASKS

Formato: `[P]` prioridade (1 maior), `[área]`. Tarefa só fecha com evidência.

## Aberto — alta prioridade

- [ ] `[P1][segurança]` Construir e executar a imagem de sandbox (`docker/`) com
      `--network none`, non-root, read-only, e rodar `counter.sv` nela. A toolbox
      não serve: compartilha rede e `$HOME`.
- [ ] `[P1][netlist]` Converter o `netlist.json` do Yosys em IR
      (`provenance="synthesis"`) e exibir a netlist no canvas. Evidência: teste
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

## Bloqueado

- Isolamento real de execução: `docker` não instalado (há `podman` 4.3.1; a
  composição ainda não foi portada nem executada).
- Docker/compose: arquivos escritos, não executados.
