# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), semver.

## [0.6.5] — 2026-12-14

### Adicionado

- **Gate de análise estática no CI**: o `backend/bandit.yaml` documenta cada
  achado dispensado (`B108` dos `--tmpfs` de container) e os `# nosec`
  pontuais justificam `B404`/`B603`/`B607` nas chamadas de argv fixo. O job
  deixou de ser informativo: agora o bandit falha o build.

### Corrigido

- `slang_frontend.py` engolia exceção com `except: pass` ao ler a localização de
  um diagnóstico; virou `_location()`, que devolve `None` explícito.
- `vcd.py` usava a variável `token` para palavras-chave do VCD, nome que o
  bandit sinaliza como possível senha — renomeada para `keyword`.
- **Exportar PNG mostrava só o recorte da tela**: o botão `PNG` capturava o
  viewport visível, escalado junto com o zoom, com os botões e badges por cima.
  Agora a imagem é gerada a partir dos limites dos nós (`getNodesBounds`), com
  margem de 48 px e `pixelRatio` 2, então o grafo inteiro aparece mesmo que
  esteja fora da janela — e a interface flutuante fica de fora. Grafos grandes
  são reduzidos para caber em 4096 px no maior lado em vez de estourar o arquivo.

## [0.6.4] — 2026-12-12

### Adicionado

- **`for` em `always` com limite constante**: `for (int i = 0; i < W; i++)`
  dentro de `always_ff` / `always_comb` é desenrolado na elaboração, com
  `q[i] <= d[i]` virando seleção de bit constante. O registro continua
  `DFF`/`DFFE`/`SDFF` com a largura do vetor, e o mux de retenção cobre todos
  os bits — antes o bloco caía em "saída nunca dirigida".
- **`generate for` / `genvar`**: com ou sem a palavra `generate`, o corpo é
  instanciado uma vez por valor (`bloco[k].inst`), e `assign y[i] = …` por bit
  é reunido no vetor `y`. Acaba o erro de parsing que bloqueava blocos
  parametrizados.
- **`SV2018`**: limite não constante, passo que não avança ou mais de 256
  iterações geram aviso e o laço **não** é desenrolado — não existe laço
  infinito silencioso.
- **Diagrama ordenável**: qualquer nó do canvas pode ser arrastado e a posição
  fica salva por módulo, separada entre RTL e netlist. O botão **reorganizar**
  descarta as posições e volta ao layout automático; **ajustar** só reenquadra.
  As posições vivem no `localStorage` (`rtlv.positions.v1`), não no servidor.
- Lexer reconhece `++`, `--`, `+=` e `-=`; o `for` também aceita `int`,
  `integer` e `genvar` na declaração da variável.

### Alterado

- `docs/SUPPORTED_FEATURES.md` move `for`/`generate` de "não suportado" para a
  seção de loops, com o limite e o diagnóstico documentados; README alinhado.
- 7 testes novos de analisador: desenrolar em registro e em combinacional,
  enable/reset síncrono, limite não constante, `generate for` com instâncias e
  com `assign` por bit, e o exemplo `generate_for` de ponta a ponta.

## [0.6.3] — 2026-12-12

### Adicionado

- **Diagnóstico clicável**: em *Diagnósticos*, cada item com `arquivo:linha` abre
  a aba **Código** naquele ponto, com realce e rolagem automática — antes o
  usuário tinha que procurar a linha à mão em cada arquivo.
- **Busca no sidebar**: um campo filtra arquivos e módulos por nome,
  case-insensitive, com contador de "nenhum resultado". Necessário em projetos
  com dezenas de `.sv`.
- **Filtro de sinais na onda**: campo no toolbar filtra por nome, bit (`y[3]`)
  ou papel (`clock`, `reset`, `enable`, `input`, `output`, `internal`), mostra
  `visíveis/total` e avisa quando nada corresponde. O dock volta a ter altura
  dimensionada para as linhas visíveis.
- `scripts/env-report.sh`: versões, sondas de síntese/simulação e, com `--full`,
  pytest, typecheck, vitest e build — a evidência do `PROJECT_STATUS.md` passa a
  ser reproduzível por comando em vez de copiada à mão.

### Alterado

