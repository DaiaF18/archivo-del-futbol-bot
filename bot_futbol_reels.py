"""Bot automático de Reels 9:16 (Verde Cancha & Dorado) para 'Archivo del Fútbol'.

Identidad visual fiel a Archivo del Fútbol:
- Paleta: Verde cancha oscuro (#0B2218) + Dorado vintage (#F2C94C) + Blanco puro.
- Pastilla superior centrada con capítulo por beat (ej: 'RÍO DE JANEIRO · 1950', 'EL GOL QUE HELÓ EL ESTADIO')
  y subtítulo 'ARCHIVO DEL FÚTBOL' o 'RECREACIÓN CON IA' (solo cuando una escena antigua usa recreación IA).
- Gráficos verticales de barras comparativas y tarjetas de datos verificados en verde y dorado.
- Mapas satelitales reales (Esri World_Imagery) con pin dorado en el estadio o ciudad histórica.
- Flujo dual alternado:
  1. HISTORIA (archivo documental, leyendas, mundiales): fotos reales de archivo + mapa + gráfico + recreación
     histórica opcional con etiqueta 'RECREACIÓN CON IA'.
  2. NOTICIAS (actualidad fútbol): 100% fotos reales modernas + mapa + gráfico (CERO recreaciones IA).
- Subtítulos karaoke palabra por palabra (edge-tts WordBoundary) resaltados en dorado (#F2C94C).
- Publicación en Facebook vía publish_facebook_video.py (--mode reel) + respaldo automático en Google Drive.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import html
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.parse
import urllib.request
import zlib

import bot_futbol_tarjetas as base
import drive_backup
import notify_ready
import publish_make_webhook

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEO_HISTORY_PATH = os.path.join(BASE_DIR, "history_videos.json")
OUT_VIDEO_DIR = os.path.join(BASE_DIR, "out_video")
FONTS_DIR = os.path.join(BASE_DIR, "fonts")
AUDIO_DIR = os.path.join(BASE_DIR, "assets", "audio")

VIDEO_INTERVAL_MINUTES = 540  # ~9h enfriamiento para cron cada 12h (2 Reels/día sin saltos por cola de Actions)
DEFAULT_TTS_VOICE = "es-MX-JorgeNeural"
DEFAULT_TTS_RATE = "+5%"
REEL_WIDTH = 1080
REEL_HEIGHT = 1920
REEL_FPS = 30
MIN_DURATION_SEC = 10.0
MAX_DURATION_SEC = 85.0
MAX_AI_RECREATIONS_PER_HISTORICAL_REEL = 2

MOOD_TO_BED = {
    "epic": "bed_tension.mp3",
    "tension": "bed_tension.mp3",
    "documentary": "bed_science.mp3",
    "science": "bed_science.mp3",
    "classic": "bed_nature.mp3",
    "nature": "bed_nature.mp3",
}


def load_video_history():
    return base.load_history(VIDEO_HISTORY_PATH)


def save_video_history(hist):
    base.save_history(hist, VIDEO_HISTORY_PATH)


def call_gemini_historical_reel(api_key, story, wiki_extract):
    prompt = f"""Eres el guionista y director visual de Reels de "Archivo del Fútbol" (documentales cortos 9:16 de historia del fútbol en español para Latinoamérica, estilo épico, ritmo ágil e inmersivo).

HISTORIA VERIFICADA A NARRAR:
- Época / lugar: {story['era']}
- Título base: {story['title']}
- Estadio / ciudad: {story['place']} ({story['country']}) — coords exactas: lat={story['lat']}, lon={story['lon']}
- Datos verificados clave: {story['facts']}
- Extracto Wikipedia: {wiki_extract}
- Artículos Wikipedia relacionados para fotos reales: {json.dumps([story['wiki_en']] + (story.get('wiki_extra') or []), ensure_ascii=False)}

DISEÑA UN STORYBOARD DOCUMENTAL DE **6 A 8 BEATS** (26 a 40 segundos totales):
Tipos de plano permitidos ("visual_type"):
1. "photo" (3 a 5 beats): Fotos REALES de archivo (Wikipedia / Wikimedia Commons) del estadio, jugadores, selección o época real.
2. "ai_recreation" (OPCIONAL, MÁXIMO 2 beats, solo para momentos históricos sin foto libre disponible; el sistema le pondrá automáticamente la etiqueta "RECREACIÓN CON IA"):
   - Incluye "ai_prompt" en inglés (estilo fotografía documental vintage de época, sin texto ni marcas).
3. "map" (1 beat obligatorio): Mapa satelital real del estadio o ciudad histórica usando lat={story['lat']}, lon={story['lon']}, zoom=6 o 7. Pon sfx="pop".
4. "graphic" (1 o 2 beats): Tarjeta de datos verificados en verde y dorado.
   - Si hay 2 cifras reales comparables (ej. capacidad oficial vs asistentes estimados, goles o minutos), usa "vbars" (barras verticales estilo documental: [{{"label":"OFICIAL","value":"173.850","pct":76,"accent":false}},{{"label":"ESTIMADOS","value":"200.000","pct":100,"accent":true}}]).
   - Si solo hay una cifra o hecho clave, deja "vbars": [] y usa "big_stat" + "points". Pon sfx="pop".

REGLAS DE GUION:
- Cada beat incluye "chapter_tag" (2 a 4 palabras en MAYÚSCULAS para la pastilla dorada superior, ej: "{story['era']}", "SILENCIO TOTAL", "EL GOL IMPOSIBLE").
- Beat 1 (Gancho 0-3s): frase atrapante (7-12 palabras), sfx="impact".
- Beats intermedios: narración envolvente (8-14 palabras), rigor histórico 100%, CERO cifras inventadas.
- Último beat: cierre memorable + pregunta corta para comentarios (sin emojis, sin hashtags, sin URLs en el texto hablado).

RESPONDE ÚNICAMENTE JSON VÁLIDO:
{{
  "has_video": true,
  "section": "ARCHIVO HISTÓRICO",
  "mood": "epic" o "documentary" o "classic",
  "topic_key": "{story['topic_key']}",
  "headline": "Titular épico de máximo 11 palabras",
  "caption": "Resumen envolvente de 2-3 frases para Facebook + 4 hashtags con #.",
  "beats": [
    {{
      "text": "Frase narrada natural en español latinoamericano (8-14 palabras).",
      "chapter_tag": "{story['era']}",
      "visual_type": "photo" o "ai_recreation" o "map" o "graphic",
      "wiki_subject": "título exacto de Wikipedia en inglés para foto real",
      "query": "búsqueda real en inglés de 2-4 palabras",
      "ai_prompt": "solo si visual_type=='ai_recreation': escena documental vintage de época en inglés, sin texto",
      "map": {{
        "place": "{story['place']}",
        "country": "{story['country']}",
        "lat": {story['lat']},
        "lon": {story['lon']},
        "zoom": 6,
        "note": "Dato verificado breve del lugar (máx 10 palabras)"
      }},
      "graphic": {{
        "eyebrow": "DATO HISTÓRICO",
        "big_stat": "cifra real corta (máx 12 chars)",
        "label": "título corto de 3-6 palabras",
        "subtext": "explicación breve verificada",
        "vbars": [],
        "points": ["dato verificado 1", "dato verificado 2"]
      }},
      "sfx": "impact" o "whoosh" o "pop" o "none"
    }}
  ]
}}
"""
    return base.call_gemini_json(api_key, prompt, label="Reel Histórico Fútbol", temperature=0.3)


def call_gemini_news_reel(api_key, items, video_history):
    recent = video_history.get("published", [])[-20:]
    prompt = f"""Eres el editor de Reels de "Archivo del Fútbol" (medio documental 100% fútbol en español para Latinoamérica).

