# Changelog

## 1.0.0 — 2026-12-15

- Primeira versão do ARA 678 Supervisor de Automações: painel de saúde
  de fluxos a partir de registros locais de execuções (taxa de sucesso,
  falhas recentes/consecutivas, duração média/p95, última execução e
  tendência), alertas de fluxo degradado, parado, lento e com falha
  repetida, e ranking de problemáticos com score explicável.
- Interface web em 127.0.0.1:6780 como sala de monitoramento com parede
  de monitores CFTV; colar JSON de execuções redesenha os monitores.
- Demo determinística offline com dados fictícios fixos e data de
  referência injetável; segredos em mensagens de erro mascarados.
  Sem rede externa, só biblioteca padrão do Python.
