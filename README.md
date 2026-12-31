# Archivo del Fútbol — Bot 24/7 (Tarjetas + Reels + Respaldo Google Drive)

Automatización en GitHub Actions ($0 costo, 100% en la nube) para la página de Facebook **Archivo del Fútbol**, con identidad visual Verde Cancha (`#0B2218`) + Dorado Vintage (`#F2C94C`) y respaldo automático en Google Drive.

## Qué incluye
- **`bot_futbol_tarjetas.py`**: tarjetas 1080×1350 estilo 70/30 alternando **Historias/Archivo Histórico del Fútbol** y **Noticias Actuales de Fútbol** (RSS).
- **`bot_futbol_reels.py`**: Reels 9:16 (1080×1920 @ 30fps) con pastilla dorada por capítulo, fotos reales de archivo, mapas satelitales Esri, gráficos verticales comparativos, voz neural (`edge-tts`) con subtítulos karaoke dorados y recreaciones históricas opcionales marcadas `RECREACIÓN CON IA` (solo en modo historia).
- **`drive_backup.py`**: sube copia de cada tarjeta, Reel y guion a `PRODUCTORA YOUTUBE / 02 Canales / Archivo del Fútbol`.

## Secrets de GitHub requeridos
1. **Facebook Page (`Archivo del Fútbol`)**:
   - `FB_PAGE_ID`
   - `FB_PAGE_ACCESS_TOKEN`
   - `FB_EXPECTED_PAGE_NAME` (opcional, por defecto `Archivo del Fútbol`)
2. **IA y fotos gratuitas** (puedes reutilizar tus claves existentes):
   - `GEMINI_API_KEY`
   - `UNSPLASH_ACCESS_KEY`
   - `PIXABAY_API_KEY`
3. **Respaldo automático a Google Drive (opcional)**:
   - `GDRIVE_CLIENT_ID`
   - `GDRIVE_CLIENT_SECRET`
   - `GDRIVE_REFRESH_TOKEN`
