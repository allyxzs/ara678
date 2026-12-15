import io
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from supervisor_automacoes import cli, core  # noqa: E402
from supervisor_automacoes.server import fazer_handler  # noqa: E402

REF = "2026-12-15T12:00:00-03:00"


def execucao(fluxo="fluxo-a", inicio="2026-12-15T11:00:00-03:00",
             duracao=10, status="sucesso", erro=None):
    item = {"fluxo": fluxo, "inicio": inicio, "duracao_s": duracao,
            "status": status}
    if erro:
        item["erro"] = erro
    return item


def por_nome(resultado):
    return {f["fluxo"]: f for f in resultado["fluxos"]}


class TestSaude(unittest.TestCase):
    def test_taxa_media_e_ultima(self):
        dados = {"referencia": REF, "execucoes": [
            execucao(inicio="2026-12-15T09:00:00-03:00", duracao=10),
            execucao(inicio="2026-12-15T10:00:00-03:00", duracao=20,
                     status="falha", erro="boom"),
            execucao(inicio="2026-12-15T11:00:00-03:00", duracao=30),
            execucao(inicio="2026-12-15T11:30:00-03:00", duracao=40),
        ]}
        fluxo = por_nome(core.painel(dados))["fluxo-a"]
        self.assertEqual(fluxo["total"], 4)
        self.assertEqual(fluxo["taxa_sucesso"], 75.0)
        self.assertEqual(fluxo["duracao_media_s"], 25.0)
        self.assertEqual(fluxo["ultima_execucao"], "2026-12-15T11:30:00-03:00")
        self.assertEqual(fluxo["horas_desde_ultima"], 0.5)
        self.assertEqual(fluxo["ultimo_erro"], "boom")

    def test_p95_posto_mais_proximo(self):
        self.assertEqual(core.percentil(list(range(1, 101)), 95), 95)
        self.assertEqual(core.percentil([10, 20, 30], 95), 30)
        self.assertEqual(core.percentil([7], 95), 7)
        with self.assertRaises(core.ErroSupervisor):
            core.percentil([], 95)

    def test_falhas_consecutivas_e_recentes(self):
        dados = {"referencia": REF, "execucoes": [
            execucao(inicio="2026-12-13T11:00:00-03:00", status="falha"),
            execucao(inicio="2026-12-15T09:00:00-03:00"),
            execucao(inicio="2026-12-15T10:00:00-03:00", status="falha"),
            execucao(inicio="2026-12-15T11:00:00-03:00", status="falha"),
        ]}
        fluxo = por_nome(core.painel(dados))["fluxo-a"]
        self.assertEqual(fluxo["falhas_consecutivas"], 2)
        self.assertEqual(fluxo["falhas_recentes_24h"], 2)

    def test_tendencia_melhorando_e_piorando(self):
        base = [execucao(inicio=f"2026-12-15T{h:02d}:00:00-03:00",
                         status=s)
                for h, s in [(6, "falha"), (7, "falha"), (8, "sucesso"),
                             (9, "sucesso"), (10, "sucesso"), (11, "sucesso")]]
        fluxo = por_nome(core.painel(
            {"referencia": REF, "execucoes": base}))["fluxo-a"]
        self.assertEqual(fluxo["tendencia"]["direcao"], "melhorando")
        self.assertGreater(fluxo["tendencia"]["delta_pp"], 0)
        invertido = [dict(e, status=("sucesso" if e["status"] == "falha"
                                     else "falha")) for e in base]
        fluxo2 = por_nome(core.painel(
            {"referencia": REF, "execucoes": invertido}))["fluxo-a"]
        self.assertEqual(fluxo2["tendencia"]["direcao"], "piorando")

    def test_referencia_padrao_e_a_mais_recente_nao_o_relogio(self):
        resultado = core.painel([execucao()])
        self.assertEqual(resultado["referencia"], "2026-12-15T11:00:00-03:00")
        self.assertEqual(por_nome(resultado)["fluxo-a"]["horas_desde_ultima"], 0.0)

    def test_referencia_injetavel_muda_parado(self):
        dados = [execucao()]
        perto = core.painel(dados, referencia=REF)
        longe = core.painel(dados, referencia="2026-12-20T12:00:00-03:00")
        self.assertEqual(por_nome(perto)["fluxo-a"]["estado"], "saudável")
        self.assertEqual(por_nome(longe)["fluxo-a"]["estado"], "parado")

    def test_status_sinonimos_e_duracao_alternativa(self):
        item = {"fluxo": "x", "inicio": "2026-12-15T11:00:00-03:00",
                "duracao": 5, "status": "OK"}
        fluxo = por_nome(core.painel([item], referencia=REF))["x"]
        self.assertEqual(fluxo["sucessos"], 1)
        self.assertEqual(fluxo["duracao_media_s"], 5.0)