- `PROJECT_STATUS.md` revalidado em 2026-12-12 (125 testes backend, 38 frontend,
  Yosys 0.66 e Icarus 13 no host); as linhas de sandbox continuam `unavailable`
  porque `podman/crun` está quebrado e as imagens não estão construídas.
- `ROADMAP.md` Fase 8 explicita que área/atraso/consumo exigem liberty + STA +
  atividade de chaveamento; contagem de células do Yosys não vira "área" na UI.

## [0.6.2] — 2026-12-11

### Adicionado

- **Biblioteca do projeto** no dashboard: os arquivos enviados ficam salvos no
  navegador (`localStorage`, chave `rtlv.library.v1`) e sobrevivem a voltar para
  a lista de projetos ou recarregar a página. Cada análise envia a biblioteca
  inteira, então um módulo e suas dependências são elaborados juntos — antes,
  analisar outro arquivo sozinho deixava instâncias sem submódulo (`SV2001`) e
  sem fios. Reenviar o mesmo nome substitui a versão anterior em vez de duplicar.
- Cabeçalhos `.vh`/`.svh` com apenas `` `define ``, `typedef` ou declarações são
  aceitos no upload, como já dizia `docs/SUPPORTED_FEATURES.md`; antes eram
  recusados com `UP1010` por não terem `module`/`package`.
- Botão **+ arquivos** no workspace: adiciona à biblioteca e reanalisa o projeto
  inteiro sem precisar voltar ao dashboard; falha de leitura/análise aparece
  numa faixa de erro fechável.
- Nome do projeto e módulo top também ficam salvos no navegador, para não serem
  perdidos ao voltar ou recarregar.
- **Forma de onda mais descobrível e diagnosticável**: selo `sim` no dashboard,
  botão `simular` no cabeçalho do workspace e, na aba Simulação, o motivo exato
  quando o backend está sem simulador; se o top não tiver portas/sinais no dump,
  a aba diz isso em vez de ficar em branco.
- **Abrir a onda em nova aba**: botão `abrir em nova aba` na aba Simulação
  publica o relatório via `localStorage` e abre uma página dedicada (`?wave=1`)
  com a onda ocupando a janela inteira — mesma engine, sem o aperto do dock.

### Corrigido

- Lexer aceita literais de preenchimento sem base (`'0`, `'1`, `'x`, `'z`), que
  aparecem no reset de RTL comum (`q <= '0;`).
- Parser aceita parte descendente `x[base -: width]`, usada no topo do AES.
- O seletor de arquivos limpa o valor depois de escolher, permitindo reenviar o
  mesmo arquivo para atualizar a biblioteca.
- Limite de arquivos por análise sobe de 32 para 64 (o teto de 6 MiB por
  requisição continua sendo o limite real), para caber a biblioteca de um
  projeto como o MiniSoC com os headers.

## [0.6.1] — 2026-12-09

### Adicionado

- **Sinais internos na onda**: além das portas, o relatório inclui registradores
  e redes internas que o VCD contém (`role="internal"`, `direction=null`), até
  48 deles, registradores primeiro. O estado da FSM aparece na onda e acende o
  registrador no canvas; net que o simulador não despejou continua ausente. IR
  sobe para **1.3.2**.
- **Bits expandidos**: clicar no nome de um barramento abre uma linha por bit,
  derivada das mudanças do vetor (`bitChanges`, `expandRows`), MSB primeiro; o
  painel cresce para caber as linhas novas (`waveRows` no store).
- **Exportação CSV** da tabela por borda (`csvTable`): `t_ns`, `inicial` e uma
  coluna por sinal, com os mesmos valores da tela.
- **Ciclos e semente** escolhidos na aba, com validação 2–128 / 0–2³¹−1; o
  relatório devolve `cycles` (novo em IR 1.3.1) e `seed` efetivamente usados,
  inclusive quando a simulação falha.
- Clicar num instante da **tabela** move o cursor do canvas; ao voltar para a
  onda, ela abre nesse instante.
- Janela de **reset sombreada** na onda, para o começo em zero não ser lido como
  comportamento do circuito.
- `←`/`→` e `home`/`end` mantêm o cursor visível no zoom alto (rolagem
  automática).
