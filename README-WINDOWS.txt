RTL Visualizer - pacote portatil para Windows (zero instalacao)
===============================================================

Nao precisa instalar Python nem Node.js: o pacote ja inclui o runtime
Python 3.12 embutido (pasta python\), as dependencias e o frontend compilado.

Para abrir:
  - Duplo clique em "iniciar.bat"
    Sobe o servidor local e abre a interface no navegador padrao (Edge).

Pronto. Primeira execucao abre em alguns segundos; nao usa internet.

Observacoes:
  - Mantenha a janela preta aberta enquanto usa; feche-a para encerrar.
  - Se o Windows pedir confirmacao do SmartScreen, clique em
    "Mais informacoes" -> "Executar assim mesmo" (o pacote nao e assinado).
  - O pacote foi feito para Windows 10/11 64 bits (x64).

Recursos opcionais (Yosys / Icarus Verilog) nao vem incluidos: sem eles a
analise, o esquematico e os exemplos funcionam normalmente, e sintese/simulacao
aparecem como "unavailable" com o motivo.