class TestAlertasRanking(unittest.TestCase):
    def test_quatro_tipos_de_alerta(self):
        tipos = {a["tipo"] for a in core.demo()["alertas"]}
        self.assertEqual(tipos, {"parado", "degradado", "falha_repetida", "lento"})

    def test_ranking_pior_primeiro_com_motivos(self):
        ranking = core.demo()["ranking_problematicos"]
        self.assertEqual(ranking[0]["fluxo"], "sincroniza-estoque")
        self.assertEqual(ranking[0]["score_problema"], 45.0)
        self.assertTrue(ranking[0]["motivos"])
        scores = [r["score_problema"] for r in ranking]
        self.assertEqual(scores, sorted(scores, reverse=True))
        # motivos explicam o score (soma bate, salvo teto de 100)
        for item in ranking:
            self.assertAlmostEqual(
                sum(m["pontos"] for m in item["motivos"]),
                item["score_problema"], places=1)

    def test_fluxo_saudavel_sem_alerta(self):
        resultado = core.painel({"referencia": REF, "execucoes": [
            execucao(inicio=f"2026-12-15T{h:02d}:00:00-03:00")
            for h in (8, 9, 10, 11)]})
        self.assertEqual(resultado["alertas"], [])
        self.assertEqual(resultado["resumo"]["saudaveis"], 1)


class TestMascaramentoEValidacao(unittest.TestCase):
    def test_mascara_token_senha_bearer_e_url(self):
        self.assertNotIn("abc123", core.mascarar("falhou token=abc123 fim"))
        self.assertNotIn("s3nha", core.mascarar("password: s3nha"))
        self.assertNotIn("xyz", core.mascarar("Authorization Bearer xyz"))
        mascarado = core.mascarar("https://usuario:s3nha@interno.local/api")
        self.assertNotIn("s3nha", mascarado)
        self.assertIn("••••", mascarado)

    def test_demo_nao_vaza_segredo(self):
        texto = json.dumps(core.demo(), ensure_ascii=False)
        self.assertNotIn("estoque-segredo-42", texto)
        self.assertIn("token=••••", texto)

    def test_entradas_invalidas(self):
        casos = [
            "não é lista nem objeto",
            {"sem_execucoes": []},
            {"execucoes": []},
            [execucao(fluxo="")],
            [execucao(inicio="ontem")],
            [execucao(duracao=-1)],
            [execucao(duracao="dez")],
            [execucao(status="mais ou menos")],
            [{"fluxo": "x"}],
        ]
        for caso in casos:
            with self.subTest(caso=caso):
                with self.assertRaises(core.ErroSupervisor):
                    core.painel(caso, referencia=REF)

    def test_limites_invalidos(self):
        with self.assertRaises(core.ErroSupervisor):
            core.painel([execucao()], referencia=REF, limite_parado_h=0)


