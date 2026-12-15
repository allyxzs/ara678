"""CLI do ARA 678: demo, painel, grafico, serve, --version, --help."""
import argparse
import json
import sys
from pathlib import Path

from . import core
from .server import servir

AJUDA = """ARA 678 · Supervisor de Automações — saúde de todos os fluxos
vigiada num painel só (família ARA 6xx).

Uso: ara678 <comando> [opções]

Comandos:
  demo                          demonstração offline (dados fictícios fixos)
  painel ARQUIVO.json           painel de saúde a partir dos registros
                                de execuções do arquivo
                                [--referencia ISO] [--limite-parado-h N]
                                [--limite-lento-s N]
  grafico [ARQUIVO]             gera assets/grafico.svg (ou o caminho dado)
  serve [--porta N]             sala de monitoramento em 127.0.0.1:6780
  --version / --help

Formato do JSON: {"referencia": "2026-12-15T12:00:00-03:00",
  "execucoes": [{"fluxo": "backup-diario",
                 "inicio": "2026-12-15T02:00:00-03:00",
                 "duracao_s": 125, "status": "sucesso",
                 "erro": "só nas falhas (segredos são mascarados)"}]}

Tudo local e privado: nada sai da máquina, sem rede externa.
"""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("help", "-h", "--help"):
        print(AJUDA)
        return 0
    if argv[0] in ("--version", "version"):
        print(f"ara678 {core.VERSAO}")
        return 0
    comando, resto = argv[0], argv[1:]
    parser = argparse.ArgumentParser(prog=f"ara678 {comando}")
    try:
        if comando == "demo":
            print(json.dumps(core.demo(), ensure_ascii=False, indent=2))
        elif comando == "painel":
            parser.add_argument("arquivo")
            parser.add_argument("--referencia", default=None,
                                help="data ISO do 'agora' dos cálculos")
            parser.add_argument("--limite-parado-h", type=float,
                                default=core.LIMITE_PARADO_H)
            parser.add_argument("--limite-lento-s", type=float,
                                default=core.LIMITE_LENTO_S)
            args = parser.parse_args(resto)
            dados = json.loads(Path(args.arquivo).read_text(encoding="utf-8"))
            resultado = core.painel(
                dados, referencia=args.referencia,
                limite_parado_h=args.limite_parado_h,
                limite_lento_s=args.limite_lento_s)
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        elif comando == "grafico":
            parser.add_argument("arquivo", nargs="?", default="assets/grafico.svg")
            args = parser.parse_args(resto)
            destino = Path(args.arquivo)
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(core.grafico_svg(), encoding="utf-8")
            print(f"gráfico gerado em {destino}")
        elif comando == "serve":
            parser.add_argument("--porta", type=int, default=core.PORTA)
            args = parser.parse_args(resto)
            servir(args.porta)
        else:
            print(f"comando desconhecido: {comando}\n", file=sys.stderr)
            print(AJUDA, file=sys.stderr)
            return 2
    except FileNotFoundError as exc:
        print(f"erro: arquivo não encontrado: {exc.filename}", file=sys.stderr)
        return 1
    except (ValueError, core.ErroSupervisor) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    return 0
