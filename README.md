# RTL Visualizer

Plataforma de análise e visualização de circuitos digitais a partir de código
Verilog / SystemVerilog. O código RTL é analisado sintaticamente, elaborado em uma
representação estrutural própria (registradores, operadores, rede de conexões) e
exibido como esquemático navegável.

Estado: **MVP funcional** — análise RTL, inferência de registradores, esquemático
estrutural e inspetor. A síntese lógica é opcional e honestamente reportada.

---

## O que este projeto faz (e o que não faz)

Faz:

- valida e lê arquivos `.v`, `.sv`, `.vh`, `.svh`;
- mantém uma **biblioteca do projeto** no navegador (`localStorage`): os arquivos
  ficam salvos entre análises e a biblioteca inteira é enviada junta, para que
  módulos e submódulos sejam elaborados juntos;
- tokeniza e faz parsing recursivo (sem regex sobre o código como mecanismo de análise);
- identifica módulos, portas, sinais, parâmetros e instâncias;
- infere registradores com largura, clock, borda, reset (sync/async, polaridade,
  valor) e enable;
- distingue lógica combinacional de sequencial e sinaliza latches inferidos;
- constrói o grafo estrutural (somadores, comparadores, muxes, portas, constantes)
  com conexões pin-a-pin e rastreabilidade até a linha do código;
- renderiza tudo em React Flow, com inspeção, tabela de registradores, código-fonte
  e relatório de estatísticas; os nós podem ser arrastados e a posição fica salva
  por módulo, com **reorganizar** para voltar ao layout automático;
- navega com busca de arquivos/módulos, salto de diagnóstico para a linha exata
  e filtro de sinais na forma de onda;
- quando o `pyslang` está instalado, roda um **segundo parser independente** sobre
  os mesmos arquivos e mostra onde ele discorda;
- quando a imagem de sandbox existe, roda o Yosys **dentro de um container**
  (`--network none`, rootfs read-only, sem capabilities) e reporta a netlist real;
- alterna o canvas entre o **RTL elaborado** e a **netlist sintetizada**, com
  conexões bit a bit e proveniência marcada, para comparar as duas visões;
- **confronta automaticamente** as duas visões: portas, bits de FF/latch,
  larguras de registrador e instâncias; divergência vira diagnóstico, não
  silêncio;
- **simula** o código com o Icarus Verilog num container isolado, usando um
  testbench automático (clock, reset e estímulo determinístico), e mostra os
  valores por borda de clock.

Não faz (ainda), e o produto diz isso na interface:

- não sintetiza sem um sintetizador instalado — o relatório de síntese aparece como
  `unavailable`, com o motivo;
- não estima área, LUTs ou frequência;
- não executa código do usuário fora de um container: síntese e simulação rodam
  em sandbox sem rede, com rootfs read-only e sem capabilities; sem ele, o
  recurso aparece como `unavailable`, com o motivo;
- não suporta `generate if`/`case`, `function`/`task`, `interface`, `package`
  ou `struct` (o parser devolve diagnóstico, não silêncio). `for` com limite
  constante e `generate for` são desenrolados e aparecem no circuito.

Lista completa em [`docs/SUPPORTED_FEATURES.md`](docs/SUPPORTED_FEATURES.md).

---

## Requisitos

- Python 3.11+
- Node.js 20+
- (opcional) Yosys, apenas para o adaptador de síntese

Verificado nesta máquina: Python 3.11.2, Node 26, npm 11. Ausentes: `yosys`,
`verilator`, `slang`, `surelog`, `docker`.

---

## Subir o projeto

Terminal 1 — backend:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-optional.txt   # pyslang (opcional)
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Terminal 2 — frontend:

```bash
cd frontend
npm install
npm run dev
```

Abra <http://localhost:5173>. O Vite faz proxy de `/api` para `127.0.0.1:8000`.

