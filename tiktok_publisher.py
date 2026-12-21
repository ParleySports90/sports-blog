"""
Publica en TikTok los picks del dia del blog, via Buffer.

- Toma los picks que ya genera el blog (fetch_all_predictions), los 3 de mayor confianza.
- Arma la tarjeta vertical 1080x1920 con el modelo de tarjeta de PARLEYSPORTS90:
  "Nivel confianza", sin "FIJO", sin logos oficiales ni casas de apuestas, con aviso +18.
  La cuota solo aparece si el blog tiene la linea real del equipo; si no, el porcentaje.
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


MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
         "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
EMOJI_DEPORTE = {"basketball": "🏀", "baseball": "⚾", "hockey": "🏒", "futbol": "⚽"}


def _ml_del_pick(p):
    """Cuota americana real del equipo elegido, solo si el pick es a ganar y la linea existe."""
    if not str(p.get("pick_label", "")).upper().endswith(" ML"):
        return None
    odds = p.get("odds") or {}
    lado = "home_ml" if p.get("pick_team") == p.get("home_team") else "away_ml"
    val = str(odds.get(lado, "")).strip()
    return val if re.fullmatch(r"[+-]?\d{3,4}", val) else None


def _decimal(americana):
    a = int(americana)
    return 1 + (a / 100 if a > 0 else 100 / abs(a))


def _texto_pick(p):
    """'PORTLAND A GANAR' o 'LAKERS -5.5' con el nombre corto del equipo."""
    label = str(p.get("pick_label", ""))
    equipo = str(p.get("pick_team", "")).split()
    corto = equipo[-1] if len(equipo) > 1 else (equipo[0] if equipo else label)
    if label.upper().endswith(" ML"):
        return f"{corto} A GANAR".upper(), "GANADOR DEL PARTIDO"
    linea = label.split()[-1] if " " in label else ""
    return f"{corto} {linea}".upper().strip(), "HÁNDICAP"


def build_html(picks, alto=1920):
    """Tarjeta 'Picks del Dia' (modelo de PARLEYSPORTS90). alto=1920 para TikTok, 1350 para Instagram."""
    e = html.escape
    ahora = datetime.now(timezone(timedelta(hours=-4)))
    fecha = f"{MESES[ahora.month - 1]} {ahora.day}, {ahora.year}"
    ligas = list(dict.fromkeys(p.get("league", sd.get("name", "")) for _c, _sk, sd, p in picks))
    deportes = list(dict.fromkeys(sk for _c, sk, _sd, _p in picks))
    emoji = EMOJI_DEPORTE.get(deportes[0], "🎯") if len(deportes) == 1 else "🎯"
    subtitulo = " · ".join(ligas + ["PARLEY", fecha]).upper()

    filas = []
    cuotas = []
    for i, (conf, sk, sd, p) in enumerate(picks, 1):
        texto, mercado = _texto_pick(p)
        es_local = p.get("pick_team") == p.get("home_team")
        rival = p.get("away_team") if es_local else p.get("home_team")
        abbr = p.get("home_abbr") if es_local else p.get("away_abbr")
        hora = f" · {e(p.get('match_time'))}" if p.get("match_time") else ""
        ml = _ml_del_pick(p)
        cuotas.append(ml)
        grande = e(ml) if ml else f"{int(conf)}%"
        chico = f"NIVEL CONFIANZA {int(conf)}%" if ml else "NIVEL CONFIANZA"
        filas.append(f"""
  <div class="pick">
    <div class="logo">{e(abbr or '')}</div>
    <div class="info">
      <div class="n">PICK #{i} · {e(mercado)}</div>
      <div class="eq">{e(texto)}</div>
      <div class="pt">{EMOJI_DEPORTE.get(sk, '🎯')} vs {e(rival or '')}{hora}</div>
    </div>
    <div class="cuota"><b>{grande}</b><span>{chico}</span></div>
  </div>""")

    if cuotas and all(cuotas):
        factor = 1.0
        for c in cuotas:
            factor *= _decimal(c)
        caja = f"""<div class="t">FACTOR DE VALOR COMBINADO</div>
    <div class="big"><small>×</small>{factor:.2f}</div>
    <div class="nota">dato informativo · no es una promesa de pago</div>"""
    else:
        media = round(sum(c for c, *_ in picks) / len(picks))
        caja = f"""<div class="t">CONFIANZA PROMEDIO DEL PARLEY</div>
    <div class="big">{media}<small>%</small></div>
    <div class="nota">dato informativo · no es una promesa de pago</div>"""

    compacto = "" if alto >= 1920 else (
        ".head{padding:40px 40px 30px}.head .gift{font-size:44px}.head h1{font-size:96px;margin-top:4px}"
        ".head .sub{font-size:28px;margin-top:8px}.aviso{font-size:20px;padding:16px 20px}"
        ".liga{font-size:36px;margin:30px 0 24px}.pick{padding:26px 34px;margin-bottom:20px}"
        ".logo{flex-basis:96px;height:96px;font-size:38px}.eq{font-size:48px}.cuota b{font-size:60px}"
        ".secc{font-size:32px;margin:18px 0 18px}.caja{padding:26px 30px}.caja .big{font-size:96px}"
        ".disc,.legal{display:none}.pie{padding:26px 50px}"
    )
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Oswald:wght@400;500;600&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1080px;height:1920px;background:#0b111c}}
.card{{width:1080px;height:1920px;font-family:Oswald,sans-serif;color:#f2f2f2;background:#0b111c;display:flex;flex-direction:column}}
.head{{background:linear-gradient(110deg,#c08f12 0%,#e8b92a 45%,#f2d06b 100%);text-align:center;padding:90px 40px 46px}}
.head .gift{{font-size:64px;line-height:1}}
.head h1{{font-family:Anton,sans-serif;font-size:132px;color:#151007;letter-spacing:1px;line-height:1.05;margin-top:10px}}
.head .sub{{font-weight:600;font-size:34px;letter-spacing:6px;color:#2a1f05;margin-top:16px}}
.rainbow{{height:8px;background:linear-gradient(90deg,#ff4d4d,#ffb84d,#4ddc7a,#4da6ff,#a64dff)}}
.aviso{{background:#140f03;border-bottom:3px solid #e8b92a;color:#f2c14e;font-weight:600;font-size:24px;letter-spacing:2px;text-align:center;padding:24px 20px}}
.liga{{text-align:center;font-weight:600;font-size:44px;letter-spacing:9px;color:#f2c14e;margin:58px 0 40px}}
.pick{{display:flex;align-items:center;gap:34px;margin:0 50px 34px;padding:44px 40px;background:#161d2b;border:2px solid #252e40;border-left:9px solid #f2c14e;border-radius:22px}}
.logo{{flex:0 0 116px;height:116px;border-radius:50%;background:#fff;color:#0f1d3d;display:flex;align-items:center;justify-content:center;font-family:Anton,sans-serif;font-size:46px}}
.info{{flex:1;min-width:0}}
.n{{font-size:26px;letter-spacing:3px;color:#9fb0cc}}
.eq{{font-family:Anton,sans-serif;font-size:58px;line-height:1.1;margin:6px 0 8px}}
.pt{{font-size:28px;color:#c9d2e4}}
.cuota{{text-align:right;flex:0 0 auto}}
.cuota b{{display:block;font-family:Anton,sans-serif;font-size:72px;color:#f2c14e;line-height:1}}
.cuota span{{display:block;font-size:20px;letter-spacing:3px;color:#c9d2e4;margin-top:10px}}
.secc{{text-align:center;font-weight:600;font-size:38px;letter-spacing:8px;color:#f2c14e;margin:30px 0 30px}}
.caja{{margin:0 50px;padding:44px 30px;background:#141a22;border:2px solid #2a3140;border-radius:22px;text-align:center}}
.caja .t{{font-size:28px;letter-spacing:6px;color:#c9d2e4}}
.caja .big{{font-family:Anton,sans-serif;font-size:130px;color:#f2c14e;line-height:1.1}}
.caja .big small{{font-size:70px}}
.caja .nota{{font-style:italic;font-size:26px;color:#9fb0cc}}
.disc{{text-align:center;font-size:24px;color:#c9d2e4;margin:30px 60px 0}}
.pie{{margin-top:auto;background:#070b12;display:flex;justify-content:space-between;align-items:center;padding:40px 50px;border-top:2px solid #1c2331}}
.marca{{display:flex;align-items:center;gap:18px}}
.marca .tr{{font-size:56px}}
.marca b{{display:block;font-family:Anton,sans-serif;font-size:44px;color:#f2c14e}}
.marca span{{font-size:22px;letter-spacing:4px;color:#9fb0cc}}
.fecha{{text-align:right}}
.fecha b{{display:block;font-family:Anton,sans-serif;font-size:34px;color:#f2c14e}}
.fecha span{{font-size:22px;letter-spacing:3px;color:#9fb0cc}}
.legal{{background:#0b111c;text-align:center;font-size:22px;letter-spacing:2px;color:#9fb0cc;padding:26px 20px}}
{compacto}
</style></head><body><div class="card">
<div class="head"><div class="gift">🎯</div><h1>PICKS DEL DÍA</h1><div class="sub">{e(subtitulo)}</div></div>
<div class="rainbow"></div>
<div class="aviso">🔞 CONTENIDO INFORMATIVO · SOLO ANÁLISIS DEPORTIVO · +18 · JUEGA CON RESPONSABILIDAD</div>
<div class="liga">{emoji} {e(" · ".join(ligas).upper())} {emoji}</div>
{''.join(filas)}
<div class="secc">⚡ ANÁLISIS DEL PARLEY ⚡</div>
<div class="caja">{caja}</div>
<div class="disc">📊 Análisis basado en forma reciente, localía y estadísticas de temporada. Los resultados deportivos son impredecibles; esto es opinión, no garantía.</div>
<div class="pie">
  <div class="marca"><div class="tr">🏆</div><div><b>PARLEYSPORTS90</b><span>ANÁLISIS DEPORTIVO</span></div></div>
  <div class="fecha"><b>{e(fecha)}</b><span>{e(" · ".join(ligas).upper())} {emoji}</span></div>
</div>
<div class="legal">⚠ JUEGA CON RESPONSABILIDAD · SOLO PARA MAYORES DE 18 AÑOS</div>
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


def render(html_str, out_path, alto=1920):
    """Renderiza la tarjeta a 1080 x alto. Si el contenido no cabe, lo escala para que entre completo.
    TikTok usa alto=1920; Instagram, alto=1350 (formato 4:5). Un .jpg sale en JPEG."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": alto})
        page.set_content(html_str, wait_until="networkidle")
        page.evaluate(
            """(alto) => {
                const c = document.querySelector('.card');
                document.body.style.height = alto + 'px';
                document.body.style.overflow = 'hidden';
                c.style.height = 'auto';
                c.style.minHeight = alto + 'px';
                const h = c.scrollHeight;
                if (h > alto) {
                    c.style.transformOrigin = 'top center';
                    c.style.transform = 'scale(' + (alto / h) + ')';
                }
            }""",
            alto,
        )
        extra = {"type": "jpeg", "quality": 92} if out_path.lower().endswith((".jpg", ".jpeg")) else {}
        page.screenshot(path=out_path, clip={"x": 0, "y": 0, "width": 1080, "height": alto}, **extra)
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
