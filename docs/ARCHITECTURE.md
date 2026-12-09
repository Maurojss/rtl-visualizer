# Arquitetura

## 1. Princípio central

O sistema separa quatro coisas que costumam ser confundidas:

1. **Código RTL** — o texto enviado.
2. **RTL elaborado** — estrutura derivada por este projeto (registradores,
   operadores, rede). Produzida sempre, com rastreabilidade.
3. **Netlist sintetizada** — só existe se um sintetizador real rodar.
4. **Mapeamento tecnológico** — não implementado, e nenhum número finge sê-lo.

A UI marca a origem de cada número (`provenance`), e o relatório de síntese tem
estado `ok | unavailable | error`.

## 2. Fluxo

```text
upload (multipart)
   │
   ├─ security/uploads.py     extensão, tamanho, NUL, UTF-8, controle, conteúdo
   │
   ├─ analyzers/lexer.py      tokens com linha/coluna (comentários, atributos,
   │                          diretivas, números com base, strings)
   │
   ├─ analyzers/parser.py     recursive descent → AST
   │                          módulo, portas ANSI, params, declarações,
   │                          always_ff/always_comb/always_latch, if/else,
   │                          case, assign, instâncias, typedef enum
   │
   ├─ analyzers/elaborate.py  AST → IR
   │                          · classifica reset (async/sync, polaridade, valor)
   │                          · detecta enable pelo mux de realimentação
   │                          · detecta latch por atribuição incompleta
   │                          · abaixa expressões em operadores (add, sub, mux…)
   │                          · resolve redes → conexões pin-a-pin
   │
   ├─ analyzers/engine.py     orquestra arquivos, duplicatas, top module,
   │                          estatísticas RTL, limites
   │
   ├─ analyzers/crosscheck.py RTL × netlist: portas, FFs, larguras, instâncias
   │
   ├─ simulation/testbench.py gera estímulo (clock, reset, enable, dados)
   ├─ simulation/runner.py    Icarus num container (ou local, opt-in)
   ├─ simulation/vcd.py       VCD -> changes por sinal
   ├─ simulation/engine.py    orquestra e monta SimulationReport
   │
   ├─ synthesis/yosys.py      opcional; se ausente ou bloqueado → unavailable
   │                          · prefere o sandbox podman
   ├─ synthesis/sandbox.py    container descartável (sem rede, rootfs ro)
   └─ synthesis/netlist.py    netlist.json → IR com provenance="synthesis"
```

## 3. Por que um elaborador próprio

O produto precisa funcionar sem EDA instalado. Depender do Yosys tornaria a
análise estrutural não executável e, pior, forçaria números inventados. Por isso
a elaboração RTL é própria; o Yosys é uma segunda visão opcional, e só entra
quando roda de verdade (hoje em container podman). A escolha foi implementar o
subconjunto que dá para defender com teste:

- parser real (não regex) com diagnóstico posicional;
- inferência baseada na *forma do bloco*, não no nome da variável;
- semântica explícita para reset, enable e latch.

O adaptador Yosys prefere o container podman (rede desligada, rootfs read-only,
sem caps). Se a imagem não existir, o caminho local usa `subprocess` sem `shell`,
diretório temporário privado e timeout, e só roda se o binário existir **e** se a
política permitir síntese sem sandbox (`RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1`).

## 4. Regras de inferência

### Registrador

Um sinal é registrador quando é alvo de atribuição dentro de bloco com evento de
borda (`always_ff`, ou `always @(posedge/negedge …)`). `logic` fora desse contexto
é rede combinacional, não registrador.

### Clock e reset

- primeira borda da lista de sensibilidade → clock e sua borda;
- segunda borda → reset assíncrono;
- o `if` de reset tem de ser o primeiro nível do bloco para ser classificado como
  assíncrono;
- `if (rst) q <= C; else q <= D;` dentro de bloco só com clock → reset síncrono;
- polaridade vem da forma da condição (`if (!rst_n)` → negativa);
- valor de reset é o literal atribuído (`4'b0000`).

### Enable

`if (en) q <= d;` sem `else`, em bloco clockado, produz `DFFE` e um mux de
realimentação no caminho D — não um "enable" decorativo.

### Latch

Bloco combinacional com atribuição não coberta em todos os caminhos produz
`LATCH` e diagnóstico `SV2006`.

## 5. Grafo

Cada componente tem `id`, `kind`, `width`, `ports` (nome, direção, largura) e
`props`. Conexões ligam `src(component, pin) → dst(component, pin)` com o nome da
rede. O validador do `Module` recusa conexão para componente ou pino inexistente.

Layout no frontend: camadas por caminho mais longo, com teto de iteração para
quebrar laços de realimentação; saídas forçadas na coluna final.

O frontend não guarda estado derivado do servidor além do necessário:

| Arquivo | Papel |
|---|---|
| `components/CircuitPanel.tsx` | React Flow, exportação PNG, selo de cursor |
| `components/Inspector.tsx` | abas (propriedades, registradores, sinais, código, diagnósticos, relatório, RTL × netlist, simulação) |
| `components/Waveform.tsx` | onda em SVG: zoom, cursor, navegação por borda, bits expandidos, janela de reset |
| `circuit/layout.ts` | IR → nós e arestas, colunas e pinos; arestas de retorno não contam para a coluna |
| `circuit/wave.ts` | leitura da onda: valor em `t`, formatação, ticks, snap, linhas por bit, CSV |
| `circuit/panel.ts` | altura do dock do inspetor em função das linhas visíveis (sinais + bits) |

O cursor da onda é estado de UI (`cursorNs` na store): `Waveform` escreve, a
tabela também (clicar num instante) e `RtlNode` lê e mostra o valor de cada pino
cuja net existe no dump. `waveRows` publica quantas linhas estão desenhadas
(sinais + bits expandidos) para o dock crescer sem esconder a onda. Nada disso
volta para o servidor; a mesma `SimulationReport` serve às duas visões.

## 6. Decisões

| Decisão | Motivo |
|---|---|
| IR em Pydantic com validação no modelo | contrato único entre backend e UI |
| IDs determinísticos (`modulo.sinal`) | diff entre duas análises |
| Diagnósticos com código estável (`SV####`, `UP####`) | testável e traduzível |
| Sem shell em qualquer caminho | elimina injeção de comando por construção |
| Uploads ficam só em memória | sem arquivo temporário para vazar |
| Síntese desligada por padrão mesmo com Yosys presente | falta de sandbox |
| Estatísticas RTL separadas das de síntese | impede número inventado |

## 7. Limites conhecidos

- sem `generate`, `function`/`task`, `interface`, `package`, `struct`, laços;
- `case` com múltiplos rótulos usa o primeiro para a condição estrutural;
- larguras de expressão são aproximadas pelo máximo dos operandos (não é
  propagação de bit-width de síntese);
- instâncias só aceitam conexão por rede simples (`.p(sig)`);
- a simulação mostra valores por borda de clock; o editor de onda
  (zoom, cursor, faixas) é a fase seguinte sobre os mesmos `changes`;
- o testbench automático não conhece protocolo, handshake nem memória inicial;
- não há temporização pós-síntese, apenas simulação funcional do RTL.
