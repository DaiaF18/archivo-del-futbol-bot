"""Bot 24/7 de tarjetas 1080x1350 (estilo 70/30 Verde Cancha & Dorado) para 'Archivo del Fútbol'.

Flujo dual (mezcla editorial):
- Modo HISTORIA / ARCHIVO: historias legendarias, efemérides, mundiales, récords y leyendas del fútbol
  verificadas con Wikipedia + fotos reales de archivo (Wikimedia Commons / Wikipedia) y recreación histórica
  opcional marcada claramente como 'RECREACIÓN CON IA' solo cuando la época antigua no tiene foto disponible.
- Modo NOTICIAS ACTUALES: lee feeds RSS de fútbol (Marca, AS, ESPN, BBC Sport, Guardian, TyC, Mundo Deportivo,
  El País Deportes, France 24 Deportes, Diez Honduras) con 100% fotos reales modernas (CERO IA en noticias).
- Genera tarjeta 1080x1350 con identidad exacta de Archivo del Fútbol (#0B2218 verde oscuro + #F2C94C dorado
  + tipografía condensada Anton + Montserrat), publica en Facebook y respalda automáticamente en Google Drive.
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import datetime
import email.utils
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import drive_backup
import notify_ready
import publish_make_webhook

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
HISTORY_PATH = os.path.join(BASE_DIR, "history.json")
OUT_DIR = os.path.join(BASE_DIR, "out")

HONDURAS_TZ = datetime.timezone(datetime.timedelta(hours=-6))

GENERAL_INTERVAL_MINUTES = 210
BREAKING_INTERVAL_MINUTES = 90
MAX_AGE_HOURS_NEWS = 18

MESES_ES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

# Feeds RSS de fútbol actual verificados en vivo (español e inglés, Europa + Latinoamérica)
FEEDS = [
    ("Marca Primera", "https://e00-marca.uecdn.es/rss/futbol/primera-division.xml", "futbol"),
    ("Marca Internacional", "https://e00-marca.uecdn.es/rss/futbol/futbol-internacional.xml", "futbol"),
    ("AS Fútbol", "https://feeds.as.com/mrss-s/pages/as/site/as.com/section/futbol/portada/", "futbol"),
    ("Mundo Deportivo", "https://www.mundodeportivo.com/rss/futbol", "futbol"),
    ("20minutos Fútbol", "https://www.20minutos.es/rss/deportes/futbol/", "futbol"),
    ("Olé", "https://www.ole.com.ar/rss/ultimas-noticias/", "latam"),
    ("BBC Sport Football", "https://feeds.bbci.co.uk/sport/football/rss.xml", "futbol"),
    ("The Guardian Football", "https://www.theguardian.com/football/rss", "futbol"),
    ("Sky Sports Football", "https://www.skysports.com/rss/12040", "futbol"),
    ("El País Deportes", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/deportes/portada", "futbol"),
    ("France 24 Deportes", "https://www.france24.com/es/deportes/rss", "futbol"),
]

VALID_SECTIONS = {
    "ARCHIVO HISTÓRICO",
    "EFEMÉRIDE",
    "LEYENDAS",
    "MUNDIALES",
    "RÉCORDS",
    "ÚLTIMA HORA",
    "NOTICIAS",
    "FICHAJES",
    "CHAMPIONS",
    "SELECCIONES",
    "CONCACAF",
    "SUDAMÉRICA",
}

HISTORICAL_SECTIONS = {"ARCHIVO HISTÓRICO", "EFEMÉRIDE", "LEYENDAS", "MUNDIALES", "RÉCORDS"}

# Catálogo semilla curado de historias legendarias del fútbol (con artículos reales de Wikipedia para verificación)
HISTORICAL_ARCHIVE = [
    {
        "topic_key": "maracanazo-1950-uruguay-brasil",
        "era": "RÍO DE JANEIRO · 1950",
        "title": "El Maracanazo: el silencio más grande en la historia del fútbol",
        "wiki_en": "Uruguay v Brazil (1950 FIFA World Cup)",
        "wiki_extra": ["Estádio do Maracanã", "Alcides Ghiggia", "Obdulio Varela"],
        "place": "ESTADIO MARACANÁ",
        "country": "BRASIL",
        "lat": -22.9121,
        "lon": -43.2302,
        "facts": "16 de julio de 1950; Uruguay venció 2-1 a Brasil ante casi 200,000 espectadores (173,850 boletos pagados oficiales); goles de Friaça, Schiaffino y Ghiggia.",
    },
    {
        "topic_key": "mano-de-dios-gol-del-siglo-1986",
        "era": "CIUDAD DE MÉXICO · 1986",
        "title": "Los 4 minutos imposibles de Maradona ante Inglaterra en el Azteca",
        "wiki_en": "Argentina v England (1986 FIFA World Cup)",
        "wiki_extra": ["Estadio Azteca", "Diego Maradona"],
        "place": "ESTADIO AZTECA",
        "country": "MÉXICO",
        "lat": 19.3029,
        "lon": -99.1505,
        "facts": "22 de junio de 1986; cuartos de final del Mundial de México; 114,580 espectadores; Maradona anotó la 'Mano de Dios' al 51' y el 'Gol del Siglo' al 55' recorriendo 60 metros en 10 segundos.",
    },
    {
        "topic_key": "milagro-de-estambul-2005-liverpool-milan",
        "era": "ESTAMBUL · 2005",
        "title": "El Milagro de Estambul: 6 minutos que cambiaron la Champions",
        "wiki_en": "2005 UEFA Champions League final",
        "wiki_extra": ["Atatürk Olympic Stadium", "Steven Gerrard", "Jerzy Dudek"],
        "place": "ESTADIO ATATÜRK",
        "country": "TURQUÍA",
        "lat": 41.0745,
        "lon": 28.7656,
        "facts": "25 de mayo de 2005; AC Milan ganaba 3-0 al descanso con goles de Maldini (50 segundos) y doblete de Crespo; Liverpool empató 3-3 en 6 minutos (54', 56', 60') y ganó en penales 3-2.",
    },
    {
        "topic_key": "leicester-city-2016-milagro-5000-1",
        "era": "LEICESTER · 2016",
        "title": "5000 a 1: el milagro imposible del Leicester City en la Premier",
        "wiki_en": "2015–16 Leicester City F.C. season",
        "wiki_extra": ["King Power Stadium", "Claudio Ranieri", "Jamie Vardy"],
        "place": "KING POWER STADIUM",
        "country": "INGLATERRA",
        "lat": 52.6204,
        "lon": -1.1422,
        "facts": "Temporada 2015-16; las casas de apuestas pagaban 5000 a 1 por el título; Leicester ganó la Premier League con 81 puntos, 10 más que el Arsenal, con plantilla valuada muy por debajo del Big Six.",
    },
    {
        "topic_key": "honduras-espana-1982-debut-historico",
        "era": "VALENCIA · 1982",
        "title": "El día que Honduras silenció a España en su propio Mundial",
        "wiki_en": "1982 FIFA World Cup Group 5",
        "wiki_extra": ["Mestalla Stadium", "Honduras national football team"],
        "place": "ESTADIO MESTALLA",
        "country": "ESPAÑA",
        "lat": 39.4747,
        "lon": -0.3583,
        "facts": "16 de junio de 1982; debut mundialista de Honduras ante la anfitriona España en Mestalla; Héctor 'Pecho de Águila' Zelaya anotó al minuto 7; España solo pudo empatar 1-1 de penal al 65'.",
    },
    {
        "topic_key": "dinamarca-euro-1992-vacaciones-campeona",
        "era": "GOTEMBURGO · 1992",
        "title": "Llamados desde la playa: Dinamarca campeona de Europa en 1992",
        "wiki_en": "UEFA Euro 1992",
        "wiki_extra": ["Ullevi", "Peter Schmeichel", "Brian Laudrup"],
        "place": "ESTADIO ULLEVI",
        "country": "SUECIA",
        "lat": 57.7059,
        "lon": 11.9872,
        "facts": "Junio de 1992; Dinamarca no había clasificado y entró apenas 10 días antes tras la descalificación de Yugoslavia; eliminó a Francia y Países Bajos y venció 2-0 a Alemania en la final.",
    },
    {
        "topic_key": "lev-yashin-unico-portero-balon-de-oro-1963",
        "era": "MOSCÚ · 1963",
        "title": "La Araña Negra: el único portero en ganar el Balón de Oro",
        "wiki_en": "Lev Yashin",
        "wiki_extra": ["Luzhniki Stadium", "Ballon d'Or"],
        "place": "MOSCÚ",
        "country": "RUSIA",
        "lat": 55.7158,
        "lon": 37.5537,
        "facts": "Lev Yashin ganó el Balón de Oro en 1963 y sigue siendo el único arquero en lograrlo; atajó más de 150 penales y mantuvo más de 270 porterías en cero con el Dinamo Moscú y la URSS.",
    },
    {
        "topic_key": "partido-del-siglo-italia-alemania-1970",
        "era": "CIUDAD DE MÉXICO · 1970",
        "title": "El Partido del Siglo: 5 goles en la prórroga y Beckenbauer en cabestrillo",
        "wiki_en": "Italy v West Germany (1970 FIFA World Cup)",
        "wiki_extra": ["Estadio Azteca", "Franz Beckenbauer", "Gianni Rivera"],
        "place": "ESTADIO AZTECA",
        "country": "MÉXICO",
        "lat": 19.3029,
        "lon": -99.1505,
        "facts": "17 de junio de 1970; semifinal del Mundial; empate 1-1 en 90' y cinco goles en tiempo extra para el 4-3 de Italia; Franz Beckenbauer jugó la prórroga con el hombro dislocado y el brazo vendado.",
    },
    {
        "topic_key": "escorpion-rene-higuita-wembley-1995",
        "era": "LONDRES · 1995",
        "title": "El Escorpión de Higuita: la atajada más loca que vio Wembley",
        "wiki_en": "René Higuita",
        "wiki_extra": ["Wembley Stadium (1923)", "Jamie Redknapp"],
        "place": "WEMBLEY",
        "country": "INGLATERRA",
        "lat": 51.5560,
        "lon": -0.2795,
        "facts": "6 de septiembre de 1995; amistoso Inglaterra vs Colombia en Wembley; René Higuita despejó un centro-chut de Jamie Redknapp lanzándose de frente y golpeando el balón con ambos talones.",
    },
    {
        "topic_key": "roberto-carlos-tiro-libre-imposible-1997",
        "era": "LYON · 1997",
        "title": "El tiro libre de Roberto Carlos que desafió las leyes de la física",
        "wiki_en": "Roberto Carlos",
        "wiki_extra": ["Stade de Gerland", "Tournoi de France (1997)"],
        "place": "STADE DE GERLAND",
        "country": "FRANCIA",
        "lat": 45.7238,
        "lon": 4.8322,
        "facts": "3 de junio de 1997; Brasil vs Francia en Lyon; disparo desde 35 metros a ~137 km/h con efecto Magnus extremo que rodeó la barrera por fuera y entró pegado al palo ante Fabien Barthez.",
    },
    {
        "topic_key": "hungria-inglaterra-1953-partido-del-siglo-wembley",
        "era": "LONDRES · 1953",
        "title": "6-3 en Wembley: el día que Hungría destruyó el mito invencible de Inglaterra",
        "wiki_en": "Match of the Century (1953 England v Hungary football match)",
        "wiki_extra": ["Ferenc Puskás", "Wembley Stadium (1923)"],
        "place": "WEMBLEY",
        "country": "INGLATERRA",
        "lat": 51.5560,
        "lon": -0.2795,
        "facts": "25 de noviembre de 1953; Inglaterra jamás había perdido en casa ante una selección no británica en 90 años; el Equipo de Oro de Puskás y Hidegkuti la goleó 6-3 con 35 disparos contra 5.",
    },
    {
        "topic_key": "pele-17-anos-mundial-suecia-1958",
        "era": "ESTOCOLMO · 1958",
        "title": "El niño de 17 años que conquistó el mundo en Suecia 1958",
        "wiki_en": "1958 FIFA World Cup final",
        "wiki_extra": ["Pelé", "Råsunda Stadium"],
        "place": "ESTADIO RÅSUNDA",
        "country": "SUECIA",
        "lat": 59.3627,
        "lon": 17.9963,
        "facts": "29 de junio de 1958; Pelé, con apenas 17 años y 249 días, marcó un doblete en la final (5-2 ante Suecia) y 6 goles en las fases finales para darle a Brasil su primer Mundial.",
    },
    {
        "topic_key": "grecia-eurocopa-2004-sorpresa-absoluta",
        "era": "LISBOA · 2004",
        "title": "Grecia 2004: la selección que nunca había ganado un partido de Euro y levantó la copa",
        "wiki_en": "UEFA Euro 2004",
        "wiki_extra": ["Estádio da Luz", "Otto Rehhagel", "Angelos Charisteas"],
        "place": "ESTÁDIO DA LUZ",
        "country": "PORTUGAL",
        "lat": 38.7527,
        "lon": -9.1847,
        "facts": "4 de julio de 2004; dirigida por Otto Rehhagel, Grecia derrotó a Portugal en el partido inaugural (2-1), eliminó a Francia y República Checa y volvió a vencer a Portugal 1-0 en la final sin encajar gol en toda la fase final.",
    },
    {
        "topic_key": "nottingham-forest-brian-clough-dos-copas-europa",
        "era": "MÚNICH · 1979",
        "title": "De segunda división a bicampeón de Europa: la locura del Nottingham Forest",
        "wiki_en": "Nottingham Forest F.C.",
        "wiki_extra": ["Brian Clough", "City Ground"],
        "place": "NOTTINGHAM",
        "country": "INGLATERRA",
        "lat": 52.9400,
        "lon": -1.1328,
        "facts": "Bajo Brian Clough, Nottingham Forest ascendió en 1977, ganó la liga inglesa en 1978 y conquistó dos Copas de Europa consecutivas en 1979 y 1980 — único club con más Champions que ligas locales.",
    },
    {
        "topic_key": "tragedia-de-munich-1958-busby-babes",
        "era": "MÚNICH · 1958",
        "title": "Los Busby Babes: la tragedia aérea de Múnich y la resurrección del United",
        "wiki_en": "Munich air disaster",
        "wiki_extra": ["Old Trafford", "Bobby Charlton", "Matt Busby"],
        "place": "MÚNICH",
        "country": "ALEMANIA",
        "lat": 48.1351,
        "lon": 11.5820,
        "facts": "6 de febrero de 1958; el vuelo 609 de British European Airways se estrelló al despegar en Múnich falleciendo 23 personas, incluidos 8 jugadores del Manchester United; diez años después, el sobreviviente Bobby Charlton levantó la Copa de Europa en 1968.",
    },
    {
        "topic_key": "cabezazo-zidane-final-mundial-2006",
        "era": "BERLÍN · 2006",
        "title": "El último minuto de Zidane: gloria, provocación y tarjeta roja en Berlín",
        "wiki_en": "2006 FIFA World Cup final",
        "wiki_extra": ["Zinedine Zidane", "Olympiastadion (Berlin)"],
        "place": "OLYMPIASTADION",
        "country": "ALEMANIA",
        "lat": 52.5147,
        "lon": 13.2395,
        "facts": "9 de julio de 2006; Zinedine Zidane anotó de panenka al 7' en su último partido profesional, pero fue expulsado al 110' por un cabezazo a Marco Materazzi; Italia ganó la final 5-3 en penales.",
    },
    {
        "topic_key": "brasil-1970-mejor-equipo-historia",
        "era": "MÉXICO · 1970",
        "title": "Brasil 1970: el equipo que reunió a cinco números 10 y ganó todos sus partidos",
        "wiki_en": "1970 FIFA World Cup final",
        "wiki_extra": ["Carlos Alberto Torres", "Pelé", "Jairzinho"],
        "place": "ESTADIO AZTECA",
        "country": "MÉXICO",
        "lat": 19.3029,
        "lon": -99.1505,
        "facts": "21 de junio de 1970; Brasil venció 4-1 a Italia ganando los 6 partidos del torneo (19 goles); Jairzinho marcó en todos los encuentros y Carlos Alberto cerró el mejor gol colectivo de la historia.",
    },
    {
        "topic_key": "roger-milla-camerun-italia-1990",
        "era": "ITALIA · 1990",
        "title": "Roger Milla: salió del retiro a los 38 años y puso a África en el mapa mundial",
        "wiki_en": "Roger Milla",
        "wiki_extra": ["Cameroon national football team", "1990 FIFA World Cup"],
        "place": "NÁPOLES",
        "country": "ITALIA",
        "lat": 40.8279,
        "lon": 14.1931,
        "facts": "Junio de 1990; retirado en Isla Reunión, Roger Milla recibió una llamada presidencial para jugar Italia 90; anotó 4 goles saliendo desde la banca y llevó a Camerún a ser la primera selección africana en cuartos de final.",
    },
    {
        "topic_key": "gol-fantasma-wembley-1966-geoff-hurst",
        "era": "LONDRES · 1966",
        "title": "El gol fantasma de Wembley 1966: la polémica que dividió al fútbol por décadas",
        "wiki_en": "1966 FIFA World Cup final",
        "wiki_extra": ["Geoff Hurst", "Wembley Stadium (1923)"],
        "place": "WEMBLEY",
        "country": "INGLATERRA",
        "lat": 51.5560,
        "lon": -0.2795,
        "facts": "30 de julio de 1966; al minuto 101 de la prórroga ante Alemania Occidental, el disparo de Geoff Hurst golpeó el travesaño y picó sobre la línea; el juez de línea soviético Tofiq Bahramov validó el gol para el 3-2 (final 4-2).",
    },
    {
        "topic_key": "magico-gonzalez-leyenda-el-salvador-cadiz",
        "era": "CÁDIZ · 1982",
        "title": "Mágico González: el genio centroamericano al que Maradona llamó mejor que él",
        "wiki_en": "Mágico González",
        "wiki_extra": ["Cádiz CF", "El Salvador national football team"],
        "place": "CÁDIZ",
        "country": "ESPAÑA",
        "lat": 36.5028,
        "lon": -6.2729,
        "facts": "Jorge 'Mágico' González brilló en España 1982 con El Salvador y se convirtió en ídolo eterno del Cádiz CF; jugó una gira con el FC Barcelona junto a Maradona, quien lo elogió como uno de los mayores talentos que vio.",
    },
    {
        "topic_key": "mineirazo-7-1-alemania-brasil-2014",
        "era": "BELO HORIZONTE · 2014",
        "title": "El 7-1 del Mineirão: los 6 minutos en que Alemania rompió el fútbol moderno",
        "wiki_en": "Brazil v Germany (2014 FIFA World Cup)",
        "wiki_extra": ["Mineirão", "Miroslav Klose", "Toni Kroos"],
        "place": "ESTADIO MINEIRÃO",
        "country": "BRASIL",
        "lat": -19.8659,
        "lon": -43.9711,
        "facts": "8 de julio de 2014; semifinal en Belo Horizonte; Alemania anotó 4 goles en apenas 6 minutos (del 23' al 29') para ponerse 5-0 al descanso y ganar 7-1; Miroslav Klose batió el récord histórico con 16 goles en Mundiales.",
    },
    {
        "topic_key": "qatar-2022-final-argentina-francia-lusail",
        "era": "LUSAIL · 2022",
        "title": "Lusail 2022: la final más dramática de la historia de los Mundiales",
        "wiki_en": "2022 FIFA World Cup final",
        "wiki_extra": ["Lusail Stadium", "Lionel Messi", "Kylian Mbappé"],
        "place": "ESTADIO DE LUSAIL",
        "country": "CATAR",
        "lat": 25.4208,
        "lon": 51.4903,
        "facts": "18 de diciembre de 2022; Argentina dominaba 2-0 hasta el 80', Mbappé empató en 97 segundos y firmó un hat-trick (3-3 en 120'); la atajada de Dibu Martínez al 123' y los penales (4-2) coronaron a Messi y Argentina.",
    },
    {
        "topic_key": "cruyff-naranja-mecanica-futbol-total-1974",
        "era": "ALEMANIA · 1974",
        "title": "La Naranja Mecánica de 1974: el equipo que perdió la final pero cambió el fútbol",
        "wiki_en": "Total Football",
        "wiki_extra": ["Johan Cruyff", "1974 FIFA World Cup final"],
        "place": "MÚNICH",
        "country": "ALEMANIA",
        "lat": 48.1731,
        "lon": 11.5467,
        "facts": "Mundial de 1974; Países Bajos de Rinus Michels y Johan Cruyff revolucionó el deporte con el 'Fútbol Total', intercambio constante de posiciones y presión alta; en la final dio 16 pases seguidos antes del penal del 1-0 sin que Alemania tocara el balón.",
    },
    {
        "topic_key": "costa-rica-brasil-2014-grupo-de-la-muerte",
        "era": "BRASIL · 2014",
        "title": "Costa Rica 2014: la Cenicienta de Concacaf que ganó el Grupo de la Muerte",
        "wiki_en": "2014 FIFA World Cup Group D",
        "wiki_extra": ["Keylor Navas", "Costa Rica national football team"],
        "place": "FORTALEZA",
        "country": "BRASIL",
        "lat": -3.8073,
        "lon": -38.5224,
        "facts": "Junio de 2014; emparejada con tres campeones del mundo (Uruguay, Italia e Inglaterra), Costa Rica derrotó 3-1 a Uruguay, 1-0 a Italia y empató 0-0 con Inglaterra para liderar el grupo invicta y caer solo en penales en cuartos ante Países Bajos.",
    },
    {
        "topic_key": "figo-traicion-camp-nou-cochinillo-2002",
        "era": "BARCELONA · 2002",
        "title": "La traición más ruidosa del fútbol: el regreso de Figo al Camp Nou",
        "wiki_en": "Luís Figo",
        "wiki_extra": ["Camp Nou", "El Clásico"],
        "place": "CAMP NOU",
        "country": "ESPAÑA",
        "lat": 41.3809,
        "lon": 2.1228,
        "facts": "23 de noviembre de 2002; tras fichar por el Real Madrid en 2000 por 60 millones de euros, Luís Figo volvió al Camp Nou en un Clásico interrumpido 16 minutos por una lluvia de objetos cuando iba a cobrar un córner.",
    },
    {
        "topic_key": "mano-luis-suarez-uruguay-ghana-2010",
        "era": "JOHANNESBURGO · 2010",
        "title": "La mano de Luis Suárez al 120': el sacrificio que salvó a Uruguay en Sudáfrica",
        "wiki_en": "Uruguay v Ghana (2010 FIFA World Cup)",
        "wiki_extra": ["Luis Suárez", "Soccer City"],
        "place": "SOCCER CITY",
        "country": "SUDÁFRICA",
        "lat": -26.2348,
        "lon": 27.9826,
        "facts": "2 de julio de 2010; cuartos de final del Mundial; en el último minuto de la prórroga (120'), Suárez detuvo un gol seguro con las manos sobre la línea, fue expulsado, Asamoah Gyan estrelló el penal en el travesaño y Uruguay avanzó 4-2 en penales.",
    },
    {
        "topic_key": "corea-italia-2002-byron-moreno-polemica",
        "era": "DAEJEON · 2002",
        "title": "El arbitraje más polémico de los Mundiales: Corea del Sur vs Italia 2002",
        "wiki_en": "2002 FIFA World Cup knockout stage",
        "wiki_extra": ["Byron Moreno", "Francesco Totti", "Ahn Jung-hwan"],
        "place": "DAEJEON",
        "country": "COREA DEL SUR",
        "lat": 36.3653,
        "lon": 127.3249,
        "facts": "18 de junio de 2002; octavos de final; Italia cayó 2-1 con gol de oro de Ahn Jung-hwan tras un penal dudoso, un gol legítimo anulado a Damiano Tommasi y la expulsión de Francesco Totti por supuesta simulación.",
    },
    {
        "topic_key": "remontada-6-1-barcelona-psg-2017",
        "era": "BARCELONA · 2017",
        "title": "6-1 en el Camp Nou: la remontada más imposible de la Champions League",
        "wiki_en": "FC Barcelona 6–1 Paris Saint-Germain F.C.",
        "wiki_extra": ["Camp Nou", "Neymar", "Sergi Roberto"],
        "place": "CAMP NOU",
        "country": "ESPAÑA",
        "lat": 41.3809,
        "lon": 2.1228,
        "facts": "8 de marzo de 2017; tras perder 4-0 en París, el Barcelona marcó tres goles en los últimos 7 minutos (88', 91' y 95' por Sergi Roberto) para convertirse en el único equipo en remontar un 4-0 en la historia de la Champions.",
    },
    {
        "topic_key": "ronaldinho-ovacion-santiago-bernabeu-2005",
        "era": "MADRID · 2005",
        "title": "El día que el Santiago Bernabéu se puso de pie para aplaudir a Ronaldinho",
        "wiki_en": "Ronaldinho",
        "wiki_extra": ["Santiago Bernabéu Stadium", "El Clásico"],
        "place": "SANTIAGO BERNABÉU",
        "country": "ESPAÑA",
        "lat": 40.4530,
        "lon": -3.6883,
        "facts": "19 de noviembre de 2005; FC Barcelona venció 3-0 al Real Madrid; tras dos goles individuales espectaculares de Ronaldinho, la afición rival del Bernabéu lo ovacionó de pie, un gesto casi inédito desde Maradona en 1983.",
    },
    {
        "topic_key": "roberto-baggio-penal-pasadena-1994",
        "era": "PASADENA · 1994",
        "title": "El hombre que murió de pie: el penal de Roberto Baggio en la final de 1994",
        "wiki_en": "1994 FIFA World Cup final",
        "wiki_extra": ["Roberto Baggio", "Rose Bowl (stadium)"],
        "place": "ROSE BOWL",
        "country": "ESTADOS UNIDOS",
        "lat": 34.1613,
        "lon": -118.1676,
        "facts": "17 de julio de 1994; tras cargar a Italia hasta la final con 5 goles en rondas eliminatorias y jugando lesionado, Roberto Baggio mandó por encima del travesaño el penal definitivo y Brasil ganó su cuarto Mundial.",
    },
    {
        "topic_key": "martin-palermo-tres-penales-fallados-1999",
        "era": "LUQUE · 1999",
        "title": "El récord más insólito del fútbol: Martín Palermo falló 3 penales en un mismo partido",
        "wiki_en": "Martín Palermo",
        "wiki_extra": ["1999 Copa América", "Argentina national football team"],
        "place": "LUQUE",
        "country": "PARAGUAY",
        "lat": -25.2700,
        "lon": -57.4872,
        "facts": "4 de julio de 1999; Copa América ante Colombia (derrota 3-0); Martín Palermo erró tres penales en los minutos 5', 76' y 90' — uno al travesaño, uno desviado y otro atajado por Miguel Calero — récord Guinness aún vigente.",
    },
    {
        "topic_key": "garrincha-alegria-del-pueblo-piernas-torcidas",
        "era": "CHILE · 1962",
        "title": "Garrincha: el genio al que los médicos prohibieron jugar y ganó dos Mundiales",
        "wiki_en": "Garrincha",
        "wiki_extra": ["1962 FIFA World Cup", "Brazil national football team"],
        "place": "SANTIAGO",
        "country": "CHILE",
        "lat": -33.4646,
        "lon": -70.6105,
        "facts": "Con una pierna 6 centímetros más corta que la otra y desviación de columna, Garrincha fue figura en 1958 y, tras la lesión de Pelé en 1962, cargó a Brasil hasta el título siendo goleador y mejor jugador del torneo; Brasil nunca perdió un partido que jugó junto a Pelé.",
    },
    {
        "topic_key": "river-boca-final-libertadores-madrid-2018",
        "era": "MADRID · 2018",
        "title": "La final de Libertadores más loca de la historia: River vs Boca en Madrid",
        "wiki_en": "2018 Copa Libertadores finals",
        "wiki_extra": ["Santiago Bernabéu Stadium", "Juan Fernando Quintero"],
        "place": "SANTIAGO BERNABÉU",
        "country": "ESPAÑA",
        "lat": 40.4530,
        "lon": -3.6883,
        "facts": "9 de diciembre de 2018; tras incidentes en Buenos Aires, el Superclásico sudamericano se definió a 10,000 kilómetros en Madrid; River Plate remontó y venció 3-1 en prórroga a Boca Juniors con goles de Pratto, Quintero y Pity Martínez.",
    },
    {
        "topic_key": "ronaldo-misterio-final-francia-1998",
        "era": "PARÍS · 1998",
        "title": "El misterio de París 1998: las horas previas de Ronaldo antes de la final",
        "wiki_en": "1998 FIFA World Cup final",
        "wiki_extra": ["Ronaldo (Brazilian footballer)", "Stade de France"],
        "place": "STADE DE FRANCE",
        "country": "FRANCIA",
        "lat": 48.9244,
        "lon": 2.3601,
        "facts": "12 de julio de 1998; horas antes de enfrentar a Francia, Ronaldo Nazário sufrió convulsiones en el hotel, fue sacado de la planilla inicial y reincorporado 45 minutos antes del pitazo; Francia ganó 3-0 con doblete de Zidane.",
    },
    {
        "topic_key": "iniesta-gol-final-sudafrica-2010",
        "era": "JOHANNESBURGO · 2010",
        "title": "Minuto 116: el gol de Iniesta que dio a España su única estrella",
        "wiki_en": "2010 FIFA World Cup final",
        "wiki_extra": ["Andrés Iniesta", "Soccer City"],
        "place": "SOCCER CITY",
        "country": "SUDÁFRICA",
        "lat": -26.2348,
        "lon": 27.9826,
        "facts": "11 de julio de 2010; en una final marcada por 14 tarjetas amarillas, Andrés Iniesta definió al 116' tras pase de Cesc Fàbregas y dedicó el gol a su amigo fallecido Dani Jarque con la camiseta 'Dani Jarque siempre con nosotros'.",
    },
    {
        "topic_key": "chapecoense-gesto-atletico-nacional-2016",
        "era": "MEDELLÍN · 2016",
        "title": "El gesto que conmovió al mundo: cuando Atlético Nacional pidió darle la copa a Chapecoense",
        "wiki_en": "LaMia Flight 2933",
        "wiki_extra": ["Chapecoense", "Estadio Atanasio Girardot"],
        "place": "MEDELLÍN",
        "country": "COLOMBIA",
        "lat": 6.2568,
        "lon": -75.5902,
        "facts": "28 de noviembre de 2016; tras el accidente aéreo que cobró 71 vidas cuando Chapecoense viajaba a jugar la final de la Copa Sudamericana, Atlético Nacional solicitó formalmente a la CONMEBOL otorgar el título al club brasileño y llenó el Atanasio Girardot en homenaje.",
    },
]

USER_AGENT = "ArchivoDelFutbol-Bot/1.0 (+https://github.com)"

BAD_IMAGE_WORDS = (
    "logo", "flag", "map", "chart", "diagram", "graph", "icon", "seal", "emblem",
    "coat_of_arms", "coat of arms", "blank", "locator", "svg", "watermark", "stub",
    "symbol", "signature", "autograph", "text", "poster", "cover", "screenshot",
    "blood", "corpse", "dead", "gore", "graphic", "cartoon", "comic", "clipart",
    "drawing", "illustration", "caricature", "infographic", "sculp", "btv1b",
    "gallica", "engraving", "etching", "woodcut", "lithograph", "kit_body", "jersey_template",
)

SECTION_PHOTO_FALLBACKS = {
    "ARCHIVO HISTÓRICO": ["football stadium vintage", "soccer pitch stadium lights", "historic football stadium"],
    "EFEMÉRIDE": ["football stadium night lights", "soccer match stadium crowd"],
    "LEYENDAS": ["football stadium floodlights", "soccer ball grass stadium"],
    "MUNDIALES": ["world cup stadium crowd", "football stadium aerial night"],
    "RÉCORDS": ["football pitch stadium", "soccer goal net stadium"],
    "ÚLTIMA HORA": ["football stadium lights night", "soccer pitch stadium"],
    "NOTICIAS": ["football stadium night", "soccer match stadium"],
    "FICHAJES": ["football stadium exterior", "soccer pitch aerial"],
    "CHAMPIONS": ["european football stadium night", "stadium floodlights soccer"],
    "SELECCIONES": ["international football stadium crowd", "soccer stadium night"],
    "CONCACAF": ["football stadium crowd night", "soccer pitch stadium"],
    "SUDAMÉRICA": ["south america football stadium", "soccer stadium fans"],
}


def load_env(path):
    data = {}
    if not os.path.exists(path):
        return data
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def get_config(key, default=""):
    env = load_env(ENV_PATH)
    return os.environ.get(key) or env.get(key, default)


def format_honduras_time(dt_utc):
    local = dt_utc.astimezone(HONDURAS_TZ)
    hour24 = local.hour
    ampm = "a. m." if hour24 < 12 else "p. m."
    hour12 = hour24 % 12 or 12
    return f"{local.day} de {MESES_ES[local.month]} de {local.year}, {hour12}:{local.minute:02d} {ampm}, hora de Honduras"


def clean_text(raw):
    if not raw:
        return ""
    txt = re.sub(r"<[^>]+>", " ", raw)
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def canonical_brand(source_name):
    s = source_name.lower()
    for key in ("marca", "bbc", "guardian", "espn", "mundo deportivo", "tyc", "el país", "el pais", "france 24", "diez"):
        if key in s:
            return key.replace(" ", "")
    if s.startswith("as ") or s == "as":
        return "as"
    return s


SPANISH_MONTHS_MAP = {
    "ene": "Jan", "abr": "Apr", "ago": "Aug", "dic": "Dec", "sept": "Sep",
}


def parse_rss_datetime(pub_raw):
    normalized = pub_raw
    for es, en in SPANISH_MONTHS_MAP.items():
        normalized = re.sub(rf"\b{es}\b", en, normalized, flags=re.I)
    dt = email.utils.parsedate_to_datetime(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def fetch_single_feed(feed_tuple, now_utc):
    source_name, feed_url, category = feed_tuple
    cutoff = now_utc - datetime.timedelta(hours=MAX_AGE_HOURS_NEWS)
    results = []
    try:
        req = urllib.request.Request(feed_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as r:
            xml_bytes = r.read()
        root = ET.fromstring(xml_bytes)
    except Exception as e:
        print(f"[WARN] Feed falló ({source_name}): {e}", file=sys.stderr)
        return results

    brand = canonical_brand(source_name)
    for entry in root.findall(".//item")[:14]:
        pub_raw = (entry.findtext("pubDate") or "").strip()
        title = clean_text(entry.findtext("title", ""))
        desc = clean_text(entry.findtext("description", ""))
        link = (entry.findtext("link", "") or "").strip()
        if not title or not link or not pub_raw:
            continue
        if "?at_medium=" in link:
            link = link.split("?at_medium=", 1)[0]
        try:
            dt_utc = parse_rss_datetime(pub_raw)
        except Exception:
            continue
        if dt_utc < cutoff or dt_utc > now_utc + datetime.timedelta(minutes=20):
            continue

        # En feeds deportivos generales (El País Deportes / France 24 Deportes), filtrar solo fútbol
        if source_name in ("El País Deportes", "France 24 Deportes"):
            blob = f"{title} {desc}".lower()
            football_kws = (
                "fútbol", "futbol", "champions", "liga", "premier", "real madrid", "barcelona",
                "messi", "mbappé", "mbappe", "mundial", "fifa", "uefa", "libertadores", "selección",
                "gol", "fichaje", "atlético", "boca", "river", "copa", "concacaf", "vinicius", "yamal",
            )
            if not any(kw in blob for kw in football_kws):
                continue

        results.append({
            "source": source_name,
            "brand": brand,
            "category": category,
            "title": title,
            "summary": desc[:220],
            "url": link,
            "published_utc": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "published_hn": format_honduras_time(dt_utc),
        })
    return results


def fetch_rss_items(now_utc):
    raw_items = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futures = [ex.submit(fetch_single_feed, f, now_utc) for f in FEEDS]
        for fut in concurrent.futures.as_completed(futures):
            raw_items.extend(fut.result())

    raw_items.sort(key=lambda x: x["published_utc"], reverse=True)
    seen_urls = set()
    deduped = []
    brand_counts = {}
    for it in raw_items:
        if it["url"] in seen_urls:
            continue
        b = it["brand"]
        if brand_counts.get(b, 0) >= 6:
            continue
        seen_urls.add(it["url"])
        brand_counts[b] = brand_counts.get(b, 0) + 1
        deduped.append(it)
        if len(deduped) >= 48:
            break

    for idx, it in enumerate(deduped, start=1):
        it["id"] = idx
    return deduped


def load_history(path=HISTORY_PATH):
    if not os.path.exists(path):
        return {"published": []}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_history(hist, path=HISTORY_PATH):
    hist["published"] = hist.get("published", [])[-250:]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, indent=2)
        f.write("\n")


def get_minutes_since_last_post(history, now_utc):
    published = history.get("published", [])
    if not published:
        return None
    last_ts = published[-1].get("date_utc", "")
    try:
        dt = datetime.datetime.strptime(last_ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        return (now_utc - dt).total_seconds() / 60.0
    except Exception:
        return None


HISTORICAL_STREAK_BEFORE_NEWS = 9  # 90% archivo histórico / máx. 10% bombas mundiales


def pick_next_content_mode(history, requested_mode="auto"):
    """Aplica regla 90/10: 9 publicaciones de 'historia' antes de evaluar 1 bomba mundial ('noticias')."""
    if requested_mode in ("historia", "noticias"):
        return requested_mode
    published = history.get("published", [])
    if not published:
        return "historia"
    consecutive_historia = 0
    for entry in reversed(published):
        mode = (entry.get("content_mode") or "").strip().lower()
        if mode == "historia":
            consecutive_historia += 1
        else:
            break
    return "noticias" if consecutive_historia >= HISTORICAL_STREAK_BEFORE_NEWS else "historia"


def pick_unused_historical_story(history):
    used = {h.get("topic_key", "").lower() for h in history.get("published", [])}
    for story in HISTORICAL_ARCHIVE:
        if story["topic_key"].lower() not in used:
            return story
    # Si ya se recorrió todo el catálogo, reciclar desde el inicio con sufijo de edición
    return HISTORICAL_ARCHIVE[len(history.get("published", [])) % len(HISTORICAL_ARCHIVE)]


def fetch_wikipedia_summary(wiki_title):
    if not wiki_title:
        return "", ""
    headers = {"User-Agent": "ArchivoDelFutbolBot/1.0 (https://github.com)"}
    slug = urllib.parse.quote(wiki_title.replace(" ", "_"))
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8"))
        extract = clean_text(data.get("extract", ""))[:900]
        page_url = (data.get("content_urls", {}).get("desktop", {}) or {}).get("page", "")
        return extract, page_url
    except Exception as e:
        print(f"[WARN] Wikipedia summary falló para '{wiki_title}': {e}", file=sys.stderr)
        return "", ""


def get_candidate_models(api_key):
    preferred = [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
    ]
    try:
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models",
            headers={"x-goog-api-key": api_key, "User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        available = [
            m["name"].split("/", 1)[-1]
            for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "gemini" in m.get("name", "").lower()
            and "tts" not in m.get("name", "").lower()
            and "image" not in m.get("name", "").lower()
            and "embedding" not in m.get("name", "").lower()
        ]
        ordered = [m for m in preferred if m in available]
        for m in available:
            if m not in ordered and ("flash" in m or "pro" in m):
                ordered.append(m)
        if ordered:
            return ordered[:5]
    except Exception as e:
        print(f"[WARN] No se pudo listar modelos Gemini: {e}", file=sys.stderr)
    return preferred


def call_gemini_json(api_key, prompt, label="Archivo del Fútbol", temperature=0.25):
    candidates = get_candidate_models(api_key)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
        },
    }
    last_err = None
    for model in candidates:
        for attempt in range(1, 3):
            print(f"[INFO] Probando Gemini ({label}): {model} (intento {attempt}/2)")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                    "User-Agent": USER_AGENT,
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    resp = json.loads(r.read().decode("utf-8"))
                text = resp["candidates"][0]["content"]["parts"][0]["text"].strip()
                if text.startswith("```"):
                    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
                return json.loads(text)
            except urllib.error.HTTPError as e:
                last_err = f"{model}: HTTP {e.code} {e.reason}"
                print(f"[WARN] Falló {last_err}", file=sys.stderr)
                if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(5)
                    continue
                break
            except Exception as e:
                last_err = f"{model}: {e}"
                print(f"[WARN] Falló {last_err}", file=sys.stderr)
                if attempt < 2:
                    time.sleep(4)
                    continue
                break
    raise SystemExit(f"Todos los modelos Gemini fallaron ({label}). Último error: {last_err}")


def call_gemini_historical_card(api_key, story, wiki_extract):
    prompt = f"""Eres el director editorial de "Archivo del Fútbol", un canal documental de fútbol en español para Latinoamérica (tono épico, riguroso y atrapante, estilo documental histórico deportivo).