Sem a imagem de sandbox construída, síntese e simulação aparecem como
`unavailable` — de propósito. Para rodar as duas localmente com o seu próprio
RTL (máquina confiável, sem isolamento):

```bash
RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1 \
RTLV_ALLOW_UNSANDBOXED_SIMULATION=1 \
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Para parar: `Ctrl+C` em cada terminal ou, se algum ficou em segundo plano,

```bash
./scripts/stop.sh            # encerra API e UI deste checkout
./scripts/stop.sh --dry-run  # mostra os pids sem encerrar
```

O script casa pela linha de comando dentro deste diretório, não pela porta —
dentro de um user namespace o `ss` não consegue dizer qual pid tem o socket, e
um kill por porta poderia atingir outro projeto.

### No Windows

Duplo clique em `iniciar.bat` (interface no navegador) ou
`iniciar-desktop.bat` (janela nativa com `pywebview`). O `.exe` Windows é
gerado com `scripts\windows\build.ps1` ou pelo workflow
`.github/workflows/build-windows.yml`. Passo a passo completo em
[`docs/WINDOWS.md`](docs/WINDOWS.md).

### Em Endless OS, dentro de um toolbox

O `/usr` do host é somente leitura, então as ferramentas de EDA ficam num
container. Nesta máquina já existe um com Yosys 0.66, Verilator 5.048, Icarus
13 e GTKWave:

```bash
./scripts/dev-toolbox.sh    # backend :8000 + frontend :5173, síntese habilitada
```

Detalhes, diferenças de interpretador e o aviso de que **toolbox não é sandbox
de segurança**: [`docs/ENVIRONMENT.md`](docs/ENVIRONMENT.md).

### Exemplo: um mux 2:1

`examples/mux/mux.sv` é um multiplexador de 8 bits reduzido a uma linha:

```systemverilog
module mux2 #(parameter W = 8) (
    input  logic [W-1:0] a,
    input  logic [W-1:0] b,
    input  logic         sel,
    output logic [W-1:0] y
);
    assign y = sel ? a : b;
endmodule
```

O mesmo circuito nas duas visões do produto:

| RTL elaborado | Netlist do Yosys |
|---|---|
| ![mux no canvas RTL](docs/screenshots/mux-rtl.png) | ![mux na netlist](docs/screenshots/mux-netlist.png) |

E a aba que prova que as duas visões concordam:

![comparação RTL × netlist](docs/screenshots/mux-crosscheck.png)

### Simulação: comportamento, não só estrutura

O botão **Simular** (aba *Simulação*) roda o Icarus Verilog dentro do container
`rtlv-sim`, com um testbench gerado a partir das portas e do clock/reset/enable
que o elaborador inferiu. O estímulo é explícito: 10 ns de clock, 2 ciclos de
reset, 24 ciclos de dados pseudoaleatórios a partir de uma semente fixa — o
mesmo código e a mesma semente produzem a mesma onda.

![visualizador de onda com cursor em 35 ns](docs/screenshots/mux-simulation.png)

A onda tem zoom de 1× a 24×, cursor arrastável, navegação por borda com `←`/`→`
(`home`/`end` vão aos extremos) e clique no nome de um barramento para abrir um
nível por bit. O cursor não fica só no painel: ele acende os valores **no
esquemático** — cada pino que carrega uma net do dump mostra o valor naquele
instante, então dá para ver o `sel = 1` escolhendo `a = 0x22` e a saída
`y = 0x22`. Na tabela por borda, clicar num instante move o mesmo cursor; o
painel acompanha e a visão de onda reabre nele. Os primeiros ciclos aparecem
como **reset** quando o DUT tem reset e como **inicial** (acomodação) quando é
combinacional — o relatório não põe no circuito um sinal que ele não tem.

Além das portas, a onda mostra os **sinais internos** que o simulador despejou —
o `state` e o `next_state` de uma FSM aparecem como linhas próprias, e o
registrador correspondente acende no esquemático. O que o dump não contém não é
inventado: a net fica sem rótulo.

O número de ciclos e a semente são escolhidos antes de simular, e o mesmo par
devolve a mesma onda. **CSV** baixa a tabela por borda com `t_ns`, `inicial` e
uma coluna por sinal, exatamente os valores que a tela mostra.

![cursor de tempo ligado ao canvas](docs/screenshots/mux-cursor.png)

No contador a mesma leitura mostra `clk`, `reset` e `count` linha a linha, e o
esquemático acompanha: dois ciclos de reset com `count = 0`, depois `1, 2, 3, …`
a cada borda — o que o esquemático sozinho não mostra.

![contador com reset e contagem](docs/screenshots/counter-simulation.png)

Isso é comportamento real, não uma previsão do elaborador. Também não é prova de
correção: o testbench automático não conhece o protocolo do seu circuito. O
testbench gerado fica visível e copiável na própria aba, e a tabela por borda
continua a um clique, para quem preferir números a gráfico.

Na visão RTL o elaborador próprio infere um bloco `mux` com as três entradas e
uma saída; na visão netlist o Yosys devolve a célula `$mux` real. As duas têm
5 nós e 4 conexões — sem flip-flops, porque um mux é puramente combinacional.

Sem frontend, a API é utilizável direto:

```bash
curl -s -F "files=@examples/counter/counter.sv" \
     -F "project_name=demo" \
     http://127.0.0.1:8000/api/analyze | python3 -m json.tool
