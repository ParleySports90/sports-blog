"""
Sports Blog Generator
=====================
Uso:
    python main.py build          - Obtiene noticias + resultados + pronosticos y genera el blog
    python main.py scores         - Solo actualiza resultados deportivos
    python main.py news           - Solo actualiza noticias
    python main.py predictions    - Solo genera pronosticos deportivos
    python main.py mlb            - Muestra Guia MLB en consola
    python main.py tracking       - Muestra estadisticas de aciertos en consola
    python main.py schedule       - Regenera automaticamente en horarios definidos
    python main.py open           - Abre el blog en el navegador
    python main.py instagram      - Genera cards PNG para publicar en Instagram
    python main.py ig-publish     - Publica el Pick del Dia en Instagram automaticamente
    python main.py ig-poll        - Publica encuesta del partido mas importante del dia
    python main.py ig-reel        - Genera y publica Reel educativo semanal
    python main.py tiktok-publish - Publica los picks del dia en TikTok via Buffer
    python main.py telegram       - Genera y envia pronosticos a Telegram
    python main.py telegram-setup - Guia interactiva para configurar el bot
"""

import os
import sys
import time
import webbrowser
import schedule as sched
import config
from scraper import fetch_all_feeds
from scores import fetch_all_scores
from predictions import fetch_all_predictions, print_predictions, fetch_daily_lines, fetch_polymarket_sports
from generator import generate_site
from tracker import check_results, print_tracking_stats, get_tracking_data, get_unposted_results, mark_ig_result_posted


def cmd_build():
    """Obtiene noticias, resultados y pronosticos, genera el sitio completo."""
    # Verificar resultados de picks pendientes antes de generar
    print("[*] Verificando resultados de picks pendientes...")
    check_results()

    articles = fetch_all_feeds()
    scores = fetch_all_scores()
    predictions = fetch_all_predictions(
        min_picks=config.MIN_PICKS_PER_SPORT,
        confidence_threshold=config.CONFIDENCE_THRESHOLD,
    )
    lines = fetch_daily_lines()
    polymarket = fetch_polymarket_sports()

    if articles or scores or predictions:
        output = generate_site(articles, scores, predictions, lines, polymarket)
        print(f"\n[OK] Blog listo. Abre el archivo en tu navegador:")
        print(f"     {os.path.abspath(output)}")
    else:
        print("[!] No se obtuvo contenido.")


def cmd_instagram():
    """Genera cards para Instagram con los pronosticos del dia."""
    from instagram import generate_instagram_images, generate_pick_del_dia_card, generate_stats_card, generate_results_card
    print("[*] Generando pronosticos para Instagram...")
    predictions = fetch_all_predictions(
        min_picks=config.MIN_PICKS_PER_SPORT,
        confidence_threshold=config.CONFIDENCE_THRESHOLD,
    )
    tracking = get_tracking_data()
    paths = generate_instagram_images(predictions, tracking)
    pick_path = generate_pick_del_dia_card(predictions)
    if pick_path:
        paths.append(pick_path)
    stats_path = generate_stats_card(tracking)
    if stats_path:
        paths.append(stats_path)
    results = get_unposted_results(days_back=2)
    if results:
        result_path = generate_results_card(results, tracking.get("stats", {}))
        if result_path:
            paths.append(result_path)
    if paths:
        print(f"\n[OK] {len(paths)} cards generados en output/instagram/")
        for p in paths:
            print(f"     {os.path.abspath(p)}")
    else:
        print("[!] No se generaron imagenes.")


def cmd_ig_publish():
    """Publica el Pick del Dia en Instagram via Make.com webhook."""
    from ig_publisher import publish_pick_del_dia
    print("[*] Publicando Pick del Dia en Instagram...")
    predictions = fetch_all_predictions(
        min_picks=config.MIN_PICKS_PER_SPORT,
        confidence_threshold=config.CONFIDENCE_THRESHOLD,
    )
    ok = publish_pick_del_dia(predictions)
    if not ok:
        sys.exit(1)


def cmd_ig_reel():
    """Genera y publica Reel educativo semanal en Instagram."""
    from reels import generate_reel
    from ig_publisher import publish_reel, build_reel_caption
    from telegram_bot import send_reel_notification
    print("[*] Generando Reel educativo...")
    topic_id = None
    if len(sys.argv) > 2:
        topic_id = sys.argv[2]  # python main.py ig-reel run_line
    mp4_path, topic = generate_reel(topic_id=topic_id)
    if not mp4_path or not topic:
        print("[!] No se pudo generar el Reel.")
        sys.exit(1)
    # URL publica en GitHub Pages
    filename = os.path.basename(mp4_path)
    video_url = f"https://parleysports90.github.io/sports-blog/instagram/reels/{filename}"
    caption = build_reel_caption(topic)
    # Notificar por Telegram (descarga manual + caption listo para copiar)
    send_reel_notification(video_url, topic, caption)
    # Intentar publicar via Make.com (opcional, puede no estar configurado)
    publish_reel(video_url, topic)


def cmd_ig_poll():
    """Publica encuesta del partido mas importante del dia."""
    from instagram import generate_poll_card
    from ig_publisher import publish_poll, _best_game_for_poll
    print("[*] Publicando encuesta en Instagram...")
    predictions = fetch_all_predictions(
        min_picks=config.MIN_PICKS_PER_SPORT,
        confidence_threshold=config.CONFIDENCE_THRESHOLD,
    )
    game = _best_game_for_poll(predictions)
    if game:
        generate_poll_card(game)
    ok = publish_poll(predictions)
    if not ok:
        sys.exit(1)


