"""
Publica en TikTok los picks del dia del blog, via Buffer.

- Toma los picks que ya genera el blog (fetch_all_predictions), los 3 de mayor confianza.
- Arma una tarjeta vertical 1080x1920 con lenguaje editorial ("Nivel confianza"),
  sin "FIJO", sin logos oficiales, sin nombres de casas de apuestas, con aviso +18.
- Sube la imagen a Buffer y la programa unos minutos despues; Buffer la publica en TikTok.

Variables (secretos de GitHub): BUFFER_API_KEY, BUFFER_ORG_ID, BUFFER_CHANNEL_ID.
Seguro: si TIKTOK_PUBLICAR no es "1", solo genera la tarjeta y el texto (no publica).
"""

import base64
import html
import os
import re
from datetime import datetime, timedelta, timezone

import requests

OUTPUT_DIR = os.path.join("output", "tiktok")
SITE_URL = "https://parleysports90.github.io/sports-blog"
PALABRAS_RIESGO = re.compile(
    r"\b(apuesta|apuestas|apostar|apostado|ganancia|cobra|bet|casino|stake|fijo|draftkings|fanduel|betmgm|pinnacle)\b",
    re.I,
)


def top_picks(predictions, n=3):
    """Los n picks de mayor confianza del dia, que no hayan empezado."""
    todos = []
    for sport_key, sport_data in predictions.items():
        for p in sport_data.get("picks", []):
            if p.get("game_state", "pre") != "pre":
                continue
            todos.append((p.get("confidence", 0), sport_key, sport_data, p))
    todos.sort(key=lambda t: t[0], reverse=True)
    return todos[:n]