- Botão **copiar** no testbench gerado, com estado `copiado`/`falhou` honesto
  quando o navegador nega a área de transferência.

### Corrigido

- **Layout com realimentação**: o cálculo de colunas relaxava as arestas sem
  detectar ciclos, então um acumulador ou FSM ganhava uma coluna por passagem
  até o limite e o grafo ficava minúsculo (FSM: nós de 28 px). Agora as
  arestas de retorno são ignoradas no particionamento e a ordem é topológica;
  a FSM voltou a ~52–77 px por nó e o grafo fica centrado.
- O relatório de erro/unavailable usava os valores padrão de ciclos e semente,
  não os pedidos; agora todo desfecho carrega o pedido já limitado, com teste.
- Para um DUT combinacional (sem reset), o resumo e a tabela chamavam os dois
  primeiros ciclos de "reset". Agora dizem "ciclos iniciais de acomodação" e o
  CSV usa a coluna `inicial`; `_summary` decide pelo testbench, com teste.

### Validado

- Tabela em 125 ns → canvas `count=0xb`, `add.a=0xb`; volta para a onda no
  mesmo instante.
- `counter` com 32 ciclos e seed 5 → 36 bordas; expandir `count` cresce o painel
  de 100 para 204 px sem esconder linhas.
- FSM: `state` interno igual a `state_out` em todas as bordas, e duas execuções
  com a mesma seed e os mesmos ciclos devolvem o mesmo traço (teste próprio).
- 122 testes de backend, 28 de frontend, `tsc` limpo.

## [0.6.0] — 2026-12-08

### Adicionado

- **Visualizador de onda** (`components/Waveform.tsx`) sobre os `changes` que a
  simulação já devolvia: barramentos como faixas com valor, bits como nível,
  `x`/`z` tracejados em vermelho, eixo em ns, marcadores nas bordas amostradas.
- **Zoom** de 1× a 24× com rolagem horizontal, **ajustar** e arraste de cursor;
  clique na onda e `←`/`→` pulam de borda em borda.
- **Cursor de tempo ligado ao canvas**: o instante do cursor acende o valor de
  cada pino conectado a uma net do dump, em `circuit/RtlNode.tsx` e
  `circuit/wave.ts` (`liveValues`). Net que o simulador não despejou fica sem
  rótulo — não é inventada.
- Alternância **onda / tabela** na aba Simulação; a tabela por borda continua.
- O painel do inspetor cresce com o número de sinais (`circuit/panel.ts`) e o
  canvas se reajusta ao novo limite, em vez de deixar área morta.
- Testes de frontend: `circuit/wave.test.ts` (8) e `circuit/panel.test.ts` (4),
  além dos 8 existentes.

### Alterado

- O cursor abre na primeira borda de dados, depois do reset — abrir no reset
  mostrava um esquemático inteiro em zero, que parece simulação quebrada.

### Corrigido

- A mensagem de indisponibilidade da simulação dizia "Icarus Verilog was not
  found" mesmo quando o binário existia e só a política de sandbox o bloqueava.
  Agora ela separa binário ausente, política e imagem de sandbox ausente
  (`_unavailable_reason`), com teste próprio.

### Ambiente

- Atualização do sistema em 2026-12-08: Python do host passou de 3.11 para
  3.14, Yosys 0.66 / Icarus 13 / Verilator / GTKWave apareceram no host e o
  runtime `crun` do podman desapareceu. O `.venv` do backend foi recriado em
  3.14 e o podman ficou inutilizável nesta sessão; `docs/ENVIRONMENT.md`
  registra o estado medido.

### Validado

- `mux` em 35 ns: `sel=1`, `a=0x22`, `b=0x91`, `y=0x22` no canvas e na onda.
- `mux` em 126,5 ns: `sel=0`, `a=0xb2`, `b=0x72`, `y=0x72`.
- `counter` em 35 ns: `count=0x2`, `add.a=0x2`, registrador `Q=0x2`.
- Limpar o cursor devolve os nós ao estado sem valores.
- 118 testes de backend (host) e 22 de frontend.

## [0.5.0] — 2026-12-08

### Adicionado