HISTORIA VERIFICADA A PUBLICAR:
- Época / lugar: {story['era']}
- Título base: {story['title']}
- Datos verificados clave: {story['facts']}
- Extracto Wikipedia: {wiki_extract}

REGLAS:
1. CERO datos inventados. Usa únicamente hechos reales de los datos y extracto anteriores.
2. Titular para tarjeta 1080x1350: 3 líneas cortas en MAYÚSCULAS (14-22 caracteres por línea), muy impactante.
3. "tag_top_left": usa la etiqueta de época/lugar (ej: "{story['era']}") o "ARCHIVO HISTÓRICO".
4. "paragraph_1" y "paragraph_2": dos párrafos breves y atrapantes para Facebook que cuenten la historia con claridad y cierren con una pregunta para comentarios.
5. "ai_scene_prompt": descripción fotográfica en inglés estilo foto documental vintage de época (sin texto ni letras ni marcas de agua) SOLO por si no existe foto libre en Wikimedia Commons.

RESPONDE ÚNICAMENTE JSON VÁLIDO:
{{
  "has_post": true,
  "section": "ARCHIVO HISTÓRICO",
  "tag_top_left": "{story['era']}",
  "topic_key": "{story['topic_key']}",
  "headline": "Titular atrapante de máximo 12 palabras",
  "card_lines": ["LÍNEA 1", "LÍNEA 2 DORADA", "LÍNEA 3"],
  "accent_line_index": 1,
  "paragraph_1": "Primer párrafo con contexto histórico verificado.",
  "paragraph_2": "Segundo párrafo con dato memorable y pregunta para la comunidad.",
  "hashtags": ["#ArchivoDelFutbol", "#HistoriaDelFutbol", "#Futbol", "#Mundial"],
  "wiki_subject": "{story['wiki_en']}",
  "photo_queries": ["{story['wiki_en']}", "{story['place']} stadium"],
  "ai_scene_prompt": "Vintage documentary sports photograph from the era depicting the historic stadium atmosphere, dramatic natural lighting, 35mm film grain, no text, no watermarks"
}}
"""
    return call_gemini_json(api_key, prompt, label="Tarjeta Histórica")


def call_gemini_news_card(api_key, items, history):
    recent = history.get("published", [])[-25:]
    prompt = f"""Eres el editor de "Archivo del Fútbol" (medio documental 100% fútbol en español para Latinoamérica).

