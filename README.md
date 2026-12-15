# ARA 678 · Supervisor de Automações

![Demonstração do ARA 678](assets/demo.gif)

<img src="assets/logo.svg" width="96" alt="Logo: parede de monitores de uma sala de monitoramento">

**Saúde de todos os fluxos vigiada num painel só — a sala de monitoramento das suas automações, sem sair da sua máquina.**

O ARA 678 recebe os registros locais de execuções dos seus fluxos
(backup, sincronizações, relatórios, importações…), calcula a saúde de
cada um e mostra tudo numa parede de monitores estilo CFTV: um monitor
por fluxo, com REC piscando, as últimas execuções em barras, LED de
estado e a fita da impressora de alertas na mesa de controle. É uma
ferramenta local e determinística em Python (só biblioteca padrão,
zero dependências): nada é enviado para nuvem nenhuma.

## O que ele faz

- **Saúde por fluxo** — taxa de sucesso, falhas nas últimas 24 h,
  falhas consecutivas no fim da série, duração média, **p95**
  (posto mais próximo) e máxima, última execução, horas desde a última
  e **tendência** (taxa da segunda metade × primeira, em pontos
  percentuais: melhorando / estável / piorando).
- **Estados** — `saudável`, `atenção`, `degradado` ou `parado`, a
  partir de limites configuráveis (padrão: parado se sem execução há
  mais de 24 h; lento se o p95 passa de 300 s).
- **Alertas** — fluxo **degradado** (sucesso abaixo de 80%),
  **parado** (sem execução recente), **lento demais** (p95 acima do
  limite) e **falha repetida** (3+ falhas consecutivas), com
  severidade `atenção`/`crítico`.
- **Ranking de problemáticos com score explicável** — 0 a 100,
  composto por taxa de falha (até 40), falhas consecutivas (até 25),
  tempo parado (até 20) e lentidão do p95 (até 15); cada ponto vem
  com o motivo escrito, e a soma dos motivos é o score.
- **Segredos mascarados** — `token=…`, `password: …`, `Bearer …`,
  credenciais em URL e chaves `sk-…` nas mensagens de erro viram
  `••••` em qualquer saída.
- **Data de referência injetável** — o “agora” dos cálculos de
  recência vem do campo `referencia` da entrada (ou de
  `--referencia`); sem ela, usa a execução mais recente. O relógio
  real nunca entra, então o mesmo arquivo sempre gera o mesmo painel.

## Demonstração (valores conferidos)

A demo embutida é offline, com dados fictícios fixos e referência
`2026-12-15T12:00:00-03:00` — os mesmos registros de
[`exemplo/execucoes.json`](exemplo/execucoes.json):

```console
$ ./bin/ara678 demo
```

Resultado conferido: **6 fluxos, 36 execuções, sucesso geral de
77,8%** — 2 saudáveis (`backup-diario`, `limpeza-temporarios`),
1 em atenção (`importacao-planilha`, 100% de sucesso mas p95 de
1040 s), 2 degradados e 1 parado, com **6 alertas (3 críticos)**.
O pior do ranking é o `sincroniza-estoque` (**score 45,0** = 25,0
pela taxa de sucesso de 37,5% + 20,0 pelas 4 falhas consecutivas;
o último erro sai com `token=••••`), seguido do `relatorio-semanal`
parado há 122,3 h (**score 38,3**). O `notificacoes-email` segue
degradado (75,0%), mas a tendência é de melhora: **+50 pp** entre as
metades da série.

![Interface: sala de monitoramento com parede de monitores CFTV](assets/print.png)

![Gráfico da demo: taxa de sucesso por fluxo](assets/grafico.svg)

## Formato de entrada

```json
{
  "referencia": "2026-12-15T12:00:00-03:00",
  "execucoes": [
    {"fluxo": "backup-diario", "inicio": "2026-12-15T02:00:00-03:00",
     "duracao_s": 125, "status": "sucesso"},
    {"fluxo": "sincroniza-estoque", "inicio": "2026-12-15T11:00:00-03:00",
     "duracao_s": 59, "status": "falha", "erro": "HTTP 502 token=segredo"}
  ]
}
```

`status` aceita `sucesso`/`falha` (e sinônimos como `ok`/`erro`);
`duracao_s` também pode vir como `duracao`. Entradas inválidas
(campo faltando, data quebrada, duração negativa, status
desconhecido) são recusadas com mensagem clara.

## Como rodar

Pré-requisito: Python 3.10+. Sem dependências externas.

```bash
./bin/ara678 demo                                   # simulação local offline
./bin/ara678 painel exemplo/execucoes.json          # painel do seu arquivo
./bin/ara678 painel execucoes.json --referencia 2026-12-15T12:00:00-03:00 \
    --limite-parado-h 48 --limite-lento-s 600
./bin/ara678 grafico                                # regenera assets/grafico.svg
./bin/ara678 serve                                  # http://127.0.0.1:6780
./bin/ara678 --version
./bin/ara678 --help
```

## Interface web

`./bin/ara678 serve` sobe a sala de monitoramento em
**http://127.0.0.1:6780** (somente localhost): parede de monitores
CFTV com bisel, um monitor por fluxo (mini gráfico de barras das
últimas execuções, REC piscando, timestamp da última execução, LED de
estado), mesa de controle com a fita da impressora de alertas e um
campo para colar o JSON de execuções — ao analisar, os monitores
redesenham na hora, sem sair da máquina.

API JSON local:

| Rota | O que devolve |
|---|---|
| `GET /api/health` | `{"ok": true, "agente": "ara678", "porta": 6780}` |
| `GET /api/demo` | o painel completo da demo (simulação local rotulada) |
| `POST /api/painel` | corpo no formato de entrada acima → resumo, saúde por fluxo, ranking e alertas |

## Testes

```bash
make test    # unittest: saúde, p95, alertas, ranking, mascaramento,
             # entradas inválidas, demo/gráfico determinísticos, CLI e servidor
make check   # testes + demo + painel no exemplo + grafico byte a byte
make assets  # regenera print.png e demo.gif (PIL, só para os assets)
```

São 24 testes, 100% offline.

## Privacidade

Local e privado por construção: os registros são lidos do seu disco
ou colados na página, a interface escuta só em `127.0.0.1`, não há
rede externa, contas nem telemetria — e segredos que apareçam nas
mensagens de erro são mascarados antes de qualquer saída.

## Licença

MIT — Copyright (c) 2026 allyxzs. Veja [LICENSE](LICENSE).