OBJETIVO ESTRICTO (SOLO BOMBAS MUNDIALES — CERO RELLENO):
Revisa la lista de abajo y responde has_video=true ÚNICAMENTE si existe una **BOMBA MUNDIAL DE FÚTBOL** confirmada por **AL MENOS 2 medios con distinto campo "brand"** (incluye ambos IDs en source_ids):
- SÍ CALIFICA: fichaje histórico oficial de superestrella, título o final mayor (Champions, Mundial, Libertadores, Copa América, Eurocopa), goleada histórica, récord histórico roto, escándalo mayor o despido/renuncia bomba de élite.
- PROHIBIDO (responde has_video=false): lesiones rutinarias (esguinces, bajas de semanas, molestias), previas de partidos, alineaciones probables, declaraciones de rutina, rumores sin confirmar o deportes que NO sean fútbol.
- Si no hay una bomba mundial real confirmada por 2 medios, responde has_video=false (el bot publicará automáticamente un Reel de Archivo Histórico).
- Diseña 6 a 8 beats (22 a 34 segundos) basado ÚNICAMENTE en recursos REALES (CERO recreaciones IA en noticias actuales).
- NO repitas ningún topic_key ni el mismo suceso del historial.
- Tipos de plano permitidos: "photo" (3-5 beats, fotos reales), "map" (1 beat con estadio o ciudad real), "graphic" (1-2 beats con cifras verificadas). PROHIBIDO "ai_recreation".

HISTORIAL RECIENTE:
{json.dumps(recent, ensure_ascii=False)}

NOTICIAS DE FÚTBOL DISPONIBLES:
{json.dumps(items, ensure_ascii=False)}

