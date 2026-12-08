# Segurança

Princípio: **todo RTL enviado é hostil**. A aplicação lê o texto com código próprio
e, quando executa uma ferramenta externa, ela roda dentro de um container sem
rede e sem acesso ao host.

## 1. Superfície de ataque atual

| Componente | Executa código do usuário? |
|---|---|
| Lexer/parser/elaborador (Python puro) | não — apenas lê texto |
| Upload e validação | não |
| Frontend React | não — renderiza JSON estruturado |
| Adaptador Yosys | só no container; fora dele, bloqueado por política |
| Simulador Icarus | só no container; fora dele, bloqueado por política |

Verilog é Turing-completo: um `always` sem atraso entra em loop infinito e
`$fopen`/`$system` alcançam o sistema de arquivos e o shell. Por isso a simulação
tem a mesma fronteira da síntese, e não uma mais fraca.

Isso é deliberado: sem container nesta máquina, a única forma honesta de rodar um
sintetizador seria fora de isolamento. Então ele fica desligado.

## 2. Controles implementados

### Upload (`app/security/uploads.py`)

- extensão em lista fechada (`.v .sv .vh .svh`), comparação após lowercase;
- rejeição de nome com qualquer componente de diretório (`UP1003`) — neutraliza
  path traversal e nomes absolutos Windows;
- NUL no nome (`UP1001`) e no conteúdo (`UP1007`);
- limite por arquivo (2 MiB) e por requisição (6 MiB), aplicados na leitura
  incremental (`read(max+1)`);
- UTF-8 estrito; qualquer falha → `UP1008`;
- rejeição de caracteres de controle (`UP1009`);
- gate de conteúdo (`UP1010`) — nunca substitui o parser, só evita lixo óbvio;
- arquivos permanecem em memória; nenhum é escrito em disco.

### Processo externo (`app/synthesis/yosys.py`)

- caminho preferido: `app/synthesis/sandbox.py` executa o Yosys em container
  (`--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`,
  `--pids-limit 64`, `--memory 512m`, fontes `ro`, só `out/` gravável,
  usuário 10001, timeout de 60 s). RTL hostil nunca toca o host;
- fallback local, quando a imagem não existe:
  - `subprocess.run([...], shell=False)` com lista de argumentos;
  - diretório temporário privado (`tempfile.TemporaryDirectory`);
  - nomes de arquivo internos gerados (`src0.sv`), nunca o nome do usuário;
  - `env` mínimo (`PATH` fixo) — sem herdar segredos do processo;
  - timeout de 30 s;
  - dupla condição para executar: binário presente **e**
    `RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1`.

Nota sobre toolbox (Endless OS): o container compartilha a rede do host e monta
`$HOME` com escrita, então ele resolve instalação de pacote, **não** isolamento.
Habilitar a síntese ali só é aceitável para RTL próprio, em máquina local.

### API

- CORS restritivo, sem credenciais;
- limite de 20 análises/60 s por cliente (memória limitada a 4096 chaves);
- `Content-Length` acima do limite é rejeitado antes do parse;
- cabeçalhos `nosniff`, `DENY`, `no-referrer`, `no-store`;
- erros de validação retornam código estável + mensagem, sem stack trace;
- nome de exemplo restrito a `[A-Za-z0-9_-]` na rota `/api/examples/{name}`.

### Simulação (`app/simulation/`)

- imagem própria `rtlv-sim`, construída de `docker/Dockerfile.simulation`
  (Debian 12 + Icarus Verilog), usuário 10001;
- `podman run --rm --network none --read-only --cap-drop ALL
  --security-opt no-new-privileges --pids-limit 64 --memory 256m`,
  fontes `ro`, só `out/` gravável, `tmpfs` em `/tmp`;
- o script executado dentro do container é gerado pela aplicação e não contém
  entrada do usuário — nomes de arquivo são `srcN.sv`/`tb.sv`;
- o VCD é checado por tamanho (8 MiB) **antes** de ser lido e parseado;
- timeout de 25 s no host, além do timeout da rota;
- fallback local (`RTLV_ALLOW_UNSANDBOXED_SIMULATION=1`) reservado a toolbox
  confiável, exatamente como na síntese.

### Limites de recurso

200 módulos, 20 000 linhas, 32 arquivos, timeout de análise de 20 s. Profundidade de
recursão do parser é finita; `RecursionError` vira diagnóstico `SV1009`.

## 3. Riscos residuais e o que falta

| Risco | Estado | Mitigação planejada |
|---|---|---|
| DoS por entrada patológica (parser quadrático) | parcial — limites de tamanho/aninhamento | fuzz contínuo e orçamento de tokens |
| Execução de EDA sem sandbox | **resolvido no host**: podman com rede desligada, rootfs read-only, sem caps | validar as imagens em CI e fixar o digest |
| Simulação com loop infinito | timeout de 25 s + `--pids-limit` + memória limitada | orçamento de eventos por simulação |
| Ausência de autenticação | aceitável em uso local | token de sessão para deploy multiusuário |
| Rate limit em memória | por processo | Redis/limiter de borda |
| Dependências vulneráveis | não auditado nesta sessão | `pip-audit`, `npm audit`, SBOM em CI |
| Imagem de sandbox desatualizada | Yosys 0.23 do Debian 12 | rebuild periódico e digest fixado |
| Armazenamento de projeto | não existe | persistência com escopo por usuário |

Nenhum desses riscos é mascarado na interface: o relatório declara o que não rodou.

## 4. Regras para contribuição

1. Não use `shell=True`, `os.system`, `eval`, `exec` com entrada externa.
2. Não escreva upload em disco sem nome gerado e diretório privado.
3. Não concatene string em comando; use lista de argumentos.
4. Não devolva stack trace ao cliente.
5. Não adicione dependência sem justificativa e versão fixada.
6. Não habilite síntese nem simulação sem isolamento.
7. Nunca interpole entrada do usuário em script executado no container.

## 5. Verificação

```bash
cd backend && .venv/bin/python -m pytest tests/test_security.py -q
cd backend && .venv/bin/python -m pytest tests/test_api.py -q
```

Casos cobertos: traversal Unix/Windows, NUL, extensão, vazio, binário, Latin-1,
controle, oversize, conteúdo não-RTL, cabeçalhos e limite de corpo.