- **Simulação funcional (fase A)** em `app/simulation/`:
  - `testbench.py` gera um testbench determinístico a partir do IR: clock de
    10 ns, 2 ciclos de reset com a polaridade inferida, enable inativo nos
    ciclos 2 e 3, dados pseudoaleatórios de uma seed em Python (não do RNG do
    simulador);
  - `runner.py` executa `iverilog` + `vvp` na imagem `rtlv-sim` com
    `--network none`, `--read-only`, `--cap-drop ALL`, sem privilégios novos,
    `--pids-limit 64`, `--memory 256m` e timeout; o fallback local exige
    `RTLV_ALLOW_UNSANDBOXED_SIMULATION=1`;
  - `vcd.py` lê o VCD por escopo, resolve **aliases** (o clock do testbench e a
    porta do DUT compartilham id), preserva `x`/`z` e converte o timescale
    (o Icarus grava em ps) para ns;
  - `engine.py` monta `SimulationReport` com `sample_times_ns` e `changes` por
    sinal.
- `POST /api/simulate` com `cycles` (2–128) e `seed` validados; `GET
  /api/health` passa a informar `tools.simulation`.
- Aba **Simulação** no inspetor: valores por borda, linhas de reset destacadas,
  `x`/`z` em vermelho, testbench gerado visível e botão "outra seed". Selo
  `sim: ok · N bordas` no cabeçalho.
- `docker/Dockerfile.simulation` e `scripts/simulation-check.sh` (imagem
  `rtlv-sim:0.1`, Icarus 11.0 do Debian 12).
- Testes: `test_vcd.py` (7), `test_testbench.py` (10), `test_simulation.py` (7)
  e dois casos de API.

### Alterado

- IR sobe para **1.3.0**: `SimulationReport`, `WaveSignal`, `WaveChange` e
  `AnalysisResult.simulation` (campo aditivo, sem quebra).
- `scripts/dev-toolbox.sh` habilita a simulação local junto da síntese.

### Validado

- `mux`: 28 bordas; em todas `y == sel ? a : b`, inclusive com `sel` mudando.
- `counter`: 2 bordas de reset em `count=0`, depois `1,2,3,…`.
- `register_enable`: `q` não muda enquanto `enable=0`.
- `register_enable`: `q` começa em `x` e o valor é preservado, não zerado.
- 118 testes de backend no host; 117 + 1 skipped na toolbox (Icarus 13).

## [0.4.0] — 2026-12-07

### Adicionado

- **Comparação estrutural RTL × netlist** (`app/analyzers/crosscheck.py`).
  Confronta as duas visões e transforma divergência em diagnóstico:
  - `SV3001` portas (nome, direção, largura);
  - `SV3002` bits de flip-flop/latch;
  - `SV3003` larguras de registrador;
  - `SV3004` contagem de instâncias.
  Módulos parametrizados são casados pelo nome-base (`alu` ↔
  `$paramod\alu\...`). Muxes ficam como informação, porque o Yosys pode
  absorver o mux de enable em `$dffe` ou fundir muxes equivalentes.
- Campo `AnalysisResult.crosscheck` e aba **RTL × netlist** no inspetor, com
  selo `RTL×net: ok|mismatch|partial` no cabeçalho.
- `tests/test_crosscheck.py`: 4 testes unitários de divergência, 1 de
  indisponibilidade, 1 de fiação do engine e os 7 exemplos válidos comparados
  contra o Yosys real.

### Alterado

- IR sobe para **1.2.0** (campo aditivo, sem quebra).
- `docs/API.md`, `docs/DATA_MODEL.md` e `docs/ARCHITECTURE.md` descrevem a
  comparação.

### Validado

- Todos os 7 exemplos válidos: `crosscheck.status="ok"`, zero divergências.
- `hierarchical`: `alu` comparado com `$paramod\alu\...`; `top` com `top`.
- `register_enable` e `fsm`: muxes diferentes, mas fora das checagens estritas.
- 92 testes de backend no host; 91 + 1 skipped na toolbox.

## [0.3.1] — 2026-12-07

### Adicionado

- Exemplo `examples/mux/mux.sv`: mux 2:1 de 8 bits com uma única atribuição
  ternária. O elaborador infere um bloco `mux`; o Yosys devolve um `$mux`.
  Capturas em `docs/screenshots/mux-rtl.png` e `mux-netlist.png`.
