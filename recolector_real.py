import os
import csv
import time
import asyncio
import urllib.request
import urllib.parse
from datetime import datetime, timezone

from BinaryOptionsToolsV2.pocketoption import PocketOptionAsync

SSID = os.environ.get("POCKET_SSID", "")
TG_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
CARPETA = "datos_reales"
PERIODO = 60            # velas de 1 minuto
HISTORIAL = 60 * 60 * 6 # pide las ultimas 6 horas en cada ronda
DURACION_MIN = 330      # corre unos 5.5 horas y termina antes del limite de GitHub
PAUSA_ENTRE_PARES = 2   # segundos

ACTIVOS = [
    # Divisas
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "EURJPY", "GBPJPY",
    "AUDJPY", "CADJPY", "CHFJPY", "EURGBP", "EURAUD", "EURCAD", "EURCHF", "GBPAUD",
    "GBPCAD", "GBPCHF", "AUDCAD", "AUDCHF", "CADCHF",
    # Empresas
    "#AAPL", "#AXP", "#BA", "#CSCO", "#FB", "#INTC", "#JNJ", "#JPM", "#MCD",
    "#MSFT", "#PFE", "#TSLA", "#XOM", "BABA", "CITI", "NFLX",
    # Indices
    "100GBP", "AEX25", "AUS200", "CAC40", "D30EUR", "DJI30", "E35EUR", "E50EUR",
    "F40EUR", "H33HKD", "JPN225", "NASUSD", "SMI20", "SP500",
    # Materias primas
    "XAUUSD", "XAUEUR", "XAGUSD", "XAGEUR", "XPTUSD", "XPDUSD", "XNGUSD",
    "UKBrent", "USCrude",
    # Cripto
    "BTCUSD", "BTCGBP", "BTCJPY", "ETHUSD", "DASH_USD", "LNKUSD", "BCHEUR",
    "BCHGBP", "BCHJPY",
]

CAMPOS = ["time", "open", "high", "low", "close"]


def avisar(texto):
    if not TG_TOKEN or not TG_CHAT:
        return
    try:
        datos = urllib.parse.urlencode({"chat_id": TG_CHAT, "text": texto}).encode()
        url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
        urllib.request.urlopen(url, datos, timeout=15)
    except Exception as e:
        print(f"[TELEGRAM] no se pudo enviar: {e}")


def leer_tiempos_guardados(ruta):
    tiempos = set()
    if os.path.exists(ruta):
        with open(ruta, newline="") as f:
            for fila in csv.DictReader(f):
                tiempos.add(fila["time"])
    return tiempos


def guardar_velas(activo, velas):
    os.makedirs(CARPETA, exist_ok=True)
    ruta = os.path.join(CARPETA, f"{activo}.csv")
    existentes = leer_tiempos_guardados(ruta)
    nuevas = []
    for v in velas:
        crudo = v.get("time", v.get("timestamp"))
        try:
            seg = float(crudo)
        except (TypeError, ValueError):
            seg = datetime.fromisoformat(str(crudo).replace("Z", "+00:00")).timestamp()
        if seg + PERIODO > time.time():
            continue  # la vela aun no ha cerrado
        t = str(int(seg))
        if t in existentes:
            continue
        nuevas.append([t, v["open"], v["high"], v["low"], v["close"]])
        existentes.add(t)
    if not nuevas:
        return 0
    nuevo_archivo = not os.path.exists(ruta)
    with open(ruta, "a", newline="") as f:
        w = csv.writer(f)
        if nuevo_archivo:
            w.writerow(CAMPOS)
        w.writerows(nuevas)
    return len(nuevas)


async def descargar(api, activo):
    velas = await api.candles(activo, PERIODO, 300)
    return velas


async def main():
    if not SSID:
        print("Falta la variable POCKET_SSID")
        return
    api = PocketOptionAsync(SSID)
    await asyncio.sleep(5)
    fin = time.time() + DURACION_MIN * 60
    fallidos = {}
    ronda = 0
    guardadas = 0
    avisar(f"Recolector iniciado con {len(ACTIVOS)} activos")
    while time.time() < fin:
        ronda += 1
        total = 0
        for activo in ACTIVOS:
            if fallidos.get(activo, 0) >= 5:
                continue
            try:
                velas = await descargar(api, activo)
                n = guardar_velas(activo, velas)
                total += n
                fallidos[activo] = 0
            except Exception as e:
                fallidos[activo] = fallidos.get(activo, 0) + 1
                print(f"[FALLO] {activo}: {e}")
            await asyncio.sleep(PAUSA_ENTRE_PARES)
        hora = datetime.now(timezone.utc).strftime("%H:%M:%S")
        print(f"[{hora}] ronda {ronda}: {total} velas nuevas")
        guardadas += total
        await asyncio.sleep(600)  # cada 10 minutos
    saltados = [a for a, n in fallidos.items() if n >= 5]
    if saltados:
        print("Activos que no devolvieron velas:", ", ".join(saltados))
    resumen = f"Recolector terminado: {guardadas} velas nuevas en {ronda} rondas."
    if saltados:
        resumen += " Sin datos: " + ", ".join(saltados)
    avisar(resumen)


asyncio.run(main())
