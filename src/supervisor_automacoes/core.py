"""ARA 678 — Supervisor de Automações.

Núcleo puro e determinístico: recebe registros locais de execuções de
fluxos, calcula a saúde de cada fluxo, levanta alertas e ranqueia os
problemáticos com score explicável. Sem rede, sem relógio real: a data
de referência é sempre injetável (a demo usa uma fixa).
"""
import math
import re
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape as xml_escape

VERSAO = "1.0.0"
PORTA = 6780
REFERENCIA_DEMO = "2026-12-15T12:00:00-03:00"
LIMITE_PARADO_H = 24.0
LIMITE_LENTO_S = 300.0

_SUCESSO = {"sucesso", "ok", "success", "succeeded", "concluido", "concluído"}
_FALHA = {"falha", "erro", "error", "failed", "failure", "falhou"}

_PADROES_SEGREDO = [
    # chave=valor / chave: valor para nomes sensíveis
    (re.compile(r"(?i)\b(token|senha|password|passwd|api[_-]?key|secret|"
                r"segredo|authorization|auth)\b(\s*[:=]\s*)(\S+)"),
     r"\1\2••••"),
    # Bearer <token>
    (re.compile(r"(?i)\bBearer\s+\S+"), "Bearer ••••"),
    # credencial em URL esquema://usuario:senha@
    (re.compile(r"(://[^/\s:@]+):([^/\s@]+)@"), r"\1:••••@"),
    # chaves conhecidas tipo sk-...
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"), "sk-••••"),
]


class ErroSupervisor(ValueError):
    """Entrada inválida para o painel de execuções."""


def mascarar(texto):
    """Mascara segredos óbvios em mensagens de erro e nomes."""
    if not isinstance(texto, str):
        return texto
    saida = texto
    for padrao, troca in _PADROES_SEGREDO:
        saida = padrao.sub(troca, saida)
    return saida


def _parse_data(valor, campo="inicio"):
    if not isinstance(valor, str) or not valor.strip():
        raise ErroSupervisor(f"campo '{campo}' deve ser uma data ISO 8601 em texto")
    texto = valor.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(texto)
    except ValueError:
        raise ErroSupervisor(f"data inválida em '{campo}': {valor!r}") from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def normalizar_execucoes(dados):
    """Valida e normaliza a entrada.

    Aceita uma lista de execuções ou um objeto
    ``{"execucoes": [...], "referencia": "..."}``.
    Devolve ``(lista_normalizada, referencia_ou_None)``.
    """
    referencia = None
    if isinstance(dados, dict):
        referencia = dados.get("referencia")
        lista = dados.get("execucoes")
        if lista is None:
            raise ErroSupervisor("objeto deve conter a lista 'execucoes'")
    elif isinstance(dados, list):
        lista = dados
    else:
        raise ErroSupervisor(
            "entrada deve ser uma lista de execuções ou um objeto com 'execucoes'")
    if not isinstance(lista, list) or not lista:
        raise ErroSupervisor("'execucoes' deve ser uma lista não vazia")

    normalizadas = []
    for i, item in enumerate(lista):
        onde = f"execução {i + 1}"
        if not isinstance(item, dict):
            raise ErroSupervisor(f"{onde}: deve ser um objeto")
        fluxo = item.get("fluxo")
        if not isinstance(fluxo, str) or not fluxo.strip():
            raise ErroSupervisor(f"{onde}: campo 'fluxo' é obrigatório (texto)")
        inicio = _parse_data(item.get("inicio"))
        duracao = None
        for chave in ("duracao_s", "duracao_segundos", "duracao"):
            if chave in item:
                duracao = item[chave]
                break
        if isinstance(duracao, bool) or not isinstance(duracao, (int, float)):
            raise ErroSupervisor(f"{onde}: campo 'duracao_s' numérico é obrigatório")
        if duracao < 0:
            raise ErroSupervisor(f"{onde}: 'duracao_s' não pode ser negativo")
        status_bruto = item.get("status")
        if not isinstance(status_bruto, str):
            raise ErroSupervisor(f"{onde}: campo 'status' é obrigatório")
        status = status_bruto.strip().lower()
        if status in _SUCESSO:
            status = "sucesso"
        elif status in _FALHA:
            status = "falha"
        else:
            raise ErroSupervisor(
                f"{onde}: status {status_bruto!r} desconhecido "
                "(use 'sucesso' ou 'falha')")
        erro = item.get("erro")
        if erro is not None and not isinstance(erro, str):
            erro = str(erro)
        normalizadas.append({
            "fluxo": mascarar(fluxo.strip()),
            "inicio": inicio,
            "duracao_s": float(duracao),
            "status": status,
            "erro": mascarar(erro) if erro else None,
        })
    return normalizadas, referencia