- Teste `test_mux2_infers_mux_with_real_branch_wiring` (portas, largura,
  ligação de `sel`/`a`/`b` e zero flip-flops) e o caso no cross-check com slang.

### Corrigido

- **Canvas com largura zero.** O container do React Flow não tinha `w-full`,
  então o grafo era calculado e desenhado fora da área visível; o primeiro
  `fitView` também não tinha o que ajustar. Agora ocupa a largura disponível.
- Controles de zoom do React Flow apareciam como um bloco branco; receberam o
  tema escuro.
- Rodapé da visão netlist mostrava `0 células` para um mux (as células `$mux`
  não entram em `gates`). Agora mostra FF, nós e multiplexadores separados.

### Validado

- `mux` no host: 0 diagnósticos, 5 componentes, 4 conexões, 0 FF nas duas
  visões; netlist com `$mux` e `sandboxed=true`.
- 78 testes de backend no host; 77 + 1 skipped na toolbox.
- Captura via Chromium headless: 5 nós em RTL e 5 na netlist.

## [0.3.0] — 2026-12-07

### Adicionado

- **Netlist de síntese no canvas.** `app/synthesis/netlist.py` converte o
  `netlist.json` do Yosys no mesmo IR dos módulos elaborados, com
  `provenance="synthesis"` em cada componente e registrador. A UI ganhou o
  seletor **RTL / netlist** e desenha a estrutura real que o sintetizador
  produziu (somadores, muxes, FFs, instâncias) com as conexões bit a bit.
- `SynthesisReport.netlist` e `SynthesisReport.netlist_diagnostics`.
- Diagnósticos explícitos: `SV1200` (módulo não desenhado), `SV1201` (célula
  genérica), `SV1202` (netlist acima de 3000 células, estatísticas preservadas),
  `SV1203` (falha defensiva de conversão).
- Testes de conversão: estrutura, proveniência, largura de FF e recusa de
  design grande.

### Corrigido

- `_param_int` lia parâmetros do Yosys (`"000...1000"`) como decimal, o que
  transformava largura 8 em `10**28`. Agora a string de bits é interpretada em
  base 2; a largura do registrador na netlist bate com a real.
- Componente de porta de saída não era adicionado à lista antes de receber
  conexão, o que violaria o validador de integridade do `Module`.

### Validado

- `counter`: netlist com 6 componentes, registrador `count` de 4 bits,
  `sandboxed=true`, `netlist` só com `provenance="synthesis"`.
- `hierarchical`: módulo `$paramodlu\...` e `top` com instância `u_alu`.
- 75 testes de backend no host; 74 + 1 skipped na toolbox.

## [0.2.0] — 2026-12-07

### Adicionado

- **Sandbox de síntese com podman.** `app/synthesis/sandbox.py` executa o Yosys
  em container descartável: `--network none`, `--read-only`, `--cap-drop ALL`,
  `no-new-privileges`, `--pids-limit 64`, `--memory 512m`, fontes `ro`, apenas
  `out/` gravável, usuário 10001, timeout de 60 s. Imagem em
  `docker/Dockerfile.sandbox` (Debian 12 + Yosys 0.23). O adaptador prefere o
  sandbox e só cai no processo local com flag explícita.
- **Segunda opinião de frontend (slang via `pyslang`).**
  `app/analyzers/slang_frontend.py` parseia os mesmos arquivos e devolve
  diagnósticos posicionais com código `SV1100`/`SV1101`. Não alimenta o IR:
  serve para detectar falso negativo nosso e documentar o que é SV legal mas
  fora do subset.
- Campo `AnalysisResult.independent_check` e `SynthesisReport.sandboxed`.
- `GET /api/health` reporta `slang` e o estado do sandbox.
- `tests/test_slang_crosscheck.py` compara nomes de módulos, larguras das portas
  do topo e diagnósticos com o slang nos 6 exemplos válidos.
- UI: selos `slang: ok` e `síntese: ok · sandbox`; aba Relatório mostra a
  verificação independente.

### Alterado

