# API

Base: `http://127.0.0.1:8000`. O frontend fala com `/api` via proxy do Vite.

## GET /api/health

```bash
curl -s http://127.0.0.1:8000/api/health
```

```json
{
  "status": "ok",
  "service": "rtl-visualizer",
  "version": "0.1.0",
  "limits": {
    "max_file_bytes": 2097152,
    "max_request_bytes": 6291456,
    "max_files": 32,
    "max_modules": 200,
    "max_source_lines": 20000
  },
  "tools": {
    "yosys": {
      "tool": "yosys", "available": true, "path": null, "version": null,
      "sandbox": { "tool": "podman", "available": true,
                    "image": "rtlv-yosys:0.1", "image_present": true,
                    "ready": true }
    },
    "slang": { "tool": "slang", "available": true, "version": "12.2.0" },
    "simulation": {
      "tool": "iverilog", "available": true, "podman": true,
      "image": "rtlv-sim:0.1", "image_present": true,
      "local_binary": null, "unsandboxed_allowed": false
    }
  }
}
```

## GET /api/examples

Lista os projetos de referência de `examples/`.

```json
{ "examples": [ { "name": "counter", "top_module": "counter",
                  "files": ["counter.sv"],
                  "description": "4-bit counter with asynchronous reset..." } ] }
```

## GET /api/examples/{name}

Retorna o texto dos arquivos do exemplo. Nome restrito a `[A-Za-z0-9_-]`.

## POST /api/analyze

`multipart/form-data`:

| Campo | Tipo | Obrigatório | Padrão |
|---|---|---|---|
| `files` | arquivo(s) | sim | — |
| `project_name` | texto | não | `untitled` |
| `top_module` | texto | não | detectado |
| `run_synthesis` | `true/false` | não | `true` |

```bash
curl -s -F "files=@examples/counter/counter.sv" \
     -F "project_name=counter-demo" \
     -F "top_module=counter" \
     http://127.0.0.1:8000/api/analyze | python3 -m json.tool
```

Resposta 200 — trecho:

```json
{
  "ir_version": "1.3.1",
  "project": { "name": "counter-demo", "top_module": "counter", "files": ["counter.sv"] },
  "modules": [{
    "name": "counter",
    "registers": [{
      "name": "count", "width": 4, "ff_type": "DFFR",
      "clock": "clk", "clock_edge": "posedge",
      "reset": { "signal": "reset", "type": "asynchronous", "polarity": "positive",
                 "value": "4'b0000" }
    }],
    "components": [ ... ],
    "connections": [ ... ]
  }],
  "rtl_stats": { "flip_flops": 4, "gates": 1, ... },
  "synthesis": { "tool": "yosys", "status": "ok", "available": true,
                 "sandboxed": true, "version": "Yosys 0.23 ...",
                 "stats": { "flip_flops": 4, "gates": 1, ... },
                 "netlist": [ { "name": "counter", "components": [ ... ],
                                "connections": [ ... ], "registers": [ ... ] } ],
                 "netlist_diagnostics": [] },
  "independent_check": { "tool": "slang", "version": "12.2.0",
                          "status": "ok", "diagnostics": [] },
  "crosscheck": {
    "status": "ok",
    "summary": "1 module(s) compared against the Yosys netlist, 0 divergence(s)",
    "compared_modules": 1, "skipped_modules": 0,
    "items": [
      { "module": "counter", "check": "flip_flops",
        "label": "Flip-flops (bits)", "rtl": "4", "netlist": "4",
        "status": "ok", "detail": null }
    ],
    "diagnostics": []
  }
}
```

`synthesis.netlist` é a estrutura da netlist que o Yosys escreveu, convertida
para o mesmo IR dos módulos elaborados. Todos os componentes e conexões trazem
`provenance="synthesis"`; nada é misturado com `modules`. Se a netlist passar de
3000 células, o campo volta vazio e `netlist_diagnostics` traz `SV1202` (as
estatísticas continuam válidas). `SV1200`/`SV1201` indicam módulo/célula que não
pôde ser desenhado, nunca um palpite.

