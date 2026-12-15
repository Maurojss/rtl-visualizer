# Funcionalidades suportadas

Este documento existe para que a ferramenta não prometa o que não entrega. Se um
construto não está aqui, ele deve produzir diagnóstico — não interpretação
silenciosa.

## Suportado

### Arquivos

`.v`, `.sv`, `.vh`, `.svh`. Headers são aceitos como texto inerte: um fragmento
sem `module` não é expandido (não há pré-processador) e vira um diagnóstico
`info` (`SV1004`), não um erro. Múltiplos arquivos por análise, com instâncias
resolvidas entre eles. A UI guarda a biblioteca do projeto no navegador e envia
todos os arquivos juntos.

### Módulos e portas

- `module` / `endmodule`, com `#(parameter …)` ou `parameter`/`localparam` no corpo;
- portas ANSI (`input logic [7:0] d`) e não-ANSI (`input [7:0] d;`);
- `input`, `output`, `inout` (inout é declarado, mas não conectado em instância);
- vetores empacotados `[msb:lsb]`, com expressões constantes e parâmetros
  (ex.: `[W-1:0]`), `signed`.

### Declarações

`logic`, `reg`, `wire`, `bit`, `integer`; múltiplos nomes por declaração;
tipos definidos por `typedef` (largura herdada do `[msb:lsb]` do typedef).

### Blocos sequenciais

- `always_ff @(posedge clk)` e `always @(posedge clk)`;
- `always_ff @(posedge clk or posedge reset)` (reset assíncrono);
- `negedge` em clock e em reset;
- `@(posedge clk, posedge reset)` — vírgula também é aceita;
- `if`/`else`, `case`/`endcase`, `casez`, `casex`, `default`;
- atribuição não bloqueante `<=` e bloqueante `=`.

Inferências:

| Situação no RTL | Resultado |
|---|---|
| alvo com borda, sem reset | `DFF` |
| `if (en) q <= d;` sem else | `DFFE` + mux de retenção |
| reset no primeiro `if`, presente na sensibilidade | `DFFR`/`DFFS`, `asynchronous` |
| `if (rst) q <= C; else q <= d;` só com clock | `SDFF`, `synchronous` |
| `if (!rst_n) …` | polaridade `negative` |
| valor literal no reset | `reset.value` (ex.: `4'b0000`) |

### Blocos combinacionais

- `always_comb`, `always_latch`;
- `assign` contínuo;
- atribuição dentro de `always` sem borda (com aviso `SV2010`).

### Expressões

- aritméticas `+ - * / %`, unárias `- + ~ !`;
- bit a bit `& | ^ ~^ ^~`;
- lógicas `&& || !`;
- comparações `== != === !== < <= > >=`;
- deslocamentos `<< >> <<< >>>`;
- reduções `& | ^` em contexto unário;
- ternário `?:`;
- concatenação `{a, b}` e replicação `{N{a}}`;
- seleção de bit `x[i]` e parte `x[msb:lsb]`, `x[base +: width]` e
  `x[base -: width]`;
- constantes com base (`8'hFF`, `4'b0000`, `'d5`) e literais de preenchimento
  sem base (`'0`, `'1`, `'x`, `'z`);
- rótulos de `enum` como constantes.

### Loops e `generate`

- `for (int i = 0; i < N; i++)` dentro de `always_ff` / `always_comb` é
  **desenrolado** na elaboração quando `N` é constante (parâmetro,
  `localparam` ou literal) e o passo é `i++`, `i--`, `i += k`, `i -= k` ou
  `i = i + k`. `q[i] <= d[i]` vira seleção de bit constante, e o registro
  (ou concatenação combinacional) sai com a largura correta;
- `generate for`, com ou sem a palavra `generate` e com `genvar` ou variável
  de laço, instancia o corpo uma vez por valor, com nomes `bloco[k].inst`;
  `assign y[i] = …` por bit é reunido no vetor `y`;
- o limite é **256 iterações**. Laço com limite não constante, passo que não
  avança ou mais de 256 iterações gera o aviso `SV2018` e **não** é
  desenrolado — nunca há laço infinito silencioso.

### Instanciação

- `mod u_inst (...)` e `mod #(.P(v)) u_inst (...)`;
- conexão por nome `.porta(sinal)` e posicional `(sinal)`;
- hierarquia: direção e largura dos pinos vêm da declaração do submódulo;
- saída do submódulo dirige rede local (`alu_y`).