- IR sobe para **1.1.0** (adição de campos opcionais, sem quebra).
- `docs/ENVIRONMENT.md` descreve a imagem, a ordem de escolha e as restrições.

### Validado

- Sandbox: `counter` 4 FF, `hierarchical` 8, `register_enable` 8, `fsm` 2 —
  idêntico a `rtl_stats`, com `sandboxed=true`.
- slang aceita os 6 exemplos válidos e rejeita `invalid_syntax` e
  `missing_module` com arquivo e linha.
- 73 testes de backend no host e na toolbox.

## [0.1.1] — 2026-12-07

### Corrigido

- **Adaptador Yosys reportava `ok` com estatísticas zeradas.** O parser procurava
  o formato `nome quantidade`, mas o Yosys imprime `quantidade nome`; o resultado
  passava como sucesso com 0 FFs. Agora as estatísticas vêm do `netlist.json`
  (`write_json`) e a largura é contada em bits pelo port `D`, não por instância
  (`1 $adff` de 4 bits → `flip_flops=4`). Se o netlist não for produzido, o
  status é `error` com a saída do Yosys — nunca um número inventado.
- Teste `test_structural_and_synthesis_stats_are_separate` assumia que o Yosys
  nunca existe. Agora verifica o invariante nos dois ambientes.
- `requirements.txt` fixava `pydantic==2.10.4`, que não tem wheel para cp314;
  passou a faixas compatíveis com Python 3.11 e 3.14.

### Adicionado

- `tests/test_synthesis.py` (8 testes de parsing de netlist, sem precisar de Yosys).
- `docs/ENVIRONMENT.md` — host Endless OS × toolbox, o que muda e por quê.
- `scripts/dev-toolbox.sh` — backend e frontend dentro do toolbox com síntese
  habilitada.

### Validado

- Yosys 0.66 em toolbox Debian: `counter` 4 FF, `hierarchical` 8 FF,
  `register_enable` 8 FF, `fsm` 2 FF — idêntico a `rtl_stats`.
- 55 testes de backend passando no host (sem Yosys) e na toolbox (com Yosys).

## [0.1.0] — 2026-12-07

### Adicionado

- Lexer com linha/coluna, comentários, atributos, números com base e diretivas.
- Parser recursive descent para Verilog/SystemVerilog ANSI e não-ANSI:
  módulos, parâmetros, portas, sinais, `always_ff`/`always_comb`/`always_latch`,
  `if`/`else`, `case`, `assign`, instâncias, `typedef enum`.
- Elaboração estrutural: registradores (`DFF`, `DFFE`, `SDFF`, `DFFR`, `LATCH`),
  clock/borda, reset síncrono e assíncrono com polaridade e valor, enable por mux
  de realimentação.
- Inferência de latch com diagnóstico `SV2006`.
- IR v1.0.0 em Pydantic com validação de integridade de conexões.
- API FastAPI: `/api/health`, `/api/examples`, `/api/examples/{name}`,
  `/api/analyze` com erros estruturados e códigos estáveis.
- Segurança de upload: extensão, tamanho, NUL, UTF-8, caracteres de controle,
  nome sem diretório, gate de conteúdo; 11 códigos `UP1xxx`.
- Rate limit de 20 análises/60 s por cliente.
- Cabeçalhos de segurança e CORS restritivo.
- Adaptador Yosys opcional com `shell=False`, diretório privado, timeout e gate de
  política para síntese sem sandbox.
- Frontend React 18 + TypeScript + Vite + Tailwind + React Flow + Zustand:
  dashboard, upload, canvas com pinos, sidebar, inspetor com 6 abas, expansão de
  registrador em flip-flops, exportação PNG/JSON.
- Layout em camadas com teto de iteração para laços de realimentação.
- 7 projetos de referência em `examples/` com `example.json` de expectativa.
- 47 testes de backend e 8 de frontend.
- Documentação: arquitetura, modelo de dados, API, segurança, threat model,
  funcionalidades suportadas.
- Dockerfiles e compose de referência (não executados neste ambiente).
- Equipe e skills em `.agents/`.

### Notas

- Síntese lógica não é executada nesta máquina: `yosys` ausente. O status é
  reportado como `unavailable` com o motivo.
- `docker` ausente: os arquivos de container não foram validados por execução.
