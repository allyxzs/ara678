"""Página da sala de monitoramento (parede de monitores CFTV).

HTML/CSS/JS embutidos, sem CDN nem rede externa: a página fala só com
a API local em 127.0.0.1.
"""

PAGINA = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ARA 678 · Supervisor de Automações — sala de monitoramento</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: #0b0e11; color: #e8e6df;
         font-family: "Segoe UI", system-ui, sans-serif; }
  /* parede da sala: painéis escuros com junta aparente */
  .sala { min-height: 100vh; padding: 18px 22px 0;
    background:
      repeating-linear-gradient(90deg, #11161b 0 238px, #0a0d10 238px 240px),
      #11161b; }
  header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 14px;
           border-bottom: 2px solid #2a323b; padding-bottom: 10px; }
  header h1 { font-size: 20px; margin: 0; letter-spacing: .04em; }
  header .placa { background: #1c232b; border: 1px solid #39434e;
    padding: 3px 10px; font-family: Consolas, monospace; font-size: 12px;
    color: #b9c2cc; }
  #resumo { font-family: Consolas, monospace; font-size: 13px; color: #b9c2cc; }
  /* grade de monitores */
  #parede { display: grid; gap: 16px; padding: 18px 0 8px;
    grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }
  .monitor { background: #05070a; border: 3px solid #2c343d; border-radius: 10px;
    box-shadow: inset 0 0 0 2px #000, 0 6px 14px rgba(0,0,0,.55);
    padding: 10px 10px 8px; }
  .tela { position: relative; background: #0d1a12; border: 1px solid #1e2a22;
    border-radius: 6px; padding: 10px 12px 12px; overflow: hidden; }
  .tela::after { content: ""; position: absolute; inset: 0; pointer-events: none;
    background: repeating-linear-gradient(0deg,
      rgba(255,255,255,.035) 0 1px, transparent 1px 3px); }
  .tela.degradado { background: #1d100d; border-color: #3a201b; }
  .tela.parado { background: #14171a; border-color: #262c33; }
  .tela.atencao { background: #1a170c; border-color: #38300f; }
  .cab { display: flex; justify-content: space-between; align-items: center;
    font-family: Consolas, monospace; font-size: 12px; color: #a9b6a4; }
  .rec { color: #ff5347; font-weight: bold; }
  .rec i { display: inline-block; width: 9px; height: 9px; border-radius: 50%;
    background: #ff3b30; margin-right: 5px; animation: pisca 1.2s steps(2) infinite; }
  @keyframes pisca { 50% { opacity: .15; } }
  .fluxo { font-family: Consolas, monospace; font-size: 16px; margin: 6px 0 2px;
    color: #eef3ea; word-break: break-all; }
  .camera { display: flex; align-items: flex-end; gap: 4px; height: 64px;
    margin: 10px 0 6px; border-bottom: 1px solid #33413a; padding: 0 2px; }
  .barra { flex: 1; min-width: 8px; background: #3fae5a; }
  .barra.falha { background: #d94f3d; }
  .stats { font-family: Consolas, monospace; font-size: 12px; line-height: 1.55;
    color: #c4cec0; }
  .stats b { color: #fff; }
  .rodape-monitor { display: flex; justify-content: space-between; align-items: center;
    padding: 7px 4px 2px; font-family: Consolas, monospace; font-size: 11px;
    color: #8b96a1; }
  .led { display: inline-block; width: 10px; height: 10px; border-radius: 50%;
    margin-right: 6px; vertical-align: -1px; box-shadow: 0 0 7px currentColor; }
  /* mesa de controle */
  .mesa { margin: 14px -22px 0; padding: 18px 22px 26px;
    background: linear-gradient(#232a31, #171d23 26%, #12171d);
    border-top: 4px solid #39434e; display: grid; gap: 18px;
    grid-template-columns: minmax(280px, 1fr) minmax(280px, 1fr); }
  @media (max-width: 760px) { .mesa { grid-template-columns: 1fr; } }
  .mesa h2 { font-size: 14px; margin: 0 0 10px; letter-spacing: .08em;
    text-transform: uppercase; color: #b9c2cc; }
  /* fita da impressora de alertas */
  .fita { background: #f2ecd9; color: #2b2b26; font-family: Consolas, monospace;
    font-size: 12.5px; line-height: 1.6; padding: 12px 16px 16px;
    box-shadow: 0 4px 10px rgba(0,0,0,.5);
    background-image: repeating-linear-gradient(0deg,
      transparent 0 25px, rgba(0,0,0,.06) 25px 26px); }
  .fita .critico { color: #a32318; font-weight: bold; }
  .fita .ok { color: #2e6b3e; }
  textarea { width: 100%; min-height: 150px; background: #0b0f13; color: #d7e0c8;
    border: 1px solid #39434e; border-radius: 6px; padding: 10px;
    font-family: Consolas, monospace; font-size: 12px; }
  .botoes { display: flex; gap: 10px; margin-top: 10px; flex-wrap: wrap; }
  button { background: #2e3a44; color: #eef3ea; border: 1px solid #4a5764;
    border-bottom-width: 3px; border-radius: 6px; padding: 9px 16px;
    font-size: 14px; cursor: pointer; }
  button:hover { background: #384653; }
  button:active { border-bottom-width: 1px; transform: translateY(2px); }
  #erro { color: #ff8a7d; font-family: Consolas, monospace; font-size: 13px;
    min-height: 18px; margin-top: 8px; }
  .dica { font-size: 12.5px; color: #8b96a1; line-height: 1.5; }
  code { color: #d7e0c8; }
</style>
</head>
<body>
<div class="sala">
  <header>
    <h1>ARA 678 · Supervisor de Automações</h1>
    <span class="placa">SALA DE MONITORAMENTO · 127.0.0.1:6780</span>
    <span id="resumo">carregando câmeras…</span>
  </header>

  <main id="parede" aria-live="polite"></main>

  <section class="mesa">
    <div>
      <h2>Impressora de alertas</h2>
      <div class="fita" id="fita">— aguardando o painel —</div>
    </div>
    <div>
      <h2>Mesa de controle</h2>
      <label class="dica" for="entrada">Cole o JSON de execuções
        (<code>{"referencia": "...", "execucoes": [{"fluxo": "...",
        "inicio": "...", "duracao_s": 42, "status": "sucesso"}]}</code>)
        e aperte o botão: os monitores redesenham na hora, sem sair da máquina.</label>
      <textarea id="entrada" spellcheck="false"
        placeholder='{"referencia":"2026-12-15T12:00:00-03:00","execucoes":[{"fluxo":"meu-fluxo","inicio":"2026-12-15T11:00:00-03:00","duracao_s":42,"status":"sucesso"}]}'></textarea>
      <div class="botoes">
        <button id="btn-analisar" type="button">▶ Analisar execuções</button>
        <button id="btn-demo" type="button">↺ Voltar à demo</button>
      </div>
      <div id="erro" role="alert"></div>
    </div>
  </section>
</div>

<script>
"use strict";
const CORES = {"saudável": "#3fae5a", "atenção": "#d9a521",
               "degradado": "#d94f3d", "parado": "#7a7f87"};
const CLASSE = {"saudável": "", "atenção": "atencao",
                "degradado": "degradado", "parado": "parado"};

function esc(t) {
  return String(t == null ? "" : t).replace(/[&<>"']/g, c =>
    ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
}

function desenhar(p) {
  const r = p.resumo;
  document.getElementById("resumo").textContent =
    r.fluxos + " fluxos · " + r.execucoes + " execuções · sucesso geral " +
    r.taxa_sucesso_geral.toFixed(1) + "% · " + r.alertas + " alertas (" +
    r.alertas_criticos + " críticos) · ref. " + p.referencia;

  const ordenados = [...p.fluxos].sort(
    (a, b) => b.score_problema - a.score_problema || a.fluxo.localeCompare(b.fluxo));
  document.getElementById("parede").innerHTML = ordenados.map((s, i) => {
    const max = Math.max(...s.serie.map(e => e.duracao_s), 1);
    const barras = s.serie.map(e =>
      `<div class="barra${e.status === "falha" ? " falha" : ""}"
            style="height:${Math.max(8, Math.round(58 * e.duracao_s / max))}px"
            title="${esc(e.inicio)} · ${esc(e.status)} · ${e.duracao_s}s"></div>`
    ).join("");
    return `<article class="monitor">
      <div class="tela ${CLASSE[s.estado]}">
        <div class="cab"><span>CAM ${String(i + 1).padStart(2, "0")}</span>
          <span class="rec"><i></i>REC</span>
          <span>${esc(s.ultima_execucao.replace("T", " ").slice(0, 19))}</span></div>
        <div class="fluxo">${esc(s.fluxo)}</div>
        <div class="camera">${barras}</div>
        <div class="stats">
          sucesso <b>${s.taxa_sucesso.toFixed(1)}%</b> (${s.sucessos}/${s.total}) ·
          falhas 24h <b>${s.falhas_recentes_24h}</b> · seguidas
          <b>${s.falhas_consecutivas}</b><br>
          duração média <b>${s.duracao_media_s}s</b> · p95
          <b>${s.duracao_p95_s}s</b> · tendência ${esc(s.tendencia.direcao)}
          (${s.tendencia.delta_pp > 0 ? "+" : ""}${s.tendencia.delta_pp} pp)<br>
          última há <b>${s.horas_desde_ultima}h</b> · score de problema
          <b>${s.score_problema}</b>
          ${s.ultimo_erro ? "<br>último erro: " + esc(s.ultimo_erro) : ""}
        </div>
      </div>
      <div class="rodape-monitor">
        <span><span class="led" style="background:${CORES[s.estado]};
          color:${CORES[s.estado]}"></span>${esc(s.estado).toUpperCase()}</span>
        <span>ARA-678 · CH-${String(i + 1).padStart(2, "0")}</span>
      </div>
    </article>`;
  }).join("");

  const fita = document.getElementById("fita");
  if (!p.alertas.length) {
    fita.innerHTML = '<span class="ok">*** nenhum alerta: todos os fluxos ' +
      'saudáveis ***</span>';
  } else {
    fita.innerHTML = p.alertas.map(a =>
      `<div class="${a.severidade === "crítico" ? "critico" : ""}">` +
      `[${esc(a.severidade.toUpperCase())}] ${esc(a.mensagem)}</div>`).join("") +
      "<div>- - - fim da fita - - -</div>";
  }
}

async function carregarDemo() {
  const resp = await fetch("/api/demo");
  desenhar(await resp.json());
}

document.getElementById("btn-demo").addEventListener("click", () => {
  document.getElementById("erro").textContent = "";
  carregarDemo();
});

document.getElementById("btn-analisar").addEventListener("click", async () => {
  const erro = document.getElementById("erro");
  erro.textContent = "";
  let dados;
  try {
    dados = JSON.parse(document.getElementById("entrada").value);
  } catch (e) {
    erro.textContent = "JSON inválido: " + e.message;
    return;
  }
  const resp = await fetch("/api/painel", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(dados)
  });
  const corpo = await resp.json();
  if (!resp.ok) {
    erro.textContent = corpo.erro || ("erro " + resp.status);
    return;
  }
  desenhar(corpo);
});

carregarDemo();
</script>
</body>
</html>
"""
