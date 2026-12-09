# Modelo de dados — IR v1.3.2

Contrato entre análise, API e interface. Implementado em
`backend/app/models/ir.py`. Versão reportada em `AnalysisResult.ir_version`.

## 1. Envelope

```json
{
  "ir_version": "1.3.2",
  "project": { "name": "counter", "top_module": "counter", "files": ["counter.sv"] },
  "modules": [ ... ],
  "diagnostics": [ ... ],
  "rtl_stats": { ... },
  "synthesis": { ... },
  "independent_check": { ... },
  "crosscheck": { ... }
}
```

`rtl_stats` e `synthesis.stats` são deliberadamente separados. O primeiro descreve
a elaboração estrutural; o segundo só é preenchido por um sintetizador real.

`synthesis.netlist` contém módulos no mesmo formato da seção 2, mas com
`provenance="synthesis"` em componentes e registradores. É uma visão paralela:
o campo `modules` do envelope continua sendo exclusivamente a elaboração RTL.
Quando a netlist excede 3000 células, `netlist` fica vazio e
`netlist_diagnostics` explica o motivo (`SV1202`).

## 2. Módulo

```jsonc
{
  "name": "counter",
  "parameters": {},
  "ports":    [ { "name": "clk", "direction": "input", "width": 1,
                  "signed": false, "type_name": "logic", "source": {...} } ],
  "signals":  [ { "id": "counter.clk", "name": "clk", "kind": "port", "width": 1 } ],
  "registers":[ ... ],
  "components":[ ... ],
  "connections":[ ... ],
  "instances":[ ... ],
  "diagnostics": [],
  "source": { "file": "counter.sv", "line": 1 }
}
```

Invariantes validados na construção:

- todo `component.id` é único no módulo;
- toda conexão aponta para componente existente;
- todo pino referenciado existe no componente.

## 3. Registrador

```json
{
  "id": "counter.count",
  "module": "counter",
  "name": "count",
  "width": 4,
  "ff_type": "DFFR",
  "clock": "clk",
  "clock_edge": "posedge",
  "reset": { "signal": "reset", "type": "asynchronous",
             "polarity": "positive", "value": "4'b0000" },
  "enable": null,
  "update_condition": null,
  "source": { "file": "counter.sv", "line": 7 },
  "provenance": "rtl-elaboration"
}
```

`ff_type`: `DFF | DFFE | SDFF | DFFR | DFFS | DFFSR | LATCH`.
`provenance`: `rtl-elaboration | synthesis | technology-mapping`.

Em `synthesis.netlist`, `ff_type` vem da célula real do Yosys (`$dff`, `$adff`,
`$dffe`, `$sdff`, latch). `clock`, `reset` e `enable` são lidos dos pinos e
parâmetros da célula (`CLK_POLARITY`, `ARST_POLARITY`, ...); se o pino não
existir, o campo fica nulo em vez de ser inventado.

## 4. Componente

```json
{
  "id": "counter.$op1",
  "kind": "add",
  "name": "add",
  "width": 4,
  "ports": [
    { "name": "a", "direction": "input",  "width": 4 },
    { "name": "b", "direction": "input",  "width": 4 },
    { "name": "y", "direction": "output", "width": 4 }
  ],
  "props": { "op": "+" },
  "source": { "file": "counter.sv", "line": 7 },
  "provenance": "rtl-elaboration"
}
```

`kind` possíveis:
`input, output, register, const, instance, add, sub, mul, div, mod, neg, not, lnot,
and, or, xor, nand, nor, xnor, land, lor, eq, ne, lt, le, gt, ge, shl, shr,
reduce_and, reduce_or, reduce_xor, mux, concat, slice`.

Convenção de pinos:

| kind | entradas | saída |
|---|---|---|
| `input` | — | `out` |
| `output` | `in` | — |
| `register` | `D`, `CLK`, `RST`, `EN` | `Q` |
| binário | `a`, `b` | `y` |
| `mux` | `sel`, `a`, `b` | `y` |
| `concat` | `in0..inN` | `y` |
| `slice` | `a` | `y` |

Semântica do mux: `y = sel ? a : b`.

## 5. Conexão

```json
{
  "id": "counter.$c1",
  "src": { "component": "counter.$op1", "pin": "y" },
  "dst": { "component": "counter.count", "pin": "D" },
  "net": "count",
  "width": 4
}
```

## 6. Instância

```json
{
  "id": "top.$inst.u_alu",
  "module": "alu",
  "name": "u_alu",
  "port_map": { "a": "a", "b": "b", "op": "op", "y": "alu_y" }
}
```

## 7. Diagnóstico

```json
{
  "severity": "error",
  "code": "SV2001",
  "message": "module 'missing_block' instantiated as 'u_missing' was not found...",
  "file": "top.sv",
  "line": 5,
  "column": 5
}
```

Códigos atuais:

| Código | Significado |
|---|---|
| `SV1001` | erro léxico |
| `SV1002` | erro sintático |
| `SV1009` | aninhamento profundo demais |
| `SV2001` | módulo instanciado inexistente |
| `SV2002` | sinal usado e não declarado |
| `SV2003` | múltiplos drivers no mesmo sinal |
| `SV2004` | operador/expressão não suportada |
| `SV2005` | atribuição a sinal não declarado |
| `SV2006` | latch inferido |
| `SV2010` | bloco `always` sem evento de borda |
| `SV2011` | nenhum caminho de dados após remover reset |
| `SV2012` | alvo de atribuição inválido |
| `SV2013` | rede lida e nunca dirigida |
| `SV2014` | saída nunca dirigida |
| `SV2015` | registrador dirigido por mais de um bloco |
| `SV2016` | conexão de instância não suportada |
| `SV2017` | porta `inout` não suportada |
| `SV3001` | portas divergem entre RTL e netlist |
| `SV3002` | bits de flip-flop ou latch divergem |
| `SV3003` | larguras de registrador divergem |
| `SV3004` | contagem de instâncias diverge |
| `SV4002` | o testbench gerado ou as fontes não compilaram |
| `SV4003` | o simulador não iniciou |
| `SV4004` | dump sem nenhuma borda de clock |
| `SV4005` | porta ausente no dump (mostrada como desconhecida) |
| `SV4010` | limites de análise excedidos antes de simular |
| `SV4011` | não foi possível determinar o módulo topo |
| `SV2101` | módulo duplicado |
| `SV2102` | top module pedido não existe |
| `SV2103` | múltiplos candidatos a top |
| `UP1xxx` | rejeição de upload (ver SECURITY) |

## 8. Estatísticas

```json
{
  "flip_flops": 4, "latches": 0, "gates": 1, "multiplexers": 0,
  "modules": 1, "signals": 3, "internal_nets": 6
}
```

`flip_flops` e `latches` contam **bits**, não instâncias.

## 10. Comparação RTL × netlist

```json
{
  "status": "ok",
  "summary": "1 module(s) compared against the Yosys netlist, 0 divergence(s)",
  "compared_modules": 1,
  "skipped_modules": 0,
  "items": [
    {
      "module": "counter", "check": "ports",
      "label": "Portas (nome, direção, largura)",
      "rtl": "3 porta(s)", "netlist": "3 porta(s)",
      "status": "ok", "detail": null
    }
  ],
  "diagnostics": []
}
```

`status`: `ok | mismatch | partial | unavailable`. `items[].status`:
`ok | mismatch | info | skipped`.

Checagens **estritas** (uma divergência vira diagnóstico `SV3001`–`SV3004`):

- presença do módulo topo na netlist (módulos parametrizados são casados pelo
  nome-base, ex. `alu` ↔ `$paramod\alu\...`);
- portas: nome, direção e largura;
- bits de flip-flop e de latch;
- larguras de registrador (nomes não são estáveis após otimização);
- número de instâncias de submódulo.

**Informativas**, nunca tratadas como bug: contagem de muxes. O Yosys pode
absorver o mux de enable dentro de um `$dffe` ou fundir muxes equivalentes.

## 11. Simulação

```json
{
  "tool": "iverilog",
  "version": "Icarus Verilog version 11.0 (stable) ()",
  "status": "ok",
  "sandboxed": true,
  "module": "mux2",
  "clock": null,
  "reset": null,
  "enable": null,
  "period_ns": 10,
  "reset_cycles": 2,
  "cycles": 10,
  "seed": 1,
  "stimulus": "auto",
  "simulated_ns": 270,
  "sample_times_ns": [5, 15, 25, 35],
  "signals": [
    {
      "name": "y", "width": 8, "direction": "output", "role": "output",
      "changes": [
        { "t": 0, "bits": "00000000", "hex": "00" },
        { "t": 30, "bits": "00100010", "hex": "22" }
      ]
    }
  ],
  "testbench": "`timescale 1ns / 1ps\n...",
  "diagnostics": []
}
```

`signals` traz primeiro as portas e depois os sinais internos que o simulador
realmente despejou (registradores antes das redes). Um sinal interno tem
`role="internal"` e `direction=null` — ele não é uma porta, e o modelo não finge
que é. Net sem mudança no dump não entra: o canvas a mantém sem rótulo.

`signals[].changes` é a lista de mudanças do VCD, não uma amostra por ciclo:
`sample_times_ns` define a grade (bordas de subida do clock do testbench) e o
valor em cada borda é a última mudança em `t <= borda`. `reset_cycles` são os
primeiros ciclos antes do estímulo de dados; quando `reset` é `null` (DUT
combinacional) eles são acomodação, não reset, e o `message` diz isso. Bits `x`/`z` são
preservados em `bits`; nesse caso `hex` é `null` — nunca zero.

`stimulus="auto"` é uma promessa: o testbench só conhece portas, larguras e o
clock/reset/enable inferidos. Ele não conhece o protocolo do circuito.

`cycles` é o número de ciclos de dados que o testbench realmente dirigiu, para
o consumidor não ter de deduzi-lo de `sample_times_ns`. `1.3.1` só acrescentou
esse campo; nada mudou de significado.

`status`: `ok | unavailable | error`. Sem simulador, `unavailable` com o motivo.
`SimulationReport` é devolvido por `POST /api/simulate` como corpo próprio — a
análise estrutural nunca inventa onda e o envelope de `/api/analyze` não o
contém.

## 9. Compatibilidade

`ir_version` segue semver. Mudança que quebra o consumidor incrementa o major; o
frontend exibe a versão recebida no workspace.