class TestDemoGrafico(unittest.TestCase):
    def test_demo_deterministica_e_conferida(self):
        a, b = core.demo(), core.demo()
        self.assertEqual(a, b)
        self.assertEqual(a["referencia"], REF)
        self.assertEqual(a["resumo"], {
            "fluxos": 6, "execucoes": 36, "taxa_sucesso_geral": 77.8,
            "saudaveis": 2, "em_atencao": 1, "degradados": 2, "parados": 1,
            "alertas": 6, "alertas_criticos": 3})
        fluxos = por_nome(a)
        self.assertEqual(fluxos["sincroniza-estoque"]["falhas_consecutivas"], 4)
        self.assertEqual(fluxos["importacao-planilha"]["duracao_p95_s"], 1040.0)
        self.assertEqual(fluxos["relatorio-semanal"]["estado"], "parado")

    def test_grafico_deterministico(self):
        svg1, svg2 = core.grafico_svg(), core.grafico_svg()
        self.assertEqual(svg1, svg2)
        self.assertTrue(svg1.startswith("<svg"))
        self.assertIn("sincroniza-estoque", svg1)
        self.assertIn("37.5%", svg1)


class TestCLI(unittest.TestCase):
    def rodar(self, argv):
        saida, erro = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro):
            codigo = cli.main(argv)
        return codigo, saida.getvalue(), erro.getvalue()

    def test_version_e_help(self):
        codigo, saida, _ = self.rodar(["--version"])
        self.assertEqual((codigo, saida.strip()), (0, "ara678 1.0.0"))
        codigo, saida, _ = self.rodar(["--help"])
        self.assertEqual(codigo, 0)
        self.assertIn("painel ARQUIVO.json", saida)

    def test_demo_cli(self):
        codigo, saida, _ = self.rodar(["demo"])
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(saida)["resumo"]["fluxos"], 6)

    def test_painel_no_exemplo(self):
        exemplo = Path(__file__).resolve().parents[1] / "exemplo" / "execucoes.json"
        codigo, saida, _ = self.rodar(["painel", str(exemplo)])
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(saida)["resumo"]["execucoes"], 36)

    def test_painel_arquivo_inexistente_e_comando_desconhecido(self):
        codigo, _, erro = self.rodar(["painel", "/tmp/nao-existe-678.json"])
        self.assertEqual(codigo, 1)
        self.assertIn("não encontrado", erro)
        codigo, _, _ = self.rodar(["explodir"])
        self.assertEqual(codigo, 2)


class TestServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), fazer_handler())
        cls.porta = cls.servidor.server_address[1]
        cls.thread = threading.Thread(target=cls.servidor.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def get(self, rota):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.porta}{rota}", timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def post(self, rota, dados):
        pedido = urllib.request.Request(
            f"http://127.0.0.1:{self.porta}{rota}",
            data=json.dumps(dados).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_health_exato(self):
        codigo, corpo = self.get("/api/health")
        self.assertEqual(codigo, 200)
        self.assertEqual(json.loads(corpo),
                         {"ok": True, "agente": "ara678", "porta": 6780})

    def test_demo_e_pagina(self):
        codigo, corpo = self.get("/api/demo")
        self.assertEqual(codigo, 200)
        self.assertEqual(json.loads(corpo)["resumo"]["fluxos"], 6)
        codigo, pagina = self.get("/")
        self.assertEqual(codigo, 200)
        self.assertIn("SALA DE MONITORAMENTO", pagina)
        self.assertIn("/api/painel", pagina)
        self.assertIn("REC", pagina)

    def test_post_painel(self):
        codigo, corpo = self.post("/api/painel", {
            "referencia": REF,
            "execucoes": [execucao(status="falha", erro="token=segredo-x")]})
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["resumo"]["fluxos"], 1)
        self.assertNotIn("segredo-x", json.dumps(corpo))

    def test_post_invalido_e_rota_404(self):
        codigo, corpo = self.post("/api/painel", {"execucoes": []})
        self.assertEqual(codigo, 400)
        self.assertIn("erro", corpo)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/api/nao-existe")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