```

---

## Testes

```bash
# backend: parser, elaboração, IR, segurança de upload, API
cd backend && .venv/bin/python -m pytest -q

# frontend: layout do grafo
cd frontend && npm run test

# tipos + build de produção
cd frontend && npm run typecheck && npm run build

# ambiente + evidências (rápido; --full também roda tudo acima)
./scripts/env-report.sh --full
```

Estado atual: **132 testes de backend passando, 1 pulado** — o pulado é o da
imagem de sandbox, porque o `podman` do host está sem runtime `crun` hoje. No
frontend, **46 testes** passando. Yosys 0.66 e Icarus 13 estão instalados no
host; a execução isolada continua dependendo da imagem, e a política só libera
execução fora de container com `RTLV_ALLOW_UNSANDBOXED_*=1` num host confiável.

---

## Estrutura

```text
rtl-visualizer/
├── backend/
│   ├── app/
│   │   ├── analyzers/     lexer → parser → elaborador → engine
│   │   ├── api/           rotas HTTP
│   │   ├── core/          configuração e limites
│   │   ├── models/        IR v1 (Pydantic)
│   │   ├── security/      upload e rate limit
│   │   └── synthesis/     adaptador Yosys (opcional, com gate de política)
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── circuit/       layout em camadas + nó customizado
│       ├── components/    sidebar, canvas, inspetor, workspace
│       ├── pages/         dashboard
│       ├── services/      cliente da API
│       ├── store/         estado (zustand)
│       └── types/         contrato do IR
├── examples/              11 casos de referência (8 válidos + 3 inválidos)
├── docs/                  arquitetura, API, modelo de dados, segurança
├── .agents/               papéis e skills da equipe
├── scripts/
└── docker/
```

---

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | fluxo do dado, decisões, limites |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | contrato do IR v1.0.0 |
| [docs/API.md](docs/API.md) | endpoints, erros, exemplos |
| [docs/SECURITY.md](docs/SECURITY.md) | modelo de ameaça e controles |
| [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) | host Endless OS × toolbox, dependências, sandbox |
| [docs/SUPPORTED_FEATURES.md](docs/SUPPORTED_FEATURES.md) | subconjunto aceito |
| [ROADMAP.md](ROADMAP.md) | fases e marcos |
| [TASKS.md](TASKS.md) | trabalho aberto |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | evidências do que está pronto |

---

## Licença

MIT — veja [`LICENSE`](LICENSE). Uso acadêmico, educacional e comercial, sem
garantia de adequação a fluxo de produção.