def _nivel(conf):
    """Confianza % -> 1..5 puntos."""
    return max(1, min(5, int((conf - 50) // 10) + 1))


def build_html(picks):
    e = html.escape
    hoy = datetime.now(timezone(timedelta(hours=-4))).strftime("%d/%m/%Y")
    filas = []
    for i, (conf, _sk, sd, p) in enumerate(picks, 1):
        n = _nivel(conf)
        puntos = "●" * n + "○" * (5 - n)
        hora = f" · {e(p.get('match_time', ''))}" if p.get("match_time") else ""
        filas.append(f"""
        <div class="pick">
          <div class="badges"><span>{e(p.get('away_abbr', ''))}</span><i>vs</i><span>{e(p.get('home_abbr', ''))}</span></div>
          <div class="info">
            <div class="n">PICK {i} · {e(p.get('league', sd.get('name', '')).upper())}</div>
            <div class="eq">{e(p.get('pick_label', ''))}</div>
            <div class="pt">{e(p.get('away_team', ''))} vs {e(p.get('home_team', ''))}{hora}</div>
            <div class="cf">Nivel confianza {puntos}</div>
          </div>
        </div>""")
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Oswald:wght@400;600&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1080px;height:1920px;background:#0b0f1a}}
.card{{width:1080px;height:1920px;padding:110px 70px 90px;font-family:Oswald,sans-serif;color:#f4f4f4;
 background:radial-gradient(circle at 50% 0%,#3a1424 0%,#0b0f1a 55%);display:flex;flex-direction:column}}
h1{{font-family:Anton,sans-serif;font-size:124px;text-align:center;letter-spacing:2px;color:#ff4d6d}}
.sub{{text-align:center;font-size:42px;color:#c9d1e8;margin:6px 0 70px}}
.pick{{display:flex;gap:36px;align-items:center;background:#151b2c;border-left:10px solid #ff4d6d;
 border-radius:24px;padding:40px;margin-bottom:38px}}
.badges{{flex:0 0 170px;display:flex;flex-direction:column;align-items:center;gap:8px}}
.badges span{{width:150px;height:76px;border-radius:38px;background:#222b45;display:flex;align-items:center;
 justify-content:center;font-family:Anton,sans-serif;font-size:42px}}
.badges i{{font-size:26px;color:#7d8bb0}}
.n{{font-size:30px;color:#9fb0d9;letter-spacing:2px}}
.eq{{font-family:Anton,sans-serif;font-size:76px;line-height:1.1;color:#7cc4ff}}
.pt{{font-size:32px;color:#c9d1e8}}
.cf{{font-size:36px;margin-top:8px;color:#5fd68a}}
.nota{{margin-top:auto;text-align:center;font-size:32px;color:#c9d1e8}}
.pie{{margin-top:28px;text-align:center;font-size:28px;color:#7d8bb0;border-top:2px solid #26304a;padding-top:26px}}
.pie b{{display:block;font-family:Anton,sans-serif;font-size:46px;color:#ff4d6d;letter-spacing:2px}}
</style></head><body><div class="card">
<h1>PICKS DEL DÍA</h1><div class="sub">{hoy}</div>
{''.join(filas)}
<div class="nota">Análisis editorial con datos y rachas. Análisis completo en el blog.</div>
<div class="pie"><b>PARLEYSPORTS90</b>Contenido informativo · Solo +18 · Juega con responsabilidad</div>
</div></body></html>"""


def build_caption(picks):
    hoy = datetime.now(timezone(timedelta(hours=-4))).strftime("%d/%m/%Y")
    lineas = [f"📊 Picks del día · {hoy}"]
    for i, (conf, _sk, sd, p) in enumerate(picks, 1):
        lineas.append(f"{i}) {p.get('pick_label', '')} · {p.get('away_team', '')} vs {p.get('home_team', '')} · Nivel confianza {_nivel(conf)}/5")
    tags = {"baseball": "#MLB", "basketball": "#NBA", "futbol": "#Futbol", "hockey": "#NHL"}
    deportes = " ".join(dict.fromkeys(tags.get(sk, "#Deportes") for _c, sk, _sd, _p in picks))
    lineas += ["", "Análisis editorial de PARLEYSPORTS90. Solo para mayores de 18.",
               f"{deportes} #deportes #analisisdeportivo #parleysports90"]
    texto = "\n".join(lineas)
    m = PALABRAS_RIESGO.search(texto)
    if m:
        raise ValueError(f"El texto trae una palabra de riesgo para TikTok: {m.group(0)}")
    return texto


def render(html_str, out_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.set_content(html_str, wait_until="networkidle")
        page.locator(".card").screenshot(path=out_path)
        browser.close()


def _buffer_upload(key, org, path):
    data = open(path, "rb").read()
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}"
                    for k, v in (("filename", os.path.basename(path)), ("organizationId", org)))
    r = requests.post("https://uploads.buffer.com/uploads", data=data, timeout=60, headers={
        "Authorization": f"Bearer {key}", "Tus-Resumable": "1.0.0",
        "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(len(data)), "Upload-Metadata": meta})
    if r.status_code != 201:
        raise RuntimeError(f"Buffer rechazo la imagen: {r.status_code} {r.text[:200]}")
    return r.json()["id"]


def _buffer_post(key, channel, asset_id, texto, minutos=10):
    due = (datetime.now(timezone.utc) + timedelta(minutes=minutos)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    q = """mutation($input: CreatePostInput!){ createPost(input:$input){
      ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
    body = {"query": q, "variables": {"input": {
        "text": texto, "channelId": channel, "schedulingType": "automatic",
        "mode": "customScheduled", "dueAt": due, "assets": [{"image": {"id": asset_id}}]}}}
    r = requests.post("https://api.buffer.com", json=body, timeout=30,
                      headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    res = (r.json().get("data") or {}).get("createPost") or {}
    if not res.get("post"):
        raise RuntimeError(f"Buffer no programo el post: {r.text[:300]}")
    return res["post"]["id"], due


def publish_tiktok(predictions):
    picks = top_picks(predictions)
    if not picks:
        print("  [TikTok] Sin picks pendientes para hoy.")
        return True
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    texto = build_caption(picks)
    out = os.path.join(OUTPUT_DIR, "picks_del_dia_tiktok.png")
    render(build_html(picks), out)
    open(os.path.join(OUTPUT_DIR, "texto.txt"), "w", encoding="utf-8").write(texto)
    print(f"  [TikTok] Tarjeta: {out}\n{texto}")

    if os.environ.get("TIKTOK_PUBLICAR") != "1":
        print("  [TikTok] TIKTOK_PUBLICAR no es 1: no se publico nada.")
        return True
    key, org, channel = (os.environ.get(v, "") for v in ("BUFFER_API_KEY", "BUFFER_ORG_ID", "BUFFER_CHANNEL_ID"))
    if not (key and org and channel):
        print("  [TikTok] Faltan BUFFER_API_KEY, BUFFER_ORG_ID o BUFFER_CHANNEL_ID.")
        return False
    try:
        post_id, due = _buffer_post(key, channel, _buffer_upload(key, org, out), texto)
        print(f"  [TikTok OK] Programado en Buffer ({post_id}) para {due} UTC.")
        return True
    except Exception as ex:
        print(f"  [TikTok ERROR] {ex}")
        return False
