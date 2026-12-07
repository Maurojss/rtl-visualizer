# Testes de segurança

Cada caso abaixo é executado por `backend/tests/test_security.py` (validação) ou
`backend/tests/test_api.py` (HTTP). A coluna "resultado" é o comportamento exigido.

## Upload

| Entrada | Esperado | Código |
|---|---|---|
| `../../etc/passwd.v` | rejeitar | `UP1003` |
| `dir/module.v` | rejeitar | `UP1003` |
| `C:\Windows\evil.sv` | rejeitar | `UP1003` |
| `good.sv\x00.txt` | rejeitar | `UP1001` |
| `..` | rejeitar | `UP1002` |
| `payload.py`, `a.txt`, `noext` | rejeitar | `UP1004` / 415 |
| arquivo vazio | rejeitar | `UP1005` |
| `module…\x00\x01` | rejeitar | `UP1007` |
| bytes Latin-1 | rejeitar | `UP1008` |
| `\x07` no corpo | rejeitar | `UP1009` |
| 2 MiB+ | rejeitar | `UP1006` / 413 |
| shell script com extensão `.v` | rejeitar | `UP1010` |
| `` `include "/etc/passwd" `` | aceitar como texto inerte | — |
| comentário UTF-8 | aceitar | — |

## HTTP

| Caso | Esperado |
|---|---|
| `Content-Length` de 10 MiB | 413 antes do parse |
| 33 arquivos | 413 |
| `top_module` inexistente | 200 + diagnóstico `SV2102` |
| RTL com erro de sintaxe | 200 + `SV1002` (nunca 500) |
| extensões permitidas | 200 |
| `/api/examples/..%2F..%2Fetc` | 400/404 |
| resposta padrão | `nosniff`, `DENY`, `no-referrer`, `no-store` |

## Isolamento (verificação manual)

```bash
# 1. o parser não abre arquivos citados no RTL
curl -F "files=@examples/register_8bit/register_8bit.sv" \
     -F 'files=@/dev/stdin;filename=inc.v' \
     http://127.0.0.1:8000/api/analyze
# esperado: '`include' aparece como texto, nenhum acesso a disco

# 2. síntese bloqueada mesmo com yosys presente
RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=0 uvicorn app.main:app --port 8000
# esperado: status "unavailable", mensagem de política

# 3. nenhum arquivo de upload em disco
ls /tmp | grep -i rtlv || echo "nenhum temporário"
```

## O que ainda não é testado automaticamente

- fuzz do parser (Hypothesis) e entradas adversariais de complexidade;
- execução em container e tentativa de escape;
- auditoria de dependências (`pip-audit`, `npm audit`) dentro do CI;
- concorrência sob carga (rate limiter por processo).

Esses itens estão em `TASKS.md`.