OBJETIVO ESTRICTO (SOLO BOMBAS MUNDIALES — CERO RELLENO):
Revisa la lista de abajo y responde has_post=true ÚNICAMENTE si existe una **BOMBA MUNDIAL DE FÚTBOL** confirmada por **AL MENOS 2 artículos con distinto campo "brand"** (incluye ambos IDs en source_ids):
- SÍ CALIFICA: fichaje histórico oficial de superestrella, título o final mayor (Champions, Mundial, Libertadores, Copa América, Eurocopa), goleada histórica, récord histórico roto, escándalo mayor o despido/renuncia bomba de élite.
- PROHIBIDO (responde has_post=false): lesiones rutinarias (esguinces, bajas de semanas, molestias), previas de partidos, alineaciones probables, declaraciones cotidianas, rumores sin confirmar o deportes que NO sean fútbol.
- Si NO hay una bomba mundial real confirmada por 2 medios distintos, responde has_post=false (el bot publicará automáticamente una historia del Archivo Histórico).
- NO repitas ningún topic_key ni el mismo suceso del historial.
- RIGOR TOTAL: solo hechos presentes en los artículos, sin inventar cifras ni rumores como hechos.

HISTORIAL RECIENTE:
{json.dumps(recent, ensure_ascii=False)}

ARTÍCULOS DE FÚTBOL DISPONIBLES:
{json.dumps(items, ensure_ascii=False)}