def percentil(valores, p):
    """Percentil pelo método do posto mais próximo (nearest-rank)."""
    if not valores:
        raise ErroSupervisor("percentil de lista vazia")
    ordenados = sorted(valores)
    posto = math.ceil(p / 100.0 * len(ordenados))
    return ordenados[max(0, min(posto, len(ordenados)) - 1)]


def _tendencia(ordenadas):
    """Compara a taxa de sucesso da 1ª metade com a da 2ª metade."""
    if len(ordenadas) < 4:
        return {"direcao": "sem dados suficientes", "delta_pp": 0.0}
    meio = len(ordenadas) // 2
    primeira, segunda = ordenadas[:meio], ordenadas[meio:]

    def taxa(parte):
        return 100.0 * sum(1 for e in parte if e["status"] == "sucesso") / len(parte)

    delta = round(taxa(segunda) - taxa(primeira), 1)
    if delta >= 10:
        direcao = "melhorando"
    elif delta <= -10:
        direcao = "piorando"
    else:
        direcao = "estável"
    return {"direcao": direcao, "delta_pp": delta}


def _score(saude, limite_parado_h, limite_lento_s):
    """Score de problema 0–100, com os motivos e os pontos de cada um."""
    motivos = []

    pontos_taxa = round((100.0 - saude["taxa_sucesso"]) / 100.0 * 40, 1)
    if pontos_taxa > 0:
        motivos.append({"motivo": f"taxa de sucesso de {saude['taxa_sucesso']:.1f}%",
                        "pontos": pontos_taxa})
    pontos_consec = round(min(saude["falhas_consecutivas"], 5) / 5 * 25, 1)
    if pontos_consec > 0:
        motivos.append({"motivo": f"{saude['falhas_consecutivas']} falha(s) "
                                  "consecutiva(s) no fim da série",
                        "pontos": pontos_consec})
    pontos_parado = round(min(saude["horas_desde_ultima"] / 72.0, 1.0) * 20, 1)
    if saude["horas_desde_ultima"] > limite_parado_h and pontos_parado > 0:
        motivos.append({"motivo": f"sem execução há "
                                  f"{saude['horas_desde_ultima']:.1f} h "
                                  f"(limite {limite_parado_h:.0f} h)",
                        "pontos": pontos_parado})
    else:
        pontos_parado = 0.0
    pontos_lento = 0.0
    if saude["duracao_p95_s"] > limite_lento_s:
        pontos_lento = round(min(saude["duracao_p95_s"] / limite_lento_s, 3.0) / 3 * 15, 1)
        motivos.append({"motivo": f"p95 de {saude['duracao_p95_s']:.0f} s acima do "
                                  f"limite de {limite_lento_s:.0f} s",
                        "pontos": pontos_lento})
    total = round(min(pontos_taxa + pontos_consec + pontos_parado + pontos_lento,
                      100.0), 1)
    return total, motivos


