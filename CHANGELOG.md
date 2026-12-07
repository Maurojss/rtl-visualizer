# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), semver.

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