def cmd_ig_result():
    """Publica resultados del pick anterior en Instagram."""
    from ig_publisher import publish_results
    print("[*] Publicando resultados en Instagram...")
    results = get_unposted_results(days_back=2)
    if not results:
        print("[!] Sin resultados nuevos para publicar.")
        return
    tracking = get_tracking_data()
    ok = publish_results(results, tracking.get("stats", {}))
    if ok:
        mark_ig_result_posted([r["id"] for r in results])
        print(f"[OK] {len(results)} resultados marcados como publicados.")
    else:
        sys.exit(1)


def cmd_ig_stats():
    """Publica estadisticas de aciertos en Instagram via Make.com webhook."""
    from ig_publisher import publish_stats
    print("[*] Publicando estadisticas en Instagram...")
    tracking = get_tracking_data()
    ok = publish_stats(tracking)
    if not ok:
        sys.exit(1)


def cmd_tiktok_publish():
    """Publica los picks del dia en TikTok via Buffer (apagado sin TIKTOK_PUBLICAR=1)."""
    from tiktok_publisher import publish_tiktok
    print("[*] Publicando picks del dia en TikTok...")
    predictions = fetch_all_predictions(
        min_picks=config.MIN_PICKS_PER_SPORT,
        confidence_threshold=config.CONFIDENCE_THRESHOLD,
    )
    if not publish_tiktok(predictions):
        sys.exit(1)


def cmd_scores():
    """Solo obtiene resultados y regenera."""
    scores = fetch_all_scores()
    articles = []  # Sin noticias
    if scores:
        output = generate_site(articles, scores)
        print(f"\n[OK] Resultados actualizados: {os.path.abspath(output)}")


def cmd_news():
    """Solo obtiene noticias y regenera."""
    articles = fetch_all_feeds()
    if articles:
        output = generate_site(articles, {})
        print(f"\n[OK] Noticias actualizadas: {os.path.abspath(output)}")


def cmd_schedule():
    """Regenera el blog automaticamente."""
    print(f"[*] Scheduler activo. Horarios: {config.SCHEDULE_TIMES}")
    print("[*] Generando primera version ahora...\n")
    cmd_build()

    for t in config.SCHEDULE_TIMES:
        sched.every().day.at(t).do(cmd_build)

    # Actualizar resultados cada 1 minuto
    sched.every(1).minutes.do(cmd_scores_silent)

    print(f"\n[*] Resultados se actualizan cada 1 minuto.")
    print(f"[*] Build completo a las: {', '.join(config.SCHEDULE_TIMES)}")
    print(f"[*] Esperando... (Ctrl+C para detener)")

    while True:
        sched.run_pending()
        time.sleep(30)


def cmd_predictions():
    """Solo genera pronosticos deportivos."""
    predictions = fetch_all_predictions(
        min_picks=config.MIN_PICKS_PER_SPORT,
        confidence_threshold=config.CONFIDENCE_THRESHOLD,
    )
    print_predictions(predictions)
    # Generar sitio con pronosticos
    articles = fetch_all_feeds()
    scores = fetch_all_scores()
    output = generate_site(articles, scores, predictions)
    print(f"\n[OK] Pronosticos actualizados: {os.path.abspath(output)}")


def cmd_scores_silent():
    """Actualiza resultados sin mucho output."""
    try:
        scores = fetch_all_scores()
        articles = fetch_all_feeds()
        predictions = fetch_all_predictions(
            min_picks=config.MIN_PICKS_PER_SPORT,
            confidence_threshold=config.CONFIDENCE_THRESHOLD,
        )
        generate_site(articles, scores, predictions)
    except Exception as e:
        print(f"[ERROR] Actualizacion fallida: {e}")


def cmd_mlb():
    """Muestra la Guia MLB del dia en consola."""
    from mlb_guide import generate_mlb_guide, print_mlb_guide
    matchups = generate_mlb_guide()
    print_mlb_guide(matchups)


def cmd_tracking():
    """Muestra estadisticas de tracking de aciertos."""
    check_results()
    print_tracking_stats()


def cmd_open():
    """Abre el blog en el navegador."""
    path = os.path.abspath(os.path.join(config.OUTPUT_DIR, "index.html"))
    if os.path.exists(path):
        webbrowser.open(f"file:///{path}")
        print(f"[OK] Abriendo: {path}")
    else:
        print("[!] El blog no existe. Ejecuta 'python main.py build' primero.")


def cmd_telegram():
    """Genera y envia pronosticos a Telegram."""
    from telegram_bot import generate_and_send
    generate_and_send()


def cmd_telegram_setup():
    """Guia interactiva para configurar el bot de Telegram."""
    from telegram_bot import telegram_setup
    telegram_setup()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return

    command = sys.argv[1].lower()

    if command == "build":
        cmd_build()
    elif command == "scores":
        cmd_scores()
    elif command == "news":
        cmd_news()
    elif command == "predictions":
        cmd_predictions()
    elif command == "mlb":
        cmd_mlb()
    elif command == "tracking":
        cmd_tracking()
    elif command == "schedule":
        cmd_schedule()
    elif command == "open":
        cmd_open()
    elif command == "instagram":
        cmd_instagram()
    elif command == "ig-publish":
        cmd_ig_publish()
    elif command == "ig-reel":
        cmd_ig_reel()
    elif command == "ig-poll":
        cmd_ig_poll()
    elif command == "ig-result":
        cmd_ig_result()
    elif command == "tiktok-publish":
        cmd_tiktok_publish()
    elif command == "ig-stats":
        cmd_ig_stats()
    elif command == "telegram":
        cmd_telegram()
    elif command == "telegram-setup":
        cmd_telegram_setup()
    else:
        print(f"[ERROR] Comando desconocido: {command}")
        print(__doc__)


if __name__ == "__main__":
    main()