def _saude_fluxo(nome, execucoes, referencia, limite_parado_h, limite_lento_s):
    ordenadas = sorted(execucoes, key=lambda e: e["inicio"])
    total = len(ordenadas)
    sucessos = sum(1 for e in ordenadas if e["status"] == "sucesso")
    falhas = total - sucessos
    duracoes = [e["duracao_s"] for e in ordenadas]
    ultima = ordenadas[-1]
    horas = round((referencia - ultima["inicio"]).total_seconds() / 3600.0, 2)
    corte_recente = referencia - timedelta(hours=24)
    falhas_recentes = sum(1 for e in ordenadas
                          if e["status"] == "falha" and e["inicio"] >= corte_recente)
    consecutivas = 0
    for e in reversed(ordenadas):
        if e["status"] == "falha":
            consecutivas += 1
        else:
            break
    ultimo_erro = None
    for e in reversed(ordenadas):
        if e["status"] == "falha" and e["erro"]:
            ultimo_erro = e["erro"]
            break

    saude = {
        "fluxo": nome,
        "total": total,
        "sucessos": sucessos,
        "falhas": falhas,
        "taxa_sucesso": round(100.0 * sucessos / total, 1),
        "falhas_recentes_24h": falhas_recentes,
        "falhas_consecutivas": consecutivas,
        "duracao_media_s": round(sum(duracoes) / total, 1),
        "duracao_p95_s": round(percentil(duracoes, 95), 1),
        "duracao_max_s": round(max(duracoes), 1),
        "ultima_execucao": ultima["inicio"].isoformat(),
        "ultimo_status": ultima["status"],
        "horas_desde_ultima": horas,
        "tendencia": _tendencia(ordenadas),
        "ultimo_erro": ultimo_erro,
        "serie": [{"inicio": e["inicio"].isoformat(), "status": e["status"],
                   "duracao_s": e["duracao_s"]} for e in ordenadas[-12:]],
    }
    score, motivos = _score(saude, limite_parado_h, limite_lento_s)
    saude["score_problema"] = score
    saude["motivos_score"] = motivos

    if horas > limite_parado_h:
        estado = "parado"
    elif saude["taxa_sucesso"] < 80 or consecutivas >= 3:
        estado = "degradado"
    elif saude["taxa_sucesso"] < 95 or saude["duracao_p95_s"] > limite_lento_s:
        estado = "atenção"
    else:
        estado = "saudável"
    saude["estado"] = estado
    return saude


def _alertas(saudes, limite_parado_h, limite_lento_s):
    alertas = []
    for s in saudes:
        nome = s["fluxo"]
        if s["horas_desde_ultima"] > limite_parado_h:
            alertas.append({
                "fluxo": nome, "tipo": "parado",
                "severidade": "crítico" if s["horas_desde_ultima"] > 2 * limite_parado_h
                              else "atenção",
                "mensagem": f"{nome}: sem execução há {s['horas_desde_ultima']:.1f} h "
                            f"(última em {s['ultima_execucao']})",
            })
        if s["total"] >= 3 and s["taxa_sucesso"] < 80:
            alertas.append({
                "fluxo": nome, "tipo": "degradado",
                "severidade": "crítico" if s["taxa_sucesso"] < 50 else "atenção",
                "mensagem": f"{nome}: taxa de sucesso de {s['taxa_sucesso']:.1f}% "
                            f"em {s['total']} execuções",
            })
        if s["falhas_consecutivas"] >= 3:
            alertas.append({
                "fluxo": nome, "tipo": "falha_repetida",
                "severidade": "crítico",
                "mensagem": f"{nome}: {s['falhas_consecutivas']} falhas consecutivas"
                            + (f" — último erro: {s['ultimo_erro']}"
                               if s["ultimo_erro"] else ""),
            })
        if s["duracao_p95_s"] > limite_lento_s:
            alertas.append({
                "fluxo": nome, "tipo": "lento",
                "severidade": "atenção",
                "mensagem": f"{nome}: duração p95 de {s['duracao_p95_s']:.0f} s "
                            f"(limite {limite_lento_s:.0f} s)",
            })
    ordem = {"crítico": 0, "atenção": 1}
    alertas.sort(key=lambda a: (ordem[a["severidade"]], a["fluxo"], a["tipo"]))
    return alertas


