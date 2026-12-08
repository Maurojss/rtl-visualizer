# Threat model (STRIDE)

Ativo principal: o host que roda a análise. Ativo secundário: o código RTL do
usuário (propriedade intelectual, não deve vazar entre projetos).

Premissa: o usuário pode ser hostil; o RTL é sempre não confiável.

| # | Categoria | Ameaça | Prob. | Impacto | Controle atual | Estado |
|---|---|---|---|---|---|---|
| 1 | Spoofing | Cliente forja `X-Forwarded-For` para burlar rate limit | Média | Baixo | chave limitada a 64 chars; limite por processo | parcial |
| 2 | Spoofing | Falso `Content-Type` em upload | Alta | Baixo | validação por extensão + UTF-8 + gate de conteúdo | coberto |
| 3 | Tampering | Path traversal no nome do arquivo (`../../etc/…`) | Alta | Alto | rejeição de qualquer componente de diretório | coberto |
| 4 | Tampering | Zip Slip | N/A | — | não há upload de arquivo compactado | fora de escopo |
| 5 | Tampering | RTL tenta alterar comando de ferramenta externa | Média | Crítico | nenhuma string do RTL vira comando; `shell=False`; nomes internos `srcN` | coberto |
| 6 | Repudiation | Usuário nega ter enviado um projeto | Baixa | Baixo | sem persistência (não há histórico a contestar) | N/A |
| 7 | Information disclosure | Vazamento de arquivos internos via `include` | Média | Alto | `include` é texto inerte; nenhum include é resolvido | coberto |
| 8 | Information disclosure | Projeto de um usuário visível a outro | Média | Alto | análises não são persistidas; tudo em memória por requisição | coberto |
| 9 | Information disclosure | Mensagem de erro expõe stack trace/paths | Média | Médio | 4xx/5xx com corpo controlado; diagnóstico é do domínio | coberto |
| 10 | Denial of service | Arquivo gigante / muitos arquivos | Alta | Médio | 2 MiB/arquivo, 6 MiB/req, 32 arquivos | coberto |
| 11 | Denial of service | Zip bomb / compressão | Baixa | Alto | sem descompressão | fora de escopo |
| 12 | Denial of service | Parser quadrático com entrada patológica | Média | Médio | 20 000 linhas, 200 módulos, timeout 20 s | parcial |
| 13 | Denial of service | Requisições repetidas | Alta | Médio | 20/60 s por cliente | parcial (por processo) |
| 14 | Elevation of privilege | Execução de binário EDA sem isolamento | Média | Crítico | Yosys e Icarus rodam em containers podman separados: rede desligada, rootfs read-only, sem caps, não-root, limites de pid/memória | coberto quando a imagem existe; fallback local exige flag |
| 14b | Denial of service | RTL com `always` sem atraso trava o simulador | Alta | Médio | timeout de 25 s, `--pids-limit 64`, memória 256m, dump limitado a 8 MiB | coberto |
| 14c | Information disclosure | `$fopen`/`$system` no Verilog lê arquivos ou chama shell | Média | Alto | container sem rede, rootfs read-only, sem caps, script fixo sem entrada do usuário | coberto |
| 15 | Elevation of privilege | Container com privilégio / socket Docker | Baixa | Crítico | sandbox podman sem socket, sem caps, non-root, read-only; compose ainda não executado | sandbox validado; compose não |
| 16 | Tampering | Dependência comprometida (npm/pip) | Média | Alto | versões fixadas; auditoria pendente | parcial |
| 17 | Information disclosure | Segredo em log | Baixa | Médio | nenhum segredo é lido; logs não incluem conteúdo de arquivo | coberto |

## Ativos e fronteiras

```text
[ navegador ] --HTTP--> [ FastAPI ] --in-process--> [ lexer/parser/elaborador ]
                              │
                              └── podman --> [ container: yosys ]
                                              network none · read-only · no caps
```

Fronteira 1: navegador → API (CORS, limites, validação).
Fronteira 2: API → container de síntese (rede desligada, filesystem read-only).
Fronteira 3: API → sistema de arquivos (não há escrita de upload).

## Cenários priorizados

1. **RTL malicioso tentando virar comando.** Não há caminho: o parser nunca chama
   processo e o adaptador Yosys recebe apenas nomes gerados.
2. **Upload usado para ler arquivos do host.** Nomes com diretório são rejeitados;
   nada é escrito; `include` não é resolvido.
3. **Negação de serviço barata.** Limites antes do parse e timeout; ainda falta
   teste de fuzz contínuo.

## Fora de escopo declarado

- multiusuário com autenticação;
- isolamento em produção via compose (o sandbox podman foi validado no host;
  o compose ainda não foi executado);
- persistência de projetos.