`crosscheck` compara a elaboração RTL com a netlist sintetizada. Divergência de
portas, bits de FF/latch, larguras de registrador ou instâncias gera `SV3001`–
`SV3004` em `diagnostics` (e também em `AnalysisResult.diagnostics`). Muxes são
informativos. Sem síntese, `status="unavailable"` — nunca um “ok” inventado.

### Erros

| HTTP | Quando | Corpo |
|---|---|---|
| 400 | sem arquivos, upload ilegível, nome inválido | `{"detail": {...}}` |
| 413 | arquivo/requisição/contagem acima do limite | `{"detail": {...}}` |
| 415 | extensão não permitida, conteúdo não textual | `{"detail": {"code","message"}}` |
| 422 | conteúdo não parece RTL | `{"detail": {"code":"UP1010","message":...}}` |
| 429 | mais de 20 análises por 60 s por cliente | `{"detail": {...}}` |
| 504 | análise excedeu 20 s | `{"detail": "analysis timed out"}` |
| 500 | falha inesperada (não esperada em uso normal) | `{"detail": "Internal Server Error"}` |

Erros de *design* (sintaxe inválida, módulo ausente) **não** são HTTP 4xx: a
requisição foi processada e o resultado traz `diagnostics` com severidade
`error`. Isso permite mostrar o diagnóstico junto do código na interface.

### Regras de validação de upload

- extensão em `.v .sv .vh .svh`;
- arquivo não vazio;
- até 2 MiB por arquivo e 6 MiB por requisição;
- até 32 arquivos;
- UTF-8 válido, sem NUL, sem caracteres de controle;
- precisa conter `module`/`package`/`interface` no início de linha;
- nome de arquivo sem componentes de diretório.

## POST /api/simulate

Simula as fontes com **estímulo automático** e devolve a onda como
`SimulationReport` (VCD já convertido para `changes` por sinal).

```bash
curl -s -F "files=@examples/mux/mux.sv" \
     -F "cycles=24" -F "seed=1" \
     http://127.0.0.1:8000/api/simulate | python3 -m json.tool
```

| Campo | Padrão | Regra |
|---|---|---|
| `files` | — | mesmas regras de upload do `/api/analyze` |
| `top_module` | inferido | precisa existir |
| `cycles` | 24 | 2–128 |
| `seed` | 1 | 0–2³¹−1 |
| `project_name` | `untitled` | truncado e sanitizado |

Resposta: `status` `ok | unavailable | error`, `sample_times_ns`, `signals[]`
com `changes[]` (`t`, `bits`, `hex`), `testbench` gerado e `diagnostics`.
`unavailable` quando não há Icarus nem a imagem `rtlv-sim`; o motivo vem em
`message`. Efeitos colaterais: nenhum — o simulador roda num container sem rede,
com rootfs read-only, e o dump é limitado em bytes antes de ser lido.

## CORS

Origens permitidas: `RTLV_CORS_ORIGINS` (padrão
`http://localhost:5173,http://127.0.0.1:5173`). Sem credenciais.

## Cabeçalhos de resposta

`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, `Cache-Control: no-store`.

## Variáveis de ambiente

| Variável | Efeito |
|---|---|
| `RTLV_CORS_ORIGINS` | lista separada por vírgula |
| `RTLV_MAX_FILE_BYTES` / `RTLV_MAX_REQUEST_BYTES` | limites |
| `RTLV_MAX_FILES` / `RTLV_MAX_MODULES` / `RTLV_MAX_SOURCE_LINES` | limites |
| `RTLV_ANALYSIS_TIMEOUT` | segundos |
| `RTLV_YOSYS_BIN` | caminho explícito do yosys |
| `RTLV_ALLOW_UNSANDBOXED_SYNTHESIS` | `1` habilita yosys fora de container |
| `RTLV_ALLOW_UNSANDBOXED_SIMULATION` | `1` habilita Icarus fora de container |
| `RTLV_IVERILOG_BIN` | caminho explícito do iverilog |
| `RTLV_SIM_IMAGE` | imagem do sandbox de simulação (`rtlv-sim:0.1`) |
| `RTLV_SIM_TIMEOUT` | segundos para a simulação isolada |
| `RTLV_MAX_VCD_BYTES` | teto do dump antes de parsear (8 MiB) |