RESPONDE ÚNICAMENTE JSON VÁLIDO:
{{
  "has_video": true o false,
  "news_type": "breaking",
  "section": "ÚLTIMA HORA" o "FICHAJES" o "CHAMPIONS" o "SELECCIONES" o "CONCACAF" o "SUDAMÉRICA",
  "mood": "tension" o "documentary",
  "reason": "motivo breve",
  "topic_key": "slug-en-kebab-case",
  "source_ids": [id_1, id_2],
  "headline": "Titular contundente de máximo 11 palabras",
  "caption": "Resumen verificado de 2-3 frases + 4 hashtags con #.",
  "beats": [
    {{
      "text": "Frase hablada natural en español latinoamericano (7-13 palabras).",
      "chapter_tag": "etiqueta corta de 2-3 palabras en MAYÚSCULAS",
      "visual_type": "photo" o "map" o "graphic",
      "wiki_subject": "título exacto de Wikipedia en inglés del jugador, club o estadio",
      "query": "búsqueda documental real en inglés (2-4 palabras)",
      "map": {{
        "place": "ESTADIO O CIUDAD",
        "country": "PAÍS",
        "lat": 40.4530,
        "lon": -3.6883,
        "zoom": 6,
        "note": "Contexto verificado breve"
      }},
      "graphic": {{
        "eyebrow": "DATO VERIFICADO",
        "big_stat": "cifra real corta",
        "label": "título corto",
        "subtext": "explicación breve",
        "vbars": [],
        "points": ["dato verificado 1", "dato verificado 2"]
      }},
      "sfx": "impact" o "whoosh" o "pop" o "none"
    }}
  ]
}}
"""
    return base.call_gemini_json(api_key, prompt, label="Reel Noticias Fútbol", temperature=0.25)


def probe_media_duration(media_path):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise SystemExit("No se encontró ffprobe para medir la duración.")
    res = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            media_path,
        ],
        capture_output=True, text=True, timeout=15,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise SystemExit(f"No se pudo leer duración de {media_path}: {res.stderr}")
    return float(res.stdout.strip())


async def _edge_tts_generate(text, audio_path, voice, rate):
    import edge_tts

    try:
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    word_timings = []
    with open(audio_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                word_timings.append({
                    "text": chunk["text"],
                    "start": start_sec,
                    "end": start_sec + dur_sec,
                })
    return word_timings


def synthesize_voiceover(script_text, audio_path, voice=DEFAULT_TTS_VOICE, rate=DEFAULT_TTS_RATE):
    clean_script = re.sub(r"\s+", " ", script_text).strip()
    word_timings = []
    provider = "edge-tts"
    try:
        word_timings = asyncio.run(_edge_tts_generate(clean_script, audio_path, voice, rate))
        if not os.path.exists(audio_path) or os.path.getsize(audio_path) < 4000:
            raise RuntimeError("Audio generado vacío")
        print(f"[INFO] Voz neural edge-tts ({voice}), palabras sincronizadas: {len(word_timings)}")
    except Exception as e:
        print(f"[WARN] edge-tts falló ({e}), usando fallback gTTS...", file=sys.stderr)
        provider = "gTTS"
        from gtts import gTTS

        tts = gTTS(text=clean_script, lang="es", tld="com.mx", slow=False)
        tts.save(audio_path)
        word_timings = []

    duration = probe_media_duration(audio_path)
    if not word_timings:
        words = clean_script.split()
        if words:
            step = duration / len(words)
            for idx, w in enumerate(words):
                word_timings.append({"text": w, "start": idx * step, "end": (idx + 1) * step})
    return duration, word_timings, provider


def align_beats_to_timings(beats, word_timings, total_duration):
    n_words = len(word_timings)
    beat_counts = [max(1, len(re.findall(r"\S+", b.get("text", "")))) for b in beats]
    total_beat_words = sum(beat_counts)
    aligned = []
    cursor = 0
    for idx, beat in enumerate(beats):
        is_first = (idx == 0)
        is_last = (idx == len(beats) - 1)
        if n_words > 0 and total_beat_words > 0:
            est_len = max(1, int(round(beat_counts[idx] * n_words / total_beat_words)))
            end_idx = n_words - 1 if is_last else min(n_words - 1, cursor + est_len - 1)
            start_sec = 0.0 if is_first else word_timings[min(cursor, n_words - 1)]["start"]
            end_sec = total_duration if is_last else word_timings[min(end_idx + 1, n_words - 1)]["start"]
            cursor = min(n_words - 1, end_idx + 1)
        else:
            frac_s = sum(beat_counts[:idx]) / max(1, total_beat_words)
            frac_e = 1.0 if is_last else sum(beat_counts[: idx + 1]) / max(1, total_beat_words)
            start_sec = frac_s * total_duration
            end_sec = frac_e * total_duration

        if aligned and start_sec < aligned[-1]["end_sec"]:
            start_sec = aligned[-1]["end_sec"]
        if not is_last and end_sec - start_sec < 1.35:
            end_sec = min(total_duration - 0.8, start_sec + 1.35)

        b_copy = dict(beat)
        b_copy["start_sec"] = round(max(0.0, start_sec), 3)
        b_copy["end_sec"] = round(max(b_copy["start_sec"] + 0.8, end_sec), 3)
        aligned.append(b_copy)

    if aligned:
        aligned[-1]["end_sec"] = round(total_duration, 3)
    return aligned


def _format_ass_time(sec):
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = min(99, int(round((sec - int(sec)) * 100)))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass(text):
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def build_karaoke_ass(word_timings, ass_path):
    """Subtítulos karaoke estilo Archivo del Fútbol: blanco grueso + palabra activa en dorado (#F2C94C)."""
    # ASS usa formato BGR: #F2C94C -> R=F2, G=C9, B=4C -> &H004CC9F2&
    active_bgr = "&H004CC9F2&"
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Montserrat,72,&H00FFFFFF,&H004CC9F2,&H00101707,&H9008140C,-1,0,0,0,100,100,0,0,1,7,3,2,65,65,410,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    groups = []
    cur = []
    cur_len = 0
    for wt in word_timings:
        w = wt["text"].strip()
        if not w:
            continue
        if cur and (len(cur) >= 3 or (cur_len + len(w) + 1 > 18)):
            groups.append(cur)
            cur = []
            cur_len = 0
        cur.append(wt)
        cur_len += len(w) + 1
        if w.endswith((".", "?", "!", ",", ";", ":")):
            groups.append(cur)
            cur = []
            cur_len = 0
    if cur:
        groups.append(cur)

    lines = [header]
    for g_idx, grp in enumerate(groups):
        next_group_start = groups[g_idx + 1][0]["start"] if g_idx + 1 < len(groups) else None
        for w_idx, wt in enumerate(grp):
            seg_start = wt["start"]
            if w_idx + 1 < len(grp):
                seg_end = grp[w_idx + 1]["start"]
            elif next_group_start is not None:
                seg_end = min(max(wt["end"] + 0.08, seg_start + 0.14), next_group_start)
            else:
                seg_end = max(wt["end"] + 0.30, seg_start + 0.25)
            if seg_end <= seg_start + 0.04:
                seg_end = seg_start + 0.08

            styled_parts = []
            for j, item in enumerate(grp):
                word_txt = _escape_ass(item["text"].upper())
                if j == w_idx:
                    styled_parts.append(
                        f"{{\\c{active_bgr}\\fscx108\\fscy108}}{word_txt}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}"
                    )
                else:
                    styled_parts.append(word_txt)
            lines.append(
                f"Dialogue: 0,{_format_ass_time(seg_start)},{_format_ass_time(seg_end)},Default,,0,0,0,,{' '.join(styled_parts)}\n"
            )

    with open(ass_path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    return ass_path


def _latlon_to_tile_xy(lat, lon, zoom):
    lat_c = max(-85.0, min(85.0, float(lat)))
    lon_c = max(-180.0, min(180.0, float(lon)))
    n = 2.0 ** zoom
    xtile_f = (lon_c + 180.0) / 360.0 * n
    lat_rad = math.radians(lat_c)
    ytile_f = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    return xtile_f, ytile_f


def _render_html_to_png(html_str, out_png):
    html_path = out_png + ".html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_str)
    chrome = base.find_chrome()
    prof = os.path.join(OUT_VIDEO_DIR, "chrome_prof")
    os.makedirs(prof, exist_ok=True)
    html_url = "file:///" + os.path.abspath(html_path).replace("\\", "/")
    res = subprocess.run(
        [
            chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
            f"--user-data-dir={prof}",
            f"--window-size={REEL_WIDTH},{REEL_HEIGHT}",
            "--hide-scrollbars",
            "--virtual-time-budget=2500",
            f"--screenshot={os.path.abspath(out_png)}",
            html_url,
        ],
        capture_output=True, text=True, timeout=30,
    )
    if res.returncode != 0 or not os.path.exists(out_png):
        raise SystemExit(f"Falló Chrome headless (rc={res.returncode}): {res.stderr}")
    return out_png


def render_map_png(map_obj, section, out_png):
    """Mapa satelital real (Esri) con identidad verde cancha (#0B2218) y pin dorado (#F2C94C)."""
    m = map_obj or {}
    lat = float(m.get("lat", 0.0))
    lon = float(m.get("lon", 0.0))
    zoom = max(4, min(9, int(m.get("zoom", 6))))
    place = html.escape((m.get("place") or "ESTADIO").upper()[:36])
    country = html.escape((m.get("country") or section or "FÚTBOL").upper()[:30])
    note = html.escape((m.get("note") or "")[:95])

    lat_dir = "N" if lat >= 0 else "S"
    lon_dir = "E" if lon >= 0 else "O"
    coords_str = f"{abs(lat):.2f}° {lat_dir}, {abs(lon):.2f}° {lon_dir}"

    xtile_f, ytile_f = _latlon_to_tile_xy(lat, lon, zoom)
    cx, cy = int(math.floor(xtile_f)), int(math.floor(ytile_f))
    frac_x, frac_y = xtile_f - cx, ytile_f - cy

    tile_size = 420
    tile_dir = os.path.join(os.path.dirname(out_png), f"tiles_{os.path.basename(out_png)}")
    os.makedirs(tile_dir, exist_ok=True)
    n_tiles = 2 ** zoom
    base_imgs_html = []
    ref_imgs_html = []
    downloaded = 0
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            tx = (cx + dx) % n_tiles
            ty = cy + dy
            if ty < 0 or ty >= n_tiles:
                continue
            left_px = (dx + 2) * tile_size
            top_px = (dy + 2) * tile_size
            sat_path = os.path.join(tile_dir, f"sat_{dx+2}_{dy+2}.jpg")
            ref_path = os.path.join(tile_dir, f"ref_{dx+2}_{dy+2}.png")
            sat_url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{ty}/{tx}"
            ref_url = f"https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{zoom}/{ty}/{tx}"
            try:
                req = urllib.request.Request(sat_url, headers={"User-Agent": base.USER_AGENT})
                with urllib.request.urlopen(req, timeout=10) as r:
                    with open(sat_path, "wb") as f:
                        f.write(r.read())
                downloaded += 1
                sat_uri = "file:///" + os.path.abspath(sat_path).replace("\\", "/")
                base_imgs_html.append(f'<img class="tile" src="{sat_uri}" style="left:{left_px}px;top:{top_px}px;" alt="" />')
            except Exception:
                continue
            try:
                req2 = urllib.request.Request(ref_url, headers={"User-Agent": base.USER_AGENT})
                with urllib.request.urlopen(req2, timeout=10) as r2:
                    with open(ref_path, "wb") as f:
                        f.write(r2.read())
                ref_uri = "file:///" + os.path.abspath(ref_path).replace("\\", "/")
                ref_imgs_html.append(f'<img class="tile ref-tile" src="{ref_uri}" style="left:{left_px}px;top:{top_px}px;" alt="" />')
            except Exception:
                continue

    pin_in_grid_x = (2.0 + frac_x) * tile_size
    pin_in_grid_y = (2.0 + frac_y) * tile_size
    target_x, target_y = 540.0, 940.0
    grid_left = target_x - pin_in_grid_x
    grid_top = target_y - pin_in_grid_y
    grid_px = tile_size * 5

    fonts_dir = FONTS_DIR.replace("\\", "/")
    html_str = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="UTF-8"><style>
  @font-face {{ font-family: 'Anton'; src: url('file:///{fonts_dir}/Anton-Regular.ttf') format('truetype'); font-weight: 400; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-SemiBold.ttf') format('truetype'); font-weight: 600; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-Bold.ttf') format('truetype'); font-weight: 700; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-ExtraBold.ttf') format('truetype'); font-weight: 800; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #071710; font-family: 'Montserrat', sans-serif; color: #FFFFFF; }}
  .map-stage {{ position: absolute; inset: 0; overflow: hidden; background: #071710; }}
  .tile-grid {{ position: absolute; width: {grid_px}px; height: {grid_px}px; left: {grid_left:.1f}px; top: {grid_top:.1f}px; }}
  .tile {{ position: absolute; width: {tile_size}px; height: {tile_size}px; display: block; filter: brightness(0.65) contrast(1.16) saturate(0.84); }}
  .ref-tile {{ filter: brightness(1.15) contrast(1.1); }}
  .map-tint {{ position: absolute; inset: 0; background: linear-gradient(to bottom, rgba(7,23,16,0.52) 0%, rgba(11,34,24,0.16) 46%, rgba(7,23,16,0.58) 100%); }}
  .radar-ring-outer {{
    position: absolute; left: {target_x - 165:.1f}px; top: {target_y - 165:.1f}px;
    width: 330px; height: 330px; border-radius: 50%;
    border: 3px solid rgba(242, 201, 76, 0.55);
    background: radial-gradient(circle, rgba(242, 201, 76, 0.28) 0%, rgba(242, 201, 76, 0.05) 60%, transparent 72%);
  }}
  .radar-ring-inner {{
    position: absolute; left: {target_x - 78:.1f}px; top: {target_y - 78:.1f}px;
    width: 156px; height: 156px; border-radius: 50%;
    border: 3.5px dashed rgba(242, 201, 76, 0.90);
  }}
  .pin-core {{
    position: absolute; left: {target_x - 18:.1f}px; top: {target_y - 18:.1f}px;
    width: 36px; height: 36px; border-radius: 50%;
    background: #F2C94C; border: 6px solid #0B2218;
    box-shadow: 0 0 36px rgba(242, 201, 76, 0.95);
  }}
  .callout {{
    position: absolute; left: 74px; right: 74px; top: 300px;
    background: rgba(11, 34, 24, 0.90);
    border: 2px solid rgba(242, 201, 76, 0.60);
    border-left: 9px solid #F2C94C;
    border-radius: 22px; padding: 32px 36px;
    box-shadow: 0 24px 64px rgba(0,0,0,0.68);
  }}
  .country {{ font-size: 22px; font-weight: 800; letter-spacing: 3px; color: #F2C94C; margin-bottom: 8px; }}
  .place {{ font-family: 'Anton', sans-serif; font-size: 56px; line-height: 1.06; letter-spacing: 1px; color: #FFFFFF; margin-bottom: 10px; }}
  .coords {{ font-size: 21px; font-weight: 700; letter-spacing: 1.5px; color: rgba(242, 201, 76, 0.85); margin-bottom: 10px; }}
  .note {{ font-size: 26px; font-weight: 600; line-height: 1.32; color: rgba(235, 245, 240, 0.90); }}
  .attr {{
    position: absolute; right: 44px; bottom: 255px;
    font-size: 18px; font-weight: 600; color: rgba(255,255,255,0.58);
    background: rgba(7,23,16,0.75); padding: 6px 14px; border-radius: 8px;
  }}
</style></head><body>
  <div class="map-stage">
    <div class="tile-grid">{"".join(base_imgs_html)}{"".join(ref_imgs_html)}</div>
    <div class="map-tint"></div>
    <div class="radar-ring-outer"></div>
    <div class="radar-ring-inner"></div>
    <div class="pin-core"></div>
  </div>
  <div class="callout">
    <div class="country">SEDE · {country}</div>
    <div class="place">{place}</div>
    <div class="coords">{coords_str}</div>
    <div class="note">{note}</div>
  </div>
  <div class="attr">MAPA SATELITAL © ESRI</div>
</body></html>"""
    _render_html_to_png(html_str, out_png)
    print(f"[INFO] Mapa satelital verde/dorado renderizado ({place}, teselas={downloaded}/25)")
    return out_png


def render_graphic_png(graphic_obj, section, source_label, out_png):
    """Infografía verde cancha & dorado con soporte para barras verticales comparativas (estilo Londres 1923)."""
    g = graphic_obj or {}
    eyebrow = html.escape((g.get("eyebrow") or section or "DATO VERIFICADO").upper()[:28])
    big_stat = html.escape(str(g.get("big_stat") or "CLAVE").upper()[:16])
    label = html.escape((g.get("label") or "").upper()[:58])
    subtext = html.escape((g.get("subtext") or "")[:110])
    source_esc = html.escape((source_label or "Archivo verificado")[:48])

    stat_len = len(big_stat)
    stat_size = 166 if stat_len <= 6 else (130 if stat_len <= 10 else 96)

    vbars = g.get("vbars") or []
    vbars_html = ""
    if isinstance(vbars, list) and len(vbars) >= 2:
        cols = []
        for vb in vbars[:3]:
            if not isinstance(vb, dict):
                continue
            v_lbl = html.escape(str(vb.get("label", "")).upper()[:20])
            v_val = html.escape(str(vb.get("value", "")).upper()[:14])
            try:
                pct = max(20, min(100, int(vb.get("pct", 60))))
            except Exception:
                pct = 60
            bar_h = int(round(360 * (pct / 100.0)))
            col_cls = "vbar-fill gold" if vb.get("accent") else "vbar-fill emerald"
            cols.append(
                f"""<div class="vbar-col">
                  <div class="vbar-val">{v_val}</div>
                  <div class="vbar-track"><div class="{col_cls}" style="height:{bar_h}px"></div></div>
                  <div class="vbar-lbl">{v_lbl}</div>
                </div>"""
            )
        if len(cols) >= 2:
            vbars_html = f'<div class="vbars-box">{"".join(cols)}</div>'

    points_html = ""
    points = g.get("points") or []
    if not vbars_html and isinstance(points, list) and points:
        p_rows = []
        for pt in points[:3]:
            pt_txt = html.escape(str(pt).strip()[:72])
            if pt_txt:
                p_rows.append(f'<div class="point-row"><span class="point-dot"></span><span>{pt_txt}</span></div>')
        if p_rows:
            points_html = f'<div class="points-box">{"".join(p_rows)}</div>'

    fonts_dir = FONTS_DIR.replace("\\", "/")
    html_str = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="UTF-8"><style>
  @font-face {{ font-family: 'Anton'; src: url('file:///{fonts_dir}/Anton-Regular.ttf') format('truetype'); font-weight: 400; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-SemiBold.ttf') format('truetype'); font-weight: 600; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-Bold.ttf') format('truetype'); font-weight: 700; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-ExtraBold.ttf') format('truetype'); font-weight: 800; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px; height: 1920px; overflow: hidden;
    background: radial-gradient(circle at 50% 35%, #16402D 0%, #0B2218 65%, #06140E 100%);
    font-family: 'Montserrat', sans-serif; color: #FFFFFF;
  }}
  .pitch-lines {{
    position: absolute; inset: 42px;
    border: 2px solid rgba(242, 201, 76, 0.14); border-radius: 26px;
  }}
  .pitch-circle {{
    position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
    width: 520px; height: 520px; border-radius: 50%;
    border: 2px solid rgba(242, 201, 76, 0.10);
  }}
  .card {{
    position: absolute; top: 310px; left: 74px; right: 74px;
    background: rgba(8, 26, 18, 0.90);
    border: 2.5px solid rgba(242, 201, 76, 0.55);
    border-radius: 30px;
    padding: 58px 52px 52px;
    box-shadow: 0 32px 90px rgba(0, 0, 0, 0.65);
    display: flex; flex-direction: column; align-items: center; text-align: center;
  }}
  .eyebrow {{
    display: inline-flex; align-items: center; gap: 12px;
    padding: 10px 24px; border-radius: 999px;
    background: rgba(242, 201, 76, 0.14); border: 2px solid #F2C94C;
    color: #F2C94C; font-size: 22px; font-weight: 800; letter-spacing: 3px;
    margin-bottom: 28px;
  }}
  .dot {{ width: 11px; height: 11px; border-radius: 50%; background: #F2C94C; }}
  .stat {{
    font-family: 'Anton', sans-serif;
    font-size: {stat_size}px; line-height: 1.0; color: #F2C94C;
    letter-spacing: 2px; text-shadow: 0 12px 32px rgba(242, 201, 76, 0.25);
    margin-bottom: 22px;
  }}
  .accent-bar {{ width: 160px; height: 6px; border-radius: 4px; background: #F2C94C; margin-bottom: 24px; }}
  .label {{
    font-family: 'Anton', sans-serif; font-size: 48px; line-height: 1.12;
    letter-spacing: 1px; color: #FFFFFF; margin-bottom: 14px;
  }}
  .subtext {{ font-size: 26px; font-weight: 600; line-height: 1.35; color: rgba(226, 240, 232, 0.86); max-width: 780px; }}
  .vbars-box {{
    width: 100%; margin-top: 38px; padding-top: 28px;
    border-top: 1px solid rgba(242, 201, 76, 0.22);
    display: flex; align-items: flex-end; justify-content: center; gap: 58px;
  }}
  .vbar-col {{ display: flex; flex-direction: column; align-items: center; gap: 14px; width: 220px; }}
  .vbar-val {{ font-family: 'Anton', sans-serif; font-size: 46px; color: #FFFFFF; letter-spacing: 1px; }}
  .vbar-track {{
    width: 120px; height: 360px; display: flex; align-items: flex-end; justify-content: center;
    background: rgba(255,255,255,0.05); border-radius: 16px 16px 8px 8px; padding: 8px;
    border: 1.5px solid rgba(242, 201, 76, 0.20);
  }}
  .vbar-fill {{ width: 100%; border-radius: 10px 10px 4px 4px; }}
  .vbar-fill.emerald {{ background: linear-gradient(180deg, #34C77B, #1A7A4C); }}
  .vbar-fill.gold {{ background: linear-gradient(180deg, #FFE07D, #D4A12A); box-shadow: 0 0 24px rgba(242, 201, 76, 0.35); }}
  .vbar-lbl {{ font-size: 22px; font-weight: 800; letter-spacing: 2px; color: #F2C94C; }}
  .points-box {{
    width: 100%; margin-top: 34px; padding-top: 26px;
    border-top: 1px solid rgba(242, 201, 76, 0.20);
    display: flex; flex-direction: column; gap: 16px; text-align: left;
  }}
  .point-row {{
    display: flex; align-items: center; gap: 18px;
    background: rgba(255,255,255,0.05); border-radius: 16px; padding: 18px 22px;
    font-size: 25px; font-weight: 700; color: #F2F7F4;
  }}
  .point-dot {{ width: 14px; height: 14px; border-radius: 50%; background: #F2C94C; flex-shrink: 0; }}
  .source {{
    margin-top: 32px; font-size: 20px; font-weight: 600; letter-spacing: 1px;
    color: rgba(242, 201, 76, 0.65); text-transform: uppercase;
  }}
</style></head><body>
  <div class="pitch-lines"></div>
  <div class="pitch-circle"></div>
  <div class="card">
    <div class="eyebrow"><span class="dot"></span><span>{eyebrow}</span></div>
    {"" if vbars_html else f'<div class="stat">{big_stat}</div>'}
    <div class="accent-bar"></div>
    <div class="label">{label}</div>
    <div class="subtext">{subtext}</div>
    {vbars_html}
    {points_html}
    <div class="source">FUENTE: {source_esc}</div>
  </div>
</body></html>"""
    return _render_html_to_png(html_str, out_png)


def create_vignette_png(out_png, width=REEL_WIDTH, height=REEL_HEIGHT):
    raw = bytearray()
    for y in range(height):
        if y < 290:
            a = int(round(140 * (1.0 - y / 290.0) ** 1.5))
        elif y > 1160:
            t = (y - 1160) / float(height - 1160)
            a = int(round(200 * (t ** 1.5)))
        else:
            a = 0
        row = bytes([0]) + bytes([7, 23, 16, a]) * width
        raw.extend(row)

    def _chunk(tag, payload):
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    with open(out_png, "wb") as f:
        f.write(png)
    return out_png


def _download_beat_photo(query, wiki_subject, section, dest_path, used_credits, is_historical=False):
    min_year = 1880 if is_historical else 2012
    if wiki_subject:
        cr = base.download_wikipedia_pageimage(wiki_subject, dest_path, min_width=520 if is_historical else 650)
        if cr and cr not in used_credits:
            used_credits.add(cr)
            return cr

    queries = [q for q in (wiki_subject, query) if q]
    for q in queries:
        cr = base.download_best_commons_photo(q, dest_path, min_width=650, min_year=min_year)
        if cr and cr not in used_credits:
            used_credits.add(cr)
            return cr

    for q in queries + base.SECTION_PHOTO_FALLBACKS.get(section, ["football stadium night"]):
        for fn in (base.download_unsplash_photo, base.download_pixabay_photo):
            cr = fn(q, dest_path)
            if cr and cr not in used_credits:
                used_credits.add(cr)
                return cr
        cr = base.download_best_commons_photo(q, dest_path, min_width=650, min_year=2005)
        if cr and cr not in used_credits:
            used_credits.add(cr)
            return cr
    return None


def resolve_beat_media(beats, section, source_label, out_dir, content_mode="historia", api_key=""):
    used_photo_credits = set()
    credits = []
    resolved = []
    ai_count = 0
    is_historical = (content_mode == "historia")

    for idx, beat in enumerate(beats):
        vtype = (beat.get("visual_type") or "photo").strip().lower()
        item = dict(beat)
        item["resolved_type"] = None
        item["media_path"] = None
        item["is_ai"] = False

        if vtype == "map" and isinstance(beat.get("map"), dict) and beat["map"].get("lat") is not None:
            png_path = os.path.join(out_dir, f"beat_{idx:02d}_map.png")
            render_map_png(beat["map"], section, png_path)
            item["resolved_type"] = "map"
            item["media_path"] = png_path
            credits.append("Mapa satelital: Esri")
            resolved.append(item)
            continue

        if vtype == "graphic" and isinstance(beat.get("graphic"), dict):
            png_path = os.path.join(out_dir, f"beat_{idx:02d}_graphic.png")
            render_graphic_png(beat["graphic"], section, source_label, png_path)
            item["resolved_type"] = "graphic"
            item["media_path"] = png_path
            resolved.append(item)
            continue

        if (
            vtype == "ai_recreation"
            and is_historical
            and ai_count < MAX_AI_RECREATIONS_PER_HISTORICAL_REEL
            and api_key
            and (beat.get("ai_prompt") or "").strip()
        ):
            ai_path = os.path.join(out_dir, f"beat_{idx:02d}_ai.png")
            cr = base.generate_historical_ai_recreation(api_key, beat["ai_prompt"], ai_path)
            if cr and os.path.exists(ai_path):
                ai_count += 1
                item["resolved_type"] = "photo"
                item["media_path"] = ai_path
                item["is_ai"] = True
                credits.append(cr)
                resolved.append(item)
                continue

        # Foto real documental / de archivo
        jpg_path = os.path.join(out_dir, f"beat_{idx:02d}_photo.jpg")
        cr = _download_beat_photo(
            (beat.get("query") or "").strip(),
            (beat.get("wiki_subject") or "").strip(),
            section,
            jpg_path,
            used_photo_credits,
            is_historical=is_historical,
        )
        if cr and os.path.exists(jpg_path):
            item["resolved_type"] = "photo"
            item["media_path"] = jpg_path
            credits.append(cr)
        else:
            png_path = os.path.join(out_dir, f"beat_{idx:02d}_fallback.png")
            render_graphic_png(
                {"eyebrow": section, "big_stat": section[:10], "label": beat.get("text", "")[:50], "subtext": ""},
                section, source_label, png_path,
            )
            item["resolved_type"] = "graphic"
            item["media_path"] = png_path
        resolved.append(item)

    return resolved, credits


def _escape_drawtext(text):
    return text.replace("\\", r"\\").replace(":", r"\:").replace("'", r"\'").replace("%", r"\%")


def render_beat_clip(beat, idx, out_dir, default_chapter="ARCHIVO DEL FÚTBOL"):
    ffmpeg = shutil.which("ffmpeg")
    dur = max(1.0, float(beat["end_sec"]) - float(beat["start_sec"]))
    frames = max(30, int(round(dur * REEL_FPS)))
    clip_mp4 = os.path.join(out_dir, f"clip_{idx:02d}.mp4")
    media_path = beat["media_path"]
    rtype = beat["resolved_type"]

    font_anton = os.path.join(FONTS_DIR, "Anton-Regular.ttf")
    font_bold = os.path.join(FONTS_DIR, "Montserrat-ExtraBold.ttf")
    if not os.path.exists(font_anton):
        font_anton = font_bold

    if rtype == "map":
        vf = (
            f"scale=1280:2276:force_original_aspect_ratio=increase,crop=1280:2276,setsar=1,"
            f"zoompan=z='min(1.0+on*{0.10 / max(1, frames):.5f},1.11)':"
            f"x='iw/2-(iw/zoom/2)':y='ih*0.48-(ih/zoom*0.48)':"
            f"d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
        )
    elif rtype == "graphic":
        vf = (
            f"scale=1200:2134:force_original_aspect_ratio=increase,crop=1200:2134,setsar=1,"
            f"zoompan=z='if(lte(on,10),1.06-on*0.006,min(1.0+(on-10)*0.0004,1.04))':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
        )
    else:
        move = idx % 4
        if move == 0:
            vf = (
                f"scale=1400:2488:force_original_aspect_ratio=increase,crop=1400:2488,setsar=1,"
                f"zoompan=z='min(1.0+on*{0.13 / max(1, frames):.5f},1.14)':"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS},eq=contrast=1.06:saturation=1.04"
            )
        elif move == 1:
            vf = (
                f"scale=1460:1920:force_original_aspect_ratio=increase,crop=1460:1920,setsar=1,"
                f"crop={REEL_WIDTH}:{REEL_HEIGHT}:x='(in_w-out_w)*t/{dur:.3f}':y=0,"
                f"fps={REEL_FPS},eq=contrast=1.06:saturation=1.04"
            )
        elif move == 2:
            vf = (
                f"scale=1460:1920:force_original_aspect_ratio=increase,crop=1460:1920,setsar=1,"
                f"crop={REEL_WIDTH}:{REEL_HEIGHT}:x='(in_w-out_w)*(1-t/{dur:.3f})':y=0,"
                f"fps={REEL_FPS},eq=contrast=1.06:saturation=1.04"
            )
        else:
            vf = (
                f"scale=1400:2488:force_original_aspect_ratio=increase,crop=1400:2488,setsar=1,"
                f"zoompan=z='max(1.14-on*{0.13 / max(1, frames):.5f},1.01)':"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS},eq=contrast=1.06:saturation=1.04"
            )

    # Pastilla superior centrada verde oscuro + borde dorado + capítulo del beat (identidad exacta de Londres 1923)
    chapter_raw = (beat.get("chapter_tag") or default_chapter).strip().upper()[:26]
    chapter_esc = _escape_drawtext(chapter_raw)
    pill_w = max(320, min(860, len(chapter_raw) * 24 + 96))
    pill_x = int((REEL_WIDTH - pill_w) // 2)
    sub_label = "RECREACIÓN CON IA" if beat.get("is_ai") else "ARCHIVO DEL FÚTBOL"
    sub_esc = _escape_drawtext(sub_label)
    sub_color = "0xF2C94C@0.98" if beat.get("is_ai") else "white@0.92"
    sub_w = max(250, min(420, len(sub_label) * 15 + 44))
    sub_x = int((REEL_WIDTH - sub_w) // 2)

    vf += (
        f",drawbox=x={pill_x}:y=120:w={pill_w}:h=72:color=0x0B2218@0.92:t=fill"
        f",drawbox=x={pill_x}:y=120:w={pill_w}:h=72:color=0xF2C94C@0.95:t=3"
        f",drawtext=fontfile='{font_anton}':text='{chapter_esc}':fontcolor=0xF2C94C:fontsize=38:"
        f"x=(w-text_w)/2:y=135"
        f",drawbox=x={sub_x}:y=198:w={sub_w}:h=34:color=0x071710@0.72:t=fill"
        f",drawtext=fontfile='{font_bold}':text='{sub_esc}':fontcolor={sub_color}:fontsize=20:"
        f"x=(w-text_w)/2:y=205:shadowcolor=0x000000@0.75:shadowx=0:shadowy=2"
        f",format=yuv420p"
    )

    cmd = [
        ffmpeg, "-y",
        "-loop", "1", "-t", f"{dur:.3f}", "-i", media_path,
        "-t", f"{dur:.3f}",
        "-an", "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
        "-r", str(REEL_FPS), "-pix_fmt", "yuv420p",
        clip_mp4,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0 or not os.path.exists(clip_mp4):
        raise SystemExit(f"Falló render del beat {idx} ({rtype}):\n{res.stderr[-1000:]}")
    return clip_mp4


def mix_audio_track(voice_path, beats, mood, total_duration, out_audio):
    ffmpeg = shutil.which("ffmpeg")
    bed_name = MOOD_TO_BED.get(mood, "bed_tension.mp3")
    bed_path = os.path.join(AUDIO_DIR, bed_name)

    sfx_map = {
        "impact": os.path.join(AUDIO_DIR, "sfx_impact.mp3"),
        "whoosh": os.path.join(AUDIO_DIR, "sfx_whoosh.mp3"),
        "pop": os.path.join(AUDIO_DIR, "sfx_pop.mp3"),
    }

    sfx_events = []
    last_sfx_t = -9.0
    for idx, beat in enumerate(beats):
        sfx_kind = (beat.get("sfx") or "none").strip().lower()
        if idx == 0 and sfx_kind == "none":
            sfx_kind = "impact"
        if sfx_kind not in sfx_map or not os.path.exists(sfx_map[sfx_kind]):
            continue
        t_sec = max(0.0, float(beat["start_sec"]))
        if t_sec - last_sfx_t < 1.6 and idx > 0:
            continue
        sfx_events.append((sfx_kind, int(round(t_sec * 1000))))
        last_sfx_t = t_sec

    cmd = [ffmpeg, "-y", "-i", voice_path]
    has_bed = os.path.exists(bed_path)
    if has_bed:
        cmd.extend(["-stream_loop", "-1", "-i", bed_path])

    sfx_start_idx = 2 if has_bed else 1
    for kind, _ in sfx_events:
        cmd.extend(["-i", sfx_map[kind]])

    filters = [
        "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"highpass=f=85,loudnorm=I=-15:TP=-1.5:LRA=9,apad,atrim=0:{total_duration:.3f},asplit=2[v_main][v_sc]"
    ]
    mix_labels = ["[v_main]"]
    if has_bed:
        fade_out_start = max(0.5, total_duration - 1.2)
        filters.append(
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{total_duration:.3f},volume=0.22,"
            f"afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out_start:.3f}:d=1.2[bed_raw]"
        )
        filters.append("[bed_raw][v_sc]sidechaincompress=threshold=0.025:ratio=4.5:attack=20:release=260[bed_duck]")
        mix_labels.append("[bed_duck]")

    for i, (kind, delay_ms) in enumerate(sfx_events):
        inp = sfx_start_idx + i
        vol = "0.40" if kind == "impact" else ("0.35" if kind == "pop" else "0.32")
        filters.append(
            f"[{inp}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={vol},adelay={delay_ms}|{delay_ms},apad,atrim=0:{total_duration:.3f}[sfx{i}]"
        )
        mix_labels.append(f"[sfx{i}]")

    filters.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,alimiter=limit=0.95[aout]")
    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[aout]",
        "-t", f"{total_duration:.3f}",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        out_audio,
    ])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if res.returncode != 0 or not os.path.exists(out_audio):
        raise SystemExit(f"Falló mezcla de audio:\n{res.stderr[-1200:]}")
    return out_audio


def render_reel(resolved_beats, voice_path, ass_path, out_mp4, default_chapter, mood, total_duration, out_dir):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("No se encontró ffmpeg en el sistema.")

    clip_paths = [render_beat_clip(b, i, out_dir, default_chapter=default_chapter) for i, b in enumerate(resolved_beats)]
    concat_list = os.path.join(out_dir, "concat.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for cp in clip_paths:
            safe_cp = os.path.abspath(cp).replace("'", "'\\''")
            f.write(f"file '{safe_cp}'\n")

    mixed_audio = os.path.join(out_dir, "mix.m4a")
    mix_audio_track(voice_path, resolved_beats, mood, total_duration, mixed_audio)

    vignette_png = os.path.join(out_dir, "vignette.png")
    create_vignette_png(vignette_png)

    ass_escaped = ass_path.replace("\\", "/").replace(":", r"\:")
    fonts_escaped = FONTS_DIR.replace("\\", "/").replace(":", r"\:")
    vf = f"[0:v][1:v]overlay=0:0:format=auto,ass='{ass_escaped}':fontsdir='{fonts_escaped}',format=yuv420p[vout]"

    cmd = [
        ffmpeg, "-y",
        "-f", "concat", "-safe", "0", "-i", concat_list,
        "-i", vignette_png,
        "-i", mixed_audio,
        "-filter_complex", vf,
        "-map", "[vout]",
        "-map", "2:a:0",
        "-t", f"{total_duration:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "21",
        "-maxrate", "3200k", "-bufsize", "6400k",
        "-r", str(REEL_FPS), "-g", str(REEL_FPS * 2),
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        out_mp4,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    if res.returncode != 0 or not os.path.exists(out_mp4):
        raise SystemExit(f"Falló ensamble final del Reel:\n{res.stderr[-1500:]}")
    return total_duration


def main():
    parser = argparse.ArgumentParser(description="Genera y publica Reels 9:16 para Archivo del Fútbol.")
    parser.add_argument("--dry-run", action="store_true", help="Renderiza el MP4 local sin subir a Facebook.")
    parser.add_argument("--force", action="store_true", help="Ignora el enfriamiento de 3 horas.")
    parser.add_argument("--mode", choices=["auto", "historia", "noticias"], default="auto")
    parser.add_argument(
        "--state",
        choices=["draft", "published"],
        default=os.environ.get("VIDEO_PUBLISH_STATE", "draft"),
    )
    args = parser.parse_args()

    api_key = base.get_config("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("Falta GEMINI_API_KEY en variables de entorno o en .env")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    video_history = load_video_history()
    mins_since = base.get_minutes_since_last_post(video_history, now_utc)
    if not args.force and not args.dry_run and mins_since is not None and mins_since < VIDEO_INTERVAL_MINUTES:
        print(f"[INFO] Enfriamiento activo ({mins_since:.1f} min < {VIDEO_INTERVAL_MINUTES} min). Omitiendo.")
        return

    content_mode = base.pick_next_content_mode(video_history, requested_mode=args.mode)
    print(f"[INFO] Modo editorial elegido para Reel: {content_mode.upper()}")

    chosen_sources = []
    default_chapter = "ARCHIVO DEL FÚTBOL"

    if content_mode == "noticias":
        items = base.fetch_rss_items(now_utc)
        if len(items) < 2:
            content_mode = "historia"
        else:
            decision = call_gemini_news_reel(api_key, items, video_history)
            if not decision.get("has_video"):
                content_mode = "historia"
            else:
                by_id = {it["id"]: it for it in items}
                chosen_sources = base.dedupe_by_brand([by_id[i] for i in decision.get("source_ids", []) if i in by_id])
                if len(chosen_sources) < 2:
                    print("[INFO] Noticia sin confirmación de 2 medios independientes; cambiando a modo HISTORIA.")
                    content_mode = "historia"
                else:
                    default_chapter = (decision.get("section") or "ÚLTIMA HORA").upper()

    if content_mode == "historia":
        story = base.pick_unused_historical_story(video_history)
        wiki_extract, wiki_url = base.fetch_wikipedia_summary(story["wiki_en"])
        decision = call_gemini_historical_reel(api_key, story, wiki_extract)
        default_chapter = story["era"]
        chosen_sources = [{
            "source": "Archivo Histórico / Wikipedia",
            "published_hn": story["era"],
            "url": wiki_url or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(story['wiki_en'].replace(' ', '_'))}",
        }]

    beats = [b for b in (decision.get("beats") or []) if isinstance(b, dict) and (b.get("text") or "").strip()]
    if len(beats) < 3:
        raise SystemExit(f"Gemini devolvió muy pocos beats ({len(beats)}).")

    section = (decision.get("section") or ("ARCHIVO HISTÓRICO" if content_mode == "historia" else "NOTICIAS")).strip().upper()
    mood = (decision.get("mood") or "epic").strip().lower()
    topic_key = (decision.get("topic_key") or "futbol-reel").strip().lower()
    if any(h.get("topic_key", "").lower() == topic_key for h in video_history.get("published", [])):
        topic_key = f"{topic_key}-{now_utc.strftime('%Y%m%d%H')}"

    os.makedirs(OUT_VIDEO_DIR, exist_ok=True)
    voice_path = os.path.join(OUT_VIDEO_DIR, "voice.mp3")
    ass_path = os.path.join(OUT_VIDEO_DIR, "subtitles.ass")
    mp4_path = os.path.join(OUT_VIDEO_DIR, "reel.mp4")

    full_script = " ".join(b["text"].strip() for b in beats)
    voice = base.get_config("REEL_TTS_VOICE", DEFAULT_TTS_VOICE)
    rate = base.get_config("REEL_TTS_RATE", DEFAULT_TTS_RATE)
    audio_dur, word_timings, tts_provider = synthesize_voiceover(full_script, voice_path, voice=voice, rate=rate)
    total_dur = min(MAX_DURATION_SEC, max(MIN_DURATION_SEC, audio_dur + 0.7))

    aligned_beats = align_beats_to_timings(beats, word_timings, total_dur)
    build_karaoke_ass(word_timings, ass_path)

    source_label = " + ".join(src["source"] for src in chosen_sources[:2])
    resolved_beats, visual_credits = resolve_beat_media(
        aligned_beats, section, source_label, OUT_VIDEO_DIR, content_mode=content_mode, api_key=api_key
    )
    has_ai_recreation = any(rb.get("is_ai") for rb in resolved_beats)

    render_reel(
        resolved_beats=resolved_beats,
        voice_path=voice_path,
        ass_path=ass_path,
        out_mp4=mp4_path,
        default_chapter=default_chapter,
        mood=mood,
        total_duration=total_dur,
        out_dir=OUT_VIDEO_DIR,
    )
    print(f"[INFO] Reel Archivo del Fútbol renderizado: {mp4_path} ({total_dur:.1f}s, {os.path.getsize(mp4_path)} bytes, TTS={tts_provider}, ai={has_ai_recreation})")

    headline = decision["headline"].strip()
    caption_text = (decision.get("caption") or headline).strip()
    header_label = "Fuentes verificadas:" if len(chosen_sources) > 1 else "Fuente verificada:"
    comment_lines = [header_label]
    for src in chosen_sources[:2]:
        comment_lines.append(f"- {src['source']} ({src['published_hn']}): {src['url']}")
    uniq_credits = list(dict.fromkeys(visual_credits))
    if uniq_credits:
        comment_lines.append("Créditos visuales: " + " | ".join(uniq_credits[:4]))
    comment_text = "\n".join(comment_lines)

    desc_file = os.path.join(OUT_VIDEO_DIR, "caption.txt")
    cmt_file = os.path.join(OUT_VIDEO_DIR, "comment.txt")
    with open(desc_file, "w", encoding="utf-8") as f:
        f.write(caption_text + "\n")
    with open(cmt_file, "w", encoding="utf-8") as f:
        f.write(comment_text + "\n")

    print(f"=== REEL ARCHIVO DEL FÚTBOL [{content_mode} | {section} | state={args.state}] ===")
    print(f"Titular: {headline}\nGuion: {full_script}\n\n{comment_text}")

    if args.dry_run:
        print(f"[DRY-RUN] Reel listo en: {mp4_path}")
        return

    reel_name = drive_backup.build_dated_filename(topic_key or section, ".mp4", now_utc=now_utc)
    paired_txt_name = os.path.splitext(reel_name)[0] + ".txt"
    guion_path = os.path.join(OUT_VIDEO_DIR, "guion_reel.txt")
    with open(guion_path, "w", encoding="utf-8") as gf:
        gf.write(
            f"=== COPY PARA FACEBOOK REEL [{content_mode} | {section}] ===\n"
            f"{caption_text}\n\n"
            f"=== PRIMER COMENTARIO (FUENTES) ===\n"
            f"{comment_text}\n\n"
            f"=== GUION HABLADO ===\n"
            f"{full_script}\n"
        )
    guion_name = drive_backup.build_dated_filename(f"reel-{topic_key or section}", ".txt", now_utc=now_utc)

    drive_only = base.get_config("DRIVE_ONLY", "").strip().lower() in ("1", "true", "yes", "on")
    if drive_only:
        print("[INFO] Modo DRIVE_ONLY activo ($0/mes): subiendo Reel + copy listo a Google Drive...")
        folder_reels = base.get_config("GDRIVE_FOLDER_REELS")
        drive_res = drive_backup.upload_file(mp4_path, folder_reels, filename=reel_name)
        drive_backup.backup_asset_safe(guion_path, folder_reels, filename=paired_txt_name)
        drive_backup.backup_asset_safe(guion_path, base.get_config("GDRIVE_FOLDER_GUIONES"), filename=guion_name)
        notify_ready.notify_if_configured(
            "Archivo del Fútbol",
            "reel",
            headline,
            drive_res.get("webViewLink", ""),
            caption_text,
            comment_text,
        )
        print(json.dumps({"mode": "drive_only", "drive_file_id": drive_res["id"], "filename": reel_name, "copy_file": paired_txt_name, "drive_url": drive_res.get("webViewLink", "")}, ensure_ascii=False, indent=2))
        video_history.setdefault("published", []).append({
            "date_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "headline": headline,
            "topic_key": topic_key,
            "content_mode": content_mode,
            "section": section,
            "state": "drive_only",
            "publisher": "drive_only",
            "drive_file_id": drive_res["id"],
            "video_id": "",
            "post_id": "",
        })
        save_video_history(video_history)
        return

    if publish_make_webhook.is_make_enabled():
        print("[INFO] Publicando Reel vía Google Drive + Make.com (app Live de Meta)...")
        drive_res = drive_backup.upload_file(mp4_path, base.get_config("GDRIVE_FOLDER_REELS"), filename=reel_name)
        drive_backup.backup_asset_safe(guion_path, base.get_config("GDRIVE_FOLDER_GUIONES"), filename=guion_name)
        make_res = publish_make_webhook.send_to_make(
            publish_make_webhook.get_webhook_url(),
            {
                "channel": "archivo-del-futbol",
                "fb_page_id": base.get_config("FB_PAGE_ID", "1596219956898742"),
                "media_type": "reel",
                "drive_file_id": drive_res["id"],
                "drive_url": drive_res.get("webViewLink", ""),
                "filename": reel_name,
                "title": headline,
                "message": caption_text,
                "comment": comment_text,
                "section": section,
                "topic_key": topic_key,
                "publish_state": args.state,
            },
        )
        print(json.dumps(make_res, ensure_ascii=False, indent=2))
        video_history.setdefault("published", []).append({
            "date_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "headline": headline,
            "topic_key": topic_key,
            "content_mode": content_mode,
            "section": section,
            "state": args.state,
            "publisher": "make",
            "drive_file_id": drive_res["id"],
            "video_id": "",
            "post_id": "",
        })
        save_video_history(video_history)
        return

    pub_script = os.path.join(BASE_DIR, "publish_facebook_video.py")
    cmd = [
        sys.executable, pub_script,
        "--mode", "reel",
        "--video", mp4_path,
        "--title", headline,
        "--description-file", desc_file,
        "--comment-file", cmt_file,
        "--state", args.state,
        "--wait-ready",
    ]
    if has_ai_recreation:
        cmd.append("--ai-generated")

    pub_res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if pub_res.returncode != 0:
        raise SystemExit(f"Falló publicación de Reel en Facebook:\n{pub_res.stderr}\n{pub_res.stdout}")

    print(pub_res.stdout)
    pub_json = json.loads(pub_res.stdout)

    drive_backup.backup_asset_safe(mp4_path, base.get_config("GDRIVE_FOLDER_REELS"), filename=reel_name)
    drive_backup.backup_asset_safe(guion_path, base.get_config("GDRIVE_FOLDER_GUIONES"), filename=guion_name)

    video_history.setdefault("published", []).append({
        "date_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "headline": headline,
        "topic_key": topic_key,
        "content_mode": content_mode,
        "section": section,
        "state": args.state,
        "video_id": pub_json.get("video_id", ""),
        "post_id": pub_json.get("post_id") or "",
    })
    save_video_history(video_history)


if __name__ == "__main__":
    main()
