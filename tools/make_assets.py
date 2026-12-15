#!/usr/bin/env python3
"""Gera assets/print.png e assets/demo.gif com PIL (sala de monitoramento).

Desenho próprio, sem navegador: parede escura, grade de monitores CFTV
com bisel, barras de execuções, REC e mesa de controle com a fita de
alertas. Os dados espelham a demo do núcleo.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "src"))
from supervisor_automacoes import core  # noqa: E402

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONTE_NEGRITO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONTE_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

CORES = {"saudável": (63, 174, 90), "atenção": (217, 165, 33),
         "degradado": (217, 79, 61), "parado": (122, 127, 135)}
TELAS = {"saudável": (13, 26, 18), "atenção": (26, 23, 12),
         "degradado": (29, 16, 13), "parado": (20, 23, 26)}


def fonte(caminho, tamanho):
    return ImageFont.truetype(caminho, tamanho)


def desenhar_monitor(d, x, y, w, h, fluxo, indice, progresso=1.0, rec=True):
    # bisel do monitor
    d.rounded_rectangle([x, y, x + w, y + h], 10, fill=(5, 7, 10),
                        outline=(44, 52, 61), width=3)
    d.rounded_rectangle([x + 10, y + 10, x + w - 10, y + h - 34], 6,
                        fill=TELAS[fluxo["estado"]], outline=(30, 42, 34))
    mono = fonte(FONTE, 13)
    mono_p = fonte(FONTE, 12)
    d.text((x + 20, y + 18), f"CAM {indice + 1:02d}", font=mono,
           fill=(169, 182, 164))
    if rec:
        d.ellipse([x + w - 92, y + 19, x + w - 80, y + 31], fill=(255, 59, 48))
    d.text((x + w - 74, y + 18), "REC", font=fonte(FONTE_NEGRITO, 13),
           fill=(255, 83, 71))
    d.text((x + 20, y + 40), fluxo["fluxo"],
           font=fonte(FONTE_NEGRITO, 16), fill=(238, 243, 234))
    # barras das execuções ("imagem da câmera")
    serie = fluxo["serie"]
    maximo = max((e["duracao_s"] for e in serie), default=1)
    base = y + h - 96
    largura_barra = max(10, (w - 52) // max(len(serie), 1) - 5)
    for i, e in enumerate(serie):
        altura = max(6, int(34 * e["duracao_s"] / maximo * progresso))
        bx = x + 20 + i * (largura_barra + 5)
        cor = (217, 79, 61) if e["status"] == "falha" else (63, 174, 90)
        d.rectangle([bx, base - altura, bx + largura_barra, base], fill=cor)
    d.line([x + 18, base + 1, x + w - 18, base + 1], fill=(51, 65, 58))
    linhas = [
        f"sucesso {fluxo['taxa_sucesso']:.1f}% ({fluxo['sucessos']}/{fluxo['total']})"
        f"  seguidas {fluxo['falhas_consecutivas']}",
        f"p95 {fluxo['duracao_p95_s']:.0f}s  ultima ha "
        f"{fluxo['horas_desde_ultima']:.1f}h  score {fluxo['score_problema']:.1f}",
    ]
    for j, linha in enumerate(linhas):
        d.text((x + 20, base + 10 + j * 18), linha, font=mono_p,
               fill=(196, 206, 192))
    # LED + estado no bisel inferior
    cor = CORES[fluxo["estado"]]
    d.ellipse([x + 16, y + h - 24, x + 28, y + h - 12], fill=cor)
    d.text((x + 36, y + h - 25), fluxo["estado"].upper(), font=mono,
           fill=(180, 190, 198))
    d.text((x + w - 108, y + h - 25), f"ARA-678 CH-{indice + 1:02d}",
           font=mono_p, fill=(139, 150, 161))


def desenhar_sala(largura, altura, painel, progresso=1.0, rec=True,
                  linhas_fita=None):
    img = Image.new("RGB", (largura, altura), (11, 14, 17))
    d = ImageDraw.Draw(img)
    # juntas dos painéis da parede
    for px in range(0, largura, 240):
        d.line([px, 0, px, altura], fill=(10, 13, 16), width=2)
    d.text((24, 18), "ARA 678 · Supervisor de Automações",
           font=fonte(FONTE_SANS, 24), fill=(232, 230, 223))
    r = painel["resumo"]
    d.text((24, 52),
           f"SALA DE MONITORAMENTO · {r['fluxos']} fluxos · "
           f"{r['execucoes']} execuções · sucesso geral "
           f"{r['taxa_sucesso_geral']:.1f}% · {r['alertas']} alertas "
           f"({r['alertas_criticos']} críticos)",
           font=fonte(FONTE, 14), fill=(185, 194, 204))
    d.line([24, 80, largura - 24, 80], fill=(42, 50, 59), width=2)

    fluxos = sorted(painel["fluxos"],
                    key=lambda s: (-s["score_problema"], s["fluxo"]))
    colunas = 3
    mw = (largura - 48 - (colunas - 1) * 16) // colunas
    mh = 196
    for i, fluxo in enumerate(fluxos):
        x = 24 + (i % colunas) * (mw + 16)
        y = 96 + (i // colunas) * (mh + 16)
        desenhar_monitor(d, x, y, mw, mh, fluxo, i,
                         progresso=progresso, rec=rec)

    # mesa de controle + fita da impressora
    mesa_y = 96 + 2 * (mh + 16) + 6
    d.rectangle([0, mesa_y, largura, altura], fill=(23, 29, 35))
    d.line([0, mesa_y, largura, mesa_y], fill=(57, 67, 78), width=4)
    d.text((24, mesa_y + 14), "IMPRESSORA DE ALERTAS",
           font=fonte(FONTE_NEGRITO, 13), fill=(185, 194, 204))
    fita_x, fita_y = 24, mesa_y + 38
    fita_w = largura - 48
    d.rectangle([fita_x, fita_y, fita_x + fita_w, altura - 18],
                fill=(242, 236, 217))
    alertas = painel["alertas"] if linhas_fita is None else \
        painel["alertas"][:linhas_fita]
    for j, alerta in enumerate(alertas):
        cor = (163, 35, 24) if alerta["severidade"] == "crítico" else (43, 43, 38)
        d.text((fita_x + 14, fita_y + 8 + j * 19),
               f"[{alerta['severidade'].upper()}] {alerta['mensagem']}",
               font=fonte(FONTE, 12.5), fill=cor)
    return img


def main():
    painel = core.demo()
    assets = os.path.join(RAIZ, "assets")
    os.makedirs(assets, exist_ok=True)

    print_img = desenhar_sala(1240, 770, painel)
    print_img.save(os.path.join(assets, "print.png"))

    # GIF: barras sobem, REC pisca e a fita imprime alerta a alerta.
    quadros = []
    for passo in range(10):
        progresso = min(1.0, (passo + 1) / 5)
        linhas = max(0, passo - 3)
        quadro = desenhar_sala(1240, 770, painel, progresso=progresso,
                               rec=(passo % 2 == 0), linhas_fita=linhas)
        quadros.append(quadro.resize((930, 578)))
    quadros[0].save(os.path.join(assets, "demo.gif"), save_all=True,
                    append_images=quadros[1:], duration=420, loop=0)
    print("assets gerados: print.png, demo.gif")


if __name__ == "__main__":
    main()