RESPONDE ÚNICAMENTE JSON VÁLIDO:
{{
  "has_post": true o false,
  "news_type": "breaking",
  "section": "ÚLTIMA HORA" o "FICHAJES" o "CHAMPIONS" o "SELECCIONES" o "CONCACAF" o "SUDAMÉRICA",
  "tag_top_left": "etiqueta breve en mayúsculas (máx 22 caracteres)",
  "reason": "motivo breve",
  "topic_key": "slug-en-kebab-case",
  "source_ids": [id_1, id_2],
  "headline": "Titular contundente de máximo 12 palabras",
  "card_lines": ["LÍNEA 1", "LÍNEA 2 DORADA", "LÍNEA 3"],
  "accent_line_index": 1,
  "paragraph_1": "Primer párrafo claro y verificado.",
  "paragraph_2": "Segundo párrafo con contexto deportivo y pregunta sobria.",
  "hashtags": ["#ArchivoDelFutbol", "#Futbol", "#NoticiasFutbol", "#Deportes"],
  "wiki_subject": "título exacto en inglés de Wikipedia del jugador, club o estadio protagonista (ej: 'Santiago Bernabéu Stadium', 'Kylian Mbappé')",
  "photo_queries": ["búsqueda real en inglés 1", "búsqueda real en inglés 2"]
}}
"""
    return call_gemini_json(api_key, prompt, label="Tarjeta Noticias Fútbol")


def is_clean_photo_text(text):
    low = (text or "").lower()
    return not any(w in low for w in BAD_IMAGE_WORDS)


def download_unsplash_photo(query, dest_path):
    api_key = get_config("UNSPLASH_ACCESS_KEY", "").strip()
    if not api_key or not query or not query.strip():
        return None
    qs = urllib.parse.urlencode({
        "query": query.strip(),
        "orientation": "landscape",
        "content_filter": "high",
        "per_page": 5,
    })
    req = urllib.request.Request(
        f"https://api.unsplash.com/search/photos?{qs}",
        headers={"Authorization": f"Client-ID {api_key}", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            results = json.loads(r.read().decode("utf-8")).get("results", [])
        for item in results:
            urls = item.get("urls") or {}
            img_url = urls.get("regular") or urls.get("full")
            alt = (item.get("alt_description") or "") + " " + (item.get("description") or "")
            if not img_url or not is_clean_photo_text(alt):
                continue
            req_img = urllib.request.Request(img_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req_img, timeout=20) as ri:
                img_bytes = ri.read()
            if len(img_bytes) < 20000:
                continue
            with open(dest_path, "wb") as f:
                f.write(img_bytes)
            author = (item.get("user") or {}).get("name", "Unsplash")
            return f"Unsplash ({author})"
    except Exception as e:
        print(f"[WARN] Unsplash falló para '{query}': {e}", file=sys.stderr)
    return None


def download_pixabay_photo(query, dest_path):
    api_key = get_config("PIXABAY_API_KEY", "").strip()
    if not api_key or not query or not query.strip():
        return None
    qs = urllib.parse.urlencode({
        "key": api_key,
        "q": query.strip()[:100],
        "image_type": "photo",
        "orientation": "horizontal",
        "safesearch": "true",
        "per_page": 6,
    })
    req = urllib.request.Request(f"https://pixabay.com/api/?{qs}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            hits = json.loads(r.read().decode("utf-8")).get("hits", [])
        for hit in hits:
            img_url = hit.get("largeImageURL") or hit.get("webformatURL")
            tags = hit.get("tags", "")
            if not img_url or not is_clean_photo_text(tags):
                continue
            req_img = urllib.request.Request(img_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req_img, timeout=20) as ri:
                img_bytes = ri.read()
            if len(img_bytes) < 20000:
                continue
            with open(dest_path, "wb") as f:
                f.write(img_bytes)
            return f"Pixabay ({hit.get('user', 'Pixabay')})"
    except Exception as e:
        print(f"[WARN] Pixabay falló para '{query}': {e}", file=sys.stderr)
    return None


def download_wikipedia_pageimage(query, dest_path, min_width=600):
    if not query or not query.strip():
        return None
    headers = {"User-Agent": "ArchivoDelFutbolBot/1.0 (https://github.com)"}
    qs = urllib.parse.urlencode({
        "action": "query",
        "titles": query.strip(),
        "redirects": 1,
        "prop": "pageimages",
        "piprop": "thumbnail|name",
        "pithumbsize": 1400,
        "format": "json",
    })
    try:
        req = urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{qs}", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        pages = data.get("query", {}).get("pages", {})
        for page in pages.values():
            thumb_info = page.get("thumbnail") or {}
            thumb = thumb_info.get("source", "")
            w = thumb_info.get("width", 0)
            h = thumb_info.get("height", 0)
            img_name = page.get("pageimage", "")
            if not thumb or w < min_width or h < 380:
                continue
            if thumb.lower().endswith((".svg.png", ".gif")) or not is_clean_photo_text(img_name):
                continue
            req_img = urllib.request.Request(thumb, headers=headers)
            with urllib.request.urlopen(req_img, timeout=20) as ri:
                with open(dest_path, "wb") as f:
                    f.write(ri.read())
            return f"Wikimedia Commons / Wikipedia ({img_name})" if img_name else "Wikimedia Commons"
    except Exception as e:
        print(f"[WARN] Wikipedia photo falló para '{query}': {e}", file=sys.stderr)
    return None


def download_best_commons_photo(query, dest_path, exclude_title="", min_width=700, min_year=2010):
    if not query or not query.strip():
        return None
    headers = {"User-Agent": "ArchivoDelFutbolBot/1.0 (https://github.com)"}
    qs = urllib.parse.urlencode({
        "action": "query",
        "generator": "search",
        "gsrnamespace": 6,
        "gsrsearch": f"{query.strip()} filetype:bitmap",
        "gsrlimit": 15,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 1400,
        "format": "json",
    })
    try:
        req = urllib.request.Request(f"https://commons.wikimedia.org/w/api.php?{qs}", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as r:
            pages = json.loads(r.read().decode("utf-8")).get("query", {}).get("pages", {})
        cands = []
        for p in pages.values():
            title = p.get("title", "")
            if exclude_title and title.lower() == exclude_title.lower():
                continue
            infos = p.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = info.get("mime", "")
            w, h = info.get("width", 0), info.get("height", 0)
            if mime != "image/jpeg" or w < min_width or h < 420:
                continue
            ratio = w / max(h, 1)
            if ratio < 0.60 or ratio > 2.5:
                continue
            meta = info.get("extmetadata", {})
            desc = clean_text(meta.get("ImageDescription", {}).get("value", ""))
            dt = clean_text(meta.get("DateTimeOriginal", {}).get("value", ""))
            if not is_clean_photo_text(title) or not is_clean_photo_text(desc[:200]):
                continue
            year_m = re.search(r"\b(18\d\d|19\d\d|20\d\d)\b", f"{dt} {title}")
            year = int(year_m.group(1)) if year_m else 2018
            if year < min_year:
                continue
            img_url = info.get("thumburl") or info.get("url")
            if not img_url:
                continue
            lic = clean_text(meta.get("LicenseShortName", {}).get("value", "Wikimedia Commons"))
            landscape_bonus = 1 if ratio >= 1.05 else 0
            cands.append((landscape_bonus, w * h, year, title, img_url, lic))

        cands.sort(reverse=True)
        for _, _, _, title, img_url, lic in cands[:3]:
            try:
                req_img = urllib.request.Request(img_url, headers=headers)
                with urllib.request.urlopen(req_img, timeout=20) as ri:
                    img_bytes = ri.read()
                if len(img_bytes) < 18000:
                    continue
                with open(dest_path, "wb") as f:
                    f.write(img_bytes)
                short_name = title.replace("File:", "")
                return f"Wikimedia Commons ({lic} - {short_name})"
            except Exception:
                continue
    except Exception as e:
        print(f"[WARN] Wikimedia Commons falló para '{query}': {e}", file=sys.stderr)
    return None


def generate_historical_ai_recreation(api_key, scene_prompt, dest_path):
    """Genera una recreación histórica con Gemini Image Generation (SOLO para historias antiguas, siempre etiquetada)."""
    if not api_key or not scene_prompt:
        return None
    models = [
        "gemini-2.5-flash-image",
        "gemini-2.0-flash-exp-image-generation",
    ]
    full_prompt = (
        f"{scene_prompt.strip()}. Documentary historical football photography style, "
        "authentic era uniforms and stadium architecture, cinematic natural lighting, "
        "zero text, zero letters, zero logos, zero watermarks."
    )
    payload = {
        "contents": [{"parts": [{"text": full_prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                resp = json.loads(r.read().decode("utf-8"))
            for cand in resp.get("candidates", []):
                for part in (cand.get("content") or {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        img_bytes = base64.b64decode(inline["data"])
                        if len(img_bytes) > 15000:
                            with open(dest_path, "wb") as f:
                                f.write(img_bytes)
                            print(f"[INFO] Recreación histórica IA generada con {model} ({len(img_bytes)} bytes)")
                            return "Recreación histórica con IA (Gemini)"
        except Exception as e:
            print(f"[WARN] Recreación IA no disponible en {model}: {e}", file=sys.stderr)
    return None


def find_best_football_photo(decision, section, dest_path, content_mode="noticias", api_key="", extra_wiki=None):
    """Encuentra la mejor foto real (o recreación histórica etiquetada SOLO en modo historia si no hay archivo)."""
    wiki_subject = (decision.get("wiki_subject") or "").strip()
    photo_queries = decision.get("photo_queries") or []
    if isinstance(photo_queries, str):
        photo_queries = [photo_queries]
    photo_queries = [q.strip() for q in photo_queries if isinstance(q, str) and q.strip()]

    is_historical = (content_mode == "historia")
    min_year = 1880 if is_historical else 2012

    # 1. Wikipedia exacta del protagonista / evento / estadio
    wiki_candidates = [w for w in ([wiki_subject] + list(extra_wiki or [])) if w]
    for wq in wiki_candidates:
        cr = download_wikipedia_pageimage(wq, dest_path, min_width=520 if is_historical else 650)
        if cr:
            print(f"[INFO] Foto principal desde Wikipedia ('{wq}'): {cr}")
            return cr, False

    # 2. En modo historia, buscar primero en Wikimedia Commons histórico (permite fotos antiguas reales)
    if is_historical:
        for q in (wiki_candidates + photo_queries):
            cr = download_best_commons_photo(q, dest_path, min_width=650, min_year=min_year)
            if cr:
                return cr, False

        # Si la historia es muy antigua y no hubo foto de archivo, intentar recreación histórica marcada
        ai_prompt = (decision.get("ai_scene_prompt") or "").strip()
        if ai_prompt and api_key:
            cr = generate_historical_ai_recreation(api_key, ai_prompt, dest_path)
            if cr:
                return cr, True

    # 3. En noticias actuales (o respaldo general): fotos reales modernas (Unsplash / Pixabay / Commons)
    for q in photo_queries:
        for fn in (download_unsplash_photo, download_pixabay_photo):
            cr = fn(q, dest_path)
            if cr:
                return cr, False

    for q in (photo_queries + wiki_candidates):
        cr = download_best_commons_photo(q, dest_path, min_width=700, min_year=min_year)
        if cr:
            return cr, False

    for fb_q in SECTION_PHOTO_FALLBACKS.get(section, ["football stadium night"]):
        cr = download_unsplash_photo(fb_q, dest_path) or download_pixabay_photo(fb_q, dest_path) or download_best_commons_photo(fb_q, dest_path, min_width=750, min_year=2010)
        if cr:
            return cr, False

    return None, False


def build_card_html(decision, main_photo_name, is_breaking=False, is_ai_recreation=False):
    default_tag = "ÚLTIMA HORA" if is_breaking else (decision.get("section") or "ARCHIVO HISTÓRICO")
    tag = html.escape((decision.get("tag_top_left") or default_tag).upper()[:28])
    tag_class = "tag breaking" if is_breaking else "tag"

    lines = decision.get("card_lines") or [decision["headline"].upper()]
    accent_idx = decision.get("accent_line_index", 1)
    if not isinstance(accent_idx, int) or accent_idx < 0 or accent_idx >= len(lines):
        accent_idx = 1 if len(lines) > 1 else 0

    rendered_lines = []
    for i, line in enumerate(lines[:3]):
        esc = html.escape(line.strip().upper())
        if i == accent_idx:
            rendered_lines.append(f'<span class="accent">{esc}</span>')
        else:
            rendered_lines.append(esc)
    headline_html = "<br>".join(rendered_lines)

    max_len = max((len(l) for l in lines[:3]), default=18)
    font_size = 82 if max_len <= 18 else (72 if max_len <= 23 else 62)

    if main_photo_name:
        hero_markup = f'<img class="hero-bg" src="{html.escape(main_photo_name)}" alt="" />'
    else:
        hero_markup = """
        <div class="editorial-hero">
          <svg viewBox="0 0 1080 1080" width="1080" height="1080" xmlns="http://www.w3.org/2000/svg">
            <rect width="1080" height="1080" fill="#0B2218"/>
            <g stroke="#F2C94C" stroke-opacity="0.14" stroke-width="4" fill="none">
              <rect x="90" y="90" width="900" height="900" rx="18"/>
              <line x1="90" y1="540" x2="990" y2="540"/>
              <circle cx="540" cy="540" r="150"/>
              <circle cx="540" cy="540" r="16" fill="#F2C94C" fill-opacity="0.35"/>
            </g>
          </svg>
        </div>
        """

    ai_badge_html = (
        '<div class="ai-badge">RECREACIÓN CON IA</div>'
        if is_ai_recreation
        else ""
    )

    fonts_dir = os.path.join(BASE_DIR, "fonts").replace("\\", "/")
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<style>
  @font-face {{ font-family: 'Anton'; src: url('file:///{fonts_dir}/Anton-Regular.ttf') format('truetype'); font-weight: 400; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-SemiBold.ttf') format('truetype'); font-weight: 600; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-Bold.ttf') format('truetype'); font-weight: 700; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-ExtraBold.ttf') format('truetype'); font-weight: 800; }}
  @font-face {{ font-family: 'Montserrat'; src: url('file:///{fonts_dir}/Montserrat-Black.ttf') format('truetype'); font-weight: 900; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1080px; height: 1350px; overflow: hidden; background: #0B2218; font-family: 'Montserrat', sans-serif; color: #FFFFFF; }}
  .canvas {{ position: relative; width: 1080px; height: 1350px; overflow: hidden; background: #0B2218; }}
  .hero-bg, .editorial-hero {{
    position: absolute; top: 0; left: 0; width: 1080px; height: 1060px;
    object-fit: cover; object-position: center 26%;
    filter: contrast(1.07) saturate(1.02);
  }}
  .scrim {{
    position: absolute; inset: 0;
    background: linear-gradient(to bottom,
      rgba(7,23,16,0.34) 0%,
      rgba(7,23,16,0.04) 16%,
      rgba(7,23,16,0.02) 48%,
      rgba(11,34,24,0.78) 65%,
      rgba(11,34,24,0.98) 76%,
      #0B2218 82%);
  }}
  .frame-border {{
    position: absolute; inset: 22px; border: 2px solid rgba(242, 201, 76, 0.28);
    border-radius: 18px; pointer-events: none; z-index: 5;
  }}
  .top-bar {{
    position: absolute; top: 48px; left: 52px; right: 52px; z-index: 6;
    display: flex; align-items: center; justify-content: space-between;
  }}
  .tag {{
    display: inline-flex; align-items: center; gap: 12px;
    background: rgba(11, 34, 24, 0.90); border: 2.5px solid #F2C94C; color: #F2C94C;
    font-size: 21px; font-weight: 800; letter-spacing: 2.4px; padding: 12px 24px; border-radius: 999px;
    box-shadow: 0 12px 30px rgba(0,0,0,0.45);
  }}
  .tag.breaking {{
    background: #C82828; border: 2.5px solid #F2C94C; color: #FFFFFF;
  }}
  .tag-dot {{ width: 11px; height: 11px; border-radius: 50%; background: #F2C94C; }}
  .tag.breaking .tag-dot {{ background: #FFFFFF; }}
  .ai-badge {{
    background: rgba(11, 34, 24, 0.86); border: 1.5px solid rgba(242, 201, 76, 0.65);
    color: rgba(255,255,255,0.92); font-size: 16px; font-weight: 700; letter-spacing: 2px;
    padding: 9px 18px; border-radius: 8px;
  }}
  .content {{
    position: absolute; left: 56px; right: 56px; bottom: 58px; z-index: 6;
    text-align: center; display: flex; flex-direction: column; align-items: center;
  }}
  .brand-divider {{
    display: flex; align-items: center; justify-content: center; gap: 22px;
    width: 100%; max-width: 860px; margin-bottom: 24px;
  }}
  .brand-line {{ flex: 1; height: 4px; background: linear-gradient(90deg, transparent, #F2C94C, transparent); border-radius: 3px; }}
  .brand-label {{
    font-size: 26px; font-weight: 800; letter-spacing: 4px; color: #F2C94C; white-space: nowrap;
  }}
  .headline {{
    font-family: 'Anton', 'Montserrat', sans-serif;
    font-size: {font_size}px; font-weight: 400; line-height: 1.05; letter-spacing: 1px;
    text-transform: uppercase; color: #FFFFFF;
    text-shadow: 0 8px 28px rgba(0,0,0,0.82);
  }}
  .headline .accent {{ color: #F2C94C; }}
</style>
</head>
<body>
  <div class="canvas">
    {hero_markup}
    <div class="scrim"></div>
    <div class="frame-border"></div>
    <div class="top-bar">
      <div class="{tag_class}"><span class="tag-dot"></span><span>{tag}</span></div>
      {ai_badge_html}
    </div>
    <div class="content">
      <div class="brand-divider">
        <div class="brand-line"></div>
        <div class="brand-label">ARCHIVO DEL FÚTBOL</div>
        <div class="brand-line"></div>
      </div>
      <h1 class="headline">{headline_html}</h1>
    </div>
  </div>
</body>
</html>
"""