### Canvas / esquemático

- o layout inicial é automático: colunas por dependência da esquerda para a
  direita e, dentro da coluna, `input` → `register` → lógica → `output`;
- qualquer nó pode ser **arrastado livremente**; a posição fica salva por
  módulo (separada entre RTL e netlist) e sobrevive a seleção, expansão de
  registrador e nova análise;
- **reorganizar** descarta as posições salvas daquele módulo e volta ao layout
  automático; **ajustar** só reenquadra a vista;
- posições ficam no `localStorage` do navegador (`rtlv.positions.v1`), não no
  servidor.

## Simulação (fase A)

O simulador roda o código real com um testbench gerado. O que o gerador cobre:

| Item | Comportamento |
|---|---|
| clock | porta de clock inferida dos registradores; senão `clk`/`clock`/`ck`… |
| reset | sincronismo e polaridade vindos do registrador; 2 ciclos ativos |
| enable | polaridade do registrador; inativo nos ciclos 2 e 3 |
| dados | valor pseudoaleatório por ciclo, de uma semente fixa em Python |
| módulo sem clock | testbench ainda gera uma grade de amostragem própria |
| saída | valor por borda de subida, com `x`/`z` preservados |

Na aba **Simulação** os dados aparecem de duas formas, sobre o mesmo
`SimulationReport`:

| Visão | Comportamento |
|---|---|
| onda | barramentos como faixa com valor, bits como nível, `x`/`z` tracejado; zoom 1–24×, cursor arrastável, `←`/`→` por borda, janela de reset sombreada, barramento expandido bit a bit |
| tabela | uma linha por borda amostrada, com reset destacado; clicar num instante move o cursor do canvas; exportação CSV |
| controles | ciclos (2–128) e semente escolhidos antes de simular; o relatório devolve os dois valores efetivamente usados |
| interno | registradores e redes internas do dump entram na onda e no canvas (`role=internal`); sem dump, sem rótulo |
| canvas | o cursor acende o valor de cada pino ligado a uma net do dump; net não despejada fica sem rótulo |

O que ele **não** faz, e a interface diz:

- não conhece protocolo, handshake, endereço, opcode ou memória inicial;
- não aceita testbench do usuário (fase seguinte);
- não modela atraso de célula nem SDF — é simulação funcional, não temporal;
- não prova o circuito: exercita um estímulo e mostra o que aconteceu.

## Não suportado (diagnóstico explícito)

| Construto | Comportamento |
|---|---|
| `generate if` / `generate case` | erro de parsing |
| `function` / `task` | erro de parsing |
| `interface` / `modport` | erro de parsing |
| `package` / `import` | erro de parsing |
| `struct` / `union` | não interpretado como agregado |
| `while` / `repeat` / `forever` em `always` | erro de parsing |
| `for` com limite não constante | aviso `SV2018`, laço não desenrolado |
| blocos `initial` / `final` | erro (`SV1002`) |
| `#delay`, `wait`, `fork/join` | não suportado |
| atribuição com inicializador na declaração | erro de parsing |
| `inout` conectado em instância | `SV2017` |
| instância com expressão no lugar de rede | `SV2016` |
| pré-processador (`ifdef`, `define`, `include`) | não expandido |

## Aproximações conscientes

Estas não são bugs escondidos; são escolhas documentadas:

1. **Largura de expressão**: usa o máximo das larguras dos operandos, não a
   propagação exata de *bit-width* de um sintetizador.
2. **`case` com múltiplos rótulos** (`A, B:`): a condição estrutural usa o
   primeiro rótulo; o mux gerado representa o ramo, não a lista completa.
3. **`casez`/`casex`**: tratados como igualdade simples (`==`).
4. **`typedef` sem faixa**: largura 1; se o tipo tiver faixa, ela é usada.
5. **Blocos `always` com atribuição a bits individuais** do mesmo vetor por
   caminhos diferentes: o vetor é tratado como um todo.
6. **Hierarquia**: a instância é um componente; o interior do submódulo é
   visualizado trocando o módulo na barra lateral, não expandido no mesmo canvas.

## Métricas

`rtl_stats` conta bits de FF/latch, operadores, muxes, módulos, sinais e conexões.
Não é área, não é LUT, não é timing.