def painel(dados, referencia=None, limite_parado_h=LIMITE_PARADO_H,
           limite_lento_s=LIMITE_LENTO_S):
    """Monta o painel completo a partir dos registros de execuções.

    ``referencia`` (ISO 8601) é o "agora" dos cálculos de recência;
    se omitida, usa a ``referencia`` do próprio objeto de entrada e,
    em último caso, a data da execução mais recente — nunca o relógio
    real, para o resultado ser reproduzível.
    """
    if limite_parado_h <= 0 or limite_lento_s <= 0:
        raise ErroSupervisor("limites de parado/lento devem ser positivos")
    execucoes, referencia_entrada = normalizar_execucoes(dados)
    ref_texto = referencia if referencia is not None else referencia_entrada
    if ref_texto is not None:
        ref = _parse_data(ref_texto, campo="referencia")
    else:
        ref = max(e["inicio"] for e in execucoes)

    por_fluxo = {}
    for e in execucoes:
        por_fluxo.setdefault(e["fluxo"], []).append(e)
    saudes = [_saude_fluxo(nome, por_fluxo[nome], ref,
                           limite_parado_h, limite_lento_s)
              for nome in sorted(por_fluxo)]
    ranking = sorted(saudes, key=lambda s: (-s["score_problema"], s["fluxo"]))
    alertas = _alertas(saudes, limite_parado_h, limite_lento_s)

    total = len(execucoes)
    sucessos = sum(1 for e in execucoes if e["status"] == "sucesso")
    return {
        "agente": "ara678",
        "referencia": ref.isoformat(),
        "limites": {"parado_h": limite_parado_h, "lento_p95_s": limite_lento_s},
        "resumo": {
            "fluxos": len(saudes),
            "execucoes": total,
            "taxa_sucesso_geral": round(100.0 * sucessos / total, 1),
            "saudaveis": sum(1 for s in saudes if s["estado"] == "saudável"),
            "em_atencao": sum(1 for s in saudes if s["estado"] == "atenção"),
            "degradados": sum(1 for s in saudes if s["estado"] == "degradado"),
            "parados": sum(1 for s in saudes if s["estado"] == "parado"),
            "alertas": len(alertas),
            "alertas_criticos": sum(1 for a in alertas
                                    if a["severidade"] == "crítico"),
        },
        "fluxos": saudes,
        "ranking_problematicos": [
            {"fluxo": s["fluxo"], "estado": s["estado"],
             "score_problema": s["score_problema"],
             "motivos": s["motivos_score"]} for s in ranking],
        "alertas": alertas,
    }


def _exec(fluxo, inicio, duracao, status, erro=None):
    item = {"fluxo": fluxo, "inicio": inicio, "duracao_s": duracao,
            "status": status}
    if erro:
        item["erro"] = erro
    return item


def dados_demo():
    """Dados fictícios fixos da demonstração (offline, determinísticos)."""
    execucoes = []
    # backup-diario: saudável, toda madrugada às 02:00, ~2 min.
    for dia, dur in [(8, 118), (9, 124), (10, 121), (11, 130), (12, 119),
                     (13, 126), (14, 122), (15, 125)]:
        execucoes.append(_exec("backup-diario",
                               f"2026-12-{dia:02d}T02:00:00-03:00", dur, "sucesso"))
    # sincroniza-estoque: degradado, 4 falhas seguidas no fim.
    estoque = [("2026-12-15T06:00:00-03:00", 44, "sucesso", None),
               ("2026-12-15T07:00:00-03:00", 47, "sucesso", None),
               ("2026-12-15T08:00:00-03:00", 51, "falha",
                "timeout ao gravar lote 881"),
               ("2026-12-15T09:00:00-03:00", 49, "sucesso", None),
               ("2026-12-15T09:30:00-03:00", 58, "falha",
                "HTTP 502 do ERP interno token=estoque-segredo-42"),
               ("2026-12-15T10:00:00-03:00", 55, "falha",
                "HTTP 502 do ERP interno token=estoque-segredo-42"),
               ("2026-12-15T10:30:00-03:00", 61, "falha",
                "HTTP 502 do ERP interno token=estoque-segredo-42"),
               ("2026-12-15T11:00:00-03:00", 59, "falha",
                "HTTP 502 do ERP interno token=estoque-segredo-42")]
    execucoes += [_exec("sincroniza-estoque", i, d, s, e) for i, d, s, e in estoque]
    # relatorio-semanal: parado desde 2026-12-10.
    for dia, dur in [(3, 210), (10, 224)]:
        execucoes.append(_exec("relatorio-semanal",
                               f"2026-12-{dia:02d}T09:00:00-03:00", dur, "sucesso"))
    execucoes.append(_exec("relatorio-semanal", "2026-12-10T09:40:00-03:00",
                           38, "falha", "planilha de origem vazia"))
    # importacao-planilha: funciona, mas lenta (p95 bem acima de 300 s).
    for hora, dur in [(7, 640), (8, 705), (9, 812), (10, 930), (11, 1040)]:
        execucoes.append(_exec("importacao-planilha",
                               f"2026-12-15T{hora:02d}:15:00-03:00", dur, "sucesso"))
    # notificacoes-email: falhava de manhã, melhorou.
    emails = [("08:00", 12, "falha", "SMTP recusou a conexão"),
              ("08:20", 11, "falha", "SMTP recusou a conexão"),
              ("08:40", 13, "sucesso", None), ("09:00", 12, "sucesso", None),
              ("09:20", 10, "sucesso", None), ("09:40", 12, "sucesso", None),
              ("10:00", 11, "sucesso", None), ("11:30", 12, "sucesso", None)]
    execucoes += [_exec("notificacoes-email", f"2026-12-15T{h}:00-03:00", d, s, e)
                  for h, d, s, e in emails]
    # limpeza-temporarios: rápida e saudável.
    for hora in (6, 8, 10, 11):
        execucoes.append(_exec("limpeza-temporarios",
                               f"2026-12-15T{hora:02d}:05:00-03:00", 4, "sucesso"))
    return {"referencia": REFERENCIA_DEMO, "execucoes": execucoes}