def find_chrome():
    candidates = [
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise SystemExit("No se encontró Chrome/Chromium para renderizar la tarjeta PNG.")


def render_png(html_path, out_png):
    chrome = find_chrome()
    prof = os.path.join(OUT_DIR, "chrome_prof")
    os.makedirs(prof, exist_ok=True)
    html_url = "file:///" + os.path.abspath(html_path).replace("\\", "/")
    res = subprocess.run(
        [
            chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
            f"--user-data-dir={prof}",
            "--window-size=1080,1350", "--hide-scrollbars",
            "--virtual-time-budget=3000",
            f"--screenshot={os.path.abspath(out_png)}",
            html_url,
        ],
        capture_output=True, text=True, timeout=30,
    )
    if res.returncode != 0 or not os.path.exists(out_png):
        raise SystemExit(f"Falló Chrome headless (rc={res.returncode}): {res.stderr}")


def dedupe_by_brand(chosen_items):
    unique = []
    seen_brands = set()
    for it in chosen_items:
        b = canonical_brand(it["source"])
        if b in seen_brands:
            continue
        seen_brands.add(b)
        unique.append(it)
    return unique


def main():
    parser = argparse.ArgumentParser(description="Genera y publica tarjetas 1080x1350 para Archivo del Fútbol.")
    parser.add_argument("--dry-run", action="store_true", help="Genera la tarjeta PNG sin publicar en Facebook.")
    parser.add_argument("--draft", action="store_true", help="Sube foto en modo borrador (published=false).")
    parser.add_argument("--force", action="store_true", help="Ignora el intervalo mínimo entre publicaciones.")
    parser.add_argument("--mode", choices=["auto", "historia", "noticias"], default="auto")
    args = parser.parse_args()

    api_key = get_config("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("Falta GEMINI_API_KEY en variables de entorno o en .env")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    history = load_history()
    mins_since = get_minutes_since_last_post(history, now_utc)
    if not args.force and not args.dry_run and mins_since is not None and mins_since < GENERAL_INTERVAL_MINUTES:
        print(f"[INFO] Enfriamiento activo ({mins_since:.1f} min < {GENERAL_INTERVAL_MINUTES} min). Omitiendo turno.")
        return

    content_mode = pick_next_content_mode(history, requested_mode=args.mode)
    print(f"[INFO] Modo editorial elegido para tarjeta: {content_mode.upper()}")

    chosen_sources = []
    extra_wiki = []
    is_breaking = False

    if content_mode == "noticias":
        items = fetch_rss_items(now_utc)
        print(f"[INFO] Noticias de fútbol recopiladas: {len(items)}")
        if len(items) < 2:
            print("[INFO] Pocas noticias en RSS, cambiando a modo HISTORIA.")
            content_mode = "historia"
        else:
            decision = call_gemini_news_card(api_key, items, history)
            if not decision.get("has_post"):
                print("[INFO] Sin noticia destacada en RSS, cambiando a modo HISTORIA.")
                content_mode = "historia"
            else:
                by_id = {it["id"]: it for it in items}
                chosen_sources = dedupe_by_brand([by_id[i] for i in decision.get("source_ids", []) if i in by_id])
                if len(chosen_sources) < 2:
                    print("[INFO] Noticia sin confirmación de 2 medios independientes; cambiando a modo HISTORIA.")
                    content_mode = "historia"
                else:
                    is_breaking = True

    if content_mode == "historia":
        story = pick_unused_historical_story(history)
        wiki_extract, wiki_url = fetch_wikipedia_summary(story["wiki_en"])
        decision = call_gemini_historical_card(api_key, story, wiki_extract)
        extra_wiki = story.get("wiki_extra") or []
        chosen_sources = [{
            "source": "Archivo Histórico / Wikipedia",
            "published_hn": story["era"],
            "url": wiki_url or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(story['wiki_en'].replace(' ', '_'))}",
        }]
        is_breaking = False

    section = "ÚLTIMA HORA" if is_breaking else (decision.get("section") or ("ARCHIVO HISTÓRICO" if content_mode == "historia" else "NOTICIAS")).strip().upper()
    if section not in VALID_SECTIONS:
        section = "ARCHIVO HISTÓRICO" if content_mode == "historia" else "NOTICIAS"

    topic_key = (decision.get("topic_key") or "").strip().lower()
    if topic_key and any(h.get("topic_key", "").lower() == topic_key for h in history.get("published", [])):
        topic_key = f"{topic_key}-{now_utc.strftime('%Y%m%d%H')}"

    os.makedirs(OUT_DIR, exist_ok=True)
    p_main = os.path.join(OUT_DIR, "main_photo.jpg")
    if os.path.exists(p_main):
        os.remove(p_main)

    cr_main, is_ai_recreation = find_best_football_photo(
        decision, section, p_main, content_mode=content_mode, api_key=api_key, extra_wiki=extra_wiki
    )
    main_photo = "main_photo.jpg" if (cr_main and os.path.exists(p_main)) else None

    html_path = os.path.join(OUT_DIR, "card.html")
    png_path = os.path.join(OUT_DIR, "card.png")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(build_card_html(decision, main_photo, is_breaking=is_breaking, is_ai_recreation=is_ai_recreation))
    render_png(html_path, png_path)

    headline = decision["headline"].strip()
    p1 = decision["paragraph_1"].strip()
    p2 = decision["paragraph_2"].strip()
    tags = " ".join(decision.get("hashtags", [])[:5])
    post_text = f"{headline}\n\n{p1}\n\n{p2}\n\n{tags}".strip()

    header_label = "Fuentes verificadas:" if len(chosen_sources) > 1 else "Fuente verificada:"
    comment_lines = [header_label]
    for src in chosen_sources[:2]:
        comment_lines.append(f"- {src['source']} ({src['published_hn']}): {src['url']}")
    if cr_main:
        comment_lines.append(f"Crédito visual: {cr_main}")
    comment_text = "\n".join(comment_lines)

    msg_file = os.path.join(OUT_DIR, "post.txt")
    cmt_file = os.path.join(OUT_DIR, "comment.txt")
    with open(msg_file, "w", encoding="utf-8") as f:
        f.write(post_text + "\n")
    with open(cmt_file, "w", encoding="utf-8") as f:
        f.write(comment_text + "\n")

    print(f"=== TARJETA ARCHIVO DEL FÚTBOL [{content_mode} | {section}] ===")
    print(post_text)
    print("\n" + comment_text)

    if args.dry_run:
        print(f"[DRY-RUN] Tarjeta guardada en: {png_path}")
        return

    card_name = drive_backup.build_dated_filename(topic_key or section, ".png", now_utc=now_utc)
    paired_txt_name = os.path.splitext(card_name)[0] + ".txt"
    guion_path = os.path.join(OUT_DIR, "guion_tarjeta.txt")
    with open(guion_path, "w", encoding="utf-8") as gf:
        gf.write(
            f"=== COPY PARA FACEBOOK [{content_mode} | {section}] ===\n"
            f"{post_text}\n\n"
            f"=== PRIMER COMENTARIO (FUENTES) ===\n"
            f"{comment_text}\n"
        )
    guion_name = drive_backup.build_dated_filename(f"tarjeta-{topic_key or section}", ".txt", now_utc=now_utc)

    pub_state = "draft" if (args.draft or os.environ.get("CARD_PUBLISH_STATE", "published").strip().lower() == "draft") else "published"

    drive_only = get_config("DRIVE_ONLY", "").strip().lower() in ("1", "true", "yes", "on")
    if drive_only:
        print("[INFO] Modo DRIVE_ONLY activo ($0/mes): subiendo tarjeta + copy listo a Google Drive...")
        folder_tarjetas = get_config("GDRIVE_FOLDER_TARJETAS")
        drive_res = drive_backup.upload_file(png_path, folder_tarjetas, filename=card_name)
        drive_backup.backup_asset_safe(guion_path, folder_tarjetas, filename=paired_txt_name)
        drive_backup.backup_asset_safe(guion_path, get_config("GDRIVE_FOLDER_GUIONES"), filename=guion_name)
        notify_ready.notify_if_configured(
            "Archivo del Fútbol",
            "photo",
            headline,
            drive_res.get("webViewLink", ""),
            post_text,
            comment_text,
        )
        print(json.dumps({"mode": "drive_only", "drive_file_id": drive_res["id"], "filename": card_name, "copy_file": paired_txt_name, "drive_url": drive_res.get("webViewLink", "")}, ensure_ascii=False, indent=2))
        history.setdefault("published", []).append({
            "date_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "headline": headline,
            "topic_key": topic_key,
            "content_mode": content_mode,
            "section": section,
            "publisher": "drive_only",
            "drive_file_id": drive_res["id"],
            "post_id": "",
        })
        save_history(history)
        return

    if publish_make_webhook.is_make_enabled():
        print("[INFO] Publicando tarjeta vía Google Drive + Make.com (app Live de Meta)...")
        drive_res = drive_backup.upload_file(png_path, get_config("GDRIVE_FOLDER_TARJETAS"), filename=card_name)
        drive_backup.backup_asset_safe(guion_path, get_config("GDRIVE_FOLDER_GUIONES"), filename=guion_name)
        make_res = publish_make_webhook.send_to_make(
            publish_make_webhook.get_webhook_url(),
            {
                "channel": "archivo-del-futbol",
                "fb_page_id": get_config("FB_PAGE_ID", "1596219956898742"),
                "media_type": "photo",
                "drive_file_id": drive_res["id"],
                "drive_url": drive_res.get("webViewLink", ""),
                "filename": card_name,
                "title": headline,
                "message": post_text,
                "comment": comment_text,
                "section": section,
                "topic_key": topic_key,
                "publish_state": pub_state,
            },
        )
        print(json.dumps(make_res, ensure_ascii=False, indent=2))
        history.setdefault("published", []).append({
            "date_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "headline": headline,
            "topic_key": topic_key,
            "content_mode": content_mode,
            "section": section,
            "publisher": "make",
            "drive_file_id": drive_res["id"],
            "post_id": "",
        })
        save_history(history)
        return

    pub_script = os.path.join(BASE_DIR, "publish_facebook.py")
    cmd = [
        sys.executable, pub_script,
        "--image", png_path,
        "--message-file", msg_file,
        "--comment-file", cmt_file,
    ]
    if pub_state == "draft":
        cmd.append("--draft")

    pub_res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if pub_res.returncode != 0:
        raise SystemExit(f"Falló publicación en Facebook:\n{pub_res.stderr}\n{pub_res.stdout}")

    print(pub_res.stdout)
    pub_json = json.loads(pub_res.stdout)

    drive_backup.backup_asset_safe(png_path, get_config("GDRIVE_FOLDER_TARJETAS"), filename=card_name)
    drive_backup.backup_asset_safe(guion_path, get_config("GDRIVE_FOLDER_GUIONES"), filename=guion_name)

    history.setdefault("published", []).append({
        "date_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "headline": headline,
        "topic_key": topic_key,
        "content_mode": content_mode,
        "section": section,
        "post_id": pub_json.get("post_id", ""),
    })
    save_history(history)


if __name__ == "__main__":
    main()