def demo():
    resultado = painel(dados_demo())
    resultado["simulacao_local"] = True
    resultado["aviso"] = ("Demonstração offline com dados fictícios fixos; "
                          "nenhum fluxo real foi consultado.")
    return resultado


_CORES_ESTADO = {"saudável": "#3fae5a", "atenção": "#d9a521",
                 "degradado": "#d94f3d", "parado": "#7a7f87"}


def grafico_svg(resultado=None):
    """SVG determinístico: taxa de sucesso por fluxo, pior primeiro."""
    if resultado is None:
        resultado = demo()
    fluxos = sorted(resultado["fluxos"],
                    key=lambda s: (-s["score_problema"], s["fluxo"]))
    largura, margem = 880, 230
    altura = 96 + 44 * len(fluxos) + 30
    partes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" '
        f'height="{altura}" viewBox="0 0 {largura} {altura}">',
        f'<rect width="{largura}" height="{altura}" fill="#101418"/>',
        '<text x="24" y="38" font-family="monospace" font-size="20" '
        'fill="#e8e6df">ARA 678 · Supervisor de Automações</text>',
        '<text x="24" y="62" font-family="monospace" font-size="13" '
        f'fill="#9aa3ad">taxa de sucesso por fluxo · referência '
        f'{xml_escape(resultado["referencia"])} · pior score primeiro</text>',
    ]
    area = largura - margem - 150
    for i, s in enumerate(fluxos):
        y = 96 + 44 * i
        cor = _CORES_ESTADO[s["estado"]]
        barra = round(area * s["taxa_sucesso"] / 100.0, 1)
        partes.append(
            f'<text x="24" y="{y + 16}" font-family="monospace" font-size="13" '
            f'fill="#e8e6df">{xml_escape(s["fluxo"])}</text>')
        partes.append(
            f'<rect x="{margem}" y="{y}" width="{area}" height="20" '
            'fill="#232a31"/>')
        partes.append(
            f'<rect x="{margem}" y="{y}" width="{barra}" height="20" '
            f'fill="{cor}"/>')
        partes.append(
            f'<text x="{margem + area + 12}" y="{y + 16}" '
            'font-family="monospace" font-size="13" fill="#e8e6df">'
            f'{s["taxa_sucesso"]:.1f}% · {xml_escape(s["estado"])} · '
            f'score {s["score_problema"]:.1f}</text>')
    partes.append(
        f'<text x="24" y="{altura - 12}" font-family="monospace" '
        'font-size="12" fill="#9aa3ad">dados fictícios da demo · '
        'gerado localmente, sem rede</text>')
    partes.append("</svg>")
    return "\n".join(partes) + "\n"
