"""
fuente_ny.py — Datos de SAINT MARINO DÓLAR: el universo (los CEDEARs en dólares de Bull Market, cedears_dolar.json) y el gráfico de la bolsa de Nueva York de cada uno, de Yahoo Finance.

  universo()                       -> [{'yahoo', 'nombre', 'simbolos'}]  los tickers de Nueva York a evaluar (un CEDEAR puede tener más de una línea D: se evalúa una vez)
  get_daily_ohlc(yahoo, dias, corte_ts)
                                   -> [{'t','o','h','l','c','v'}] velas diarias en DÓLARES de la bolsa de Nueva York (Yahoo ya las ajusta por splits; no por dividendos).
                                      La serie larga de Yahoo a veces viene atrasada (le faltan la última o las últimas ruedas): se completa con un pedido corto (RANGO_CORTO)
                                      y con la rueda cerrada que Yahoo informa en los datos del papel (meta). Ver completar_serie.
  liquidez_cedears(items, ahora)   -> {yahoo: {...}} monto, en US$, de la línea D del CEDEAR en BYMA en la ÚLTIMA RUEDA CERRADA (no la rueda en curso): sirve para marcar «operable»
  hora_ny / sesion_cerrada_ny / rueda_esperada_ny / corte_de_datos_ny      el calendario de Nueva York (horario de verano de EE.UU. incluido)

No importa conector ni backtest (import circular). Las fechas de las velas se pasan a la medianoche de Argentina de ese día (t) como en el resto de la herramienta.
"""
import json, os, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import requests

import calendario
import fuente_respaldo as fr

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cedears_dolar.json")
YAHOO = "https://{host}.finance.yahoo.com/v8/finance/chart/{simbolo}"
NOMBRE = "Yahoo Finance (bolsa de Nueva York, en dólares)"
REINTENTOS = 4
HORA_CIERRE_NY = (16, 30)          # el cierre es a las 16:00; media hora de margen para que Yahoo publique la vela completa
RANGO_CORTO = "1mo"                # pedido corto para completar la serie larga cuando Yahoo la entrega atrasada (pasó el 22 y el 23/12/2026)
CIERRE_REGULAR_NY = (16, 0)        # una «rueda cerrada» según los datos del papel (meta.regularMarketTime) es una de las 16:00 o después
CIERRE_BYMA_AR = (17, 0)           # las líneas D de BYMA operan de 11 a 17 (hora de Argentina): antes de esa hora, la rueda de hoy está en curso
AR = fr.AR
REINTENTOS_BYMA = 3
BYMA_HISTORIA = "https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free/chart/historical-series/history"   # = config.UDF_BASE (sin importar config; una prueba vigila que coincidan)
BYMA_SIMBOLO = "{ticker} 24HS"                                                                                          # = config.SYMBOL_FMT
_http = requests.Session()
_candado = threading.Lock()
ESTADISTICA = {"completadas_corto": 0, "completadas_meta": 0, "serie_vieja": 0}       # cuántos papeles necesitaron completar la serie en esta corrida (solo cantidades)


def universo(ruta=None):
    """Los tickers a evaluar, del archivo cedears_dolar.json (validado: tickers únicos, líneas D)."""
    with open(ruta or RUTA, encoding="utf-8") as f:
        doc = json.load(f)
    items = doc["items"]
    vistos = set()
    for e in items:
        if not e.get("yahoo") or not e.get("simbolos") or e["yahoo"] in vistos:
            raise ValueError(f"cedears_dolar.json: entrada inválida o repetida: {e}")
        vistos.add(e["yahoo"])
    return items


def _rango(dias):
    return fr._rango_yahoo(dias)


def _pedir(simbolo, rango):
    """(filas {date, o, h, l, c, v}, meta) de Yahoo para un ticker de Nueva York y un rango ('5y', '1mo'...); ([], {}) si Yahoo no lo tiene; ConnectionError si no responde."""
    for intento in range(REINTENTOS):
        for host in ("query1", "query2"):
            try:
                r = _http.get(YAHOO.format(host=host, simbolo=requests.utils.quote(simbolo)), params={"range": rango, "interval": "1d"}, timeout=30,
                              headers={"User-Agent": "Mozilla/5.0 (compatible; caidas-ny/1.0)"})
                if r.status_code == 404:
                    return [], {}
                if r.status_code != 200:
                    continue
                res = r.json()["chart"]["result"]
                if not res or not res[0].get("timestamp"):
                    return [], {}
                j = res[0]
                meta = j.get("meta") or {}
                off = meta.get("gmtoffset", -18000)
                q = j["indicators"]["quote"][0]
                filas = []
                for i, ts in enumerate(j["timestamp"]):
                    if None in (q["open"][i], q["high"][i], q["low"][i], q["close"][i]):
                        continue
                    filas.append({"date": datetime.fromtimestamp(ts + off, timezone.utc).date().isoformat(), "o": q["open"][i], "h": q["high"][i], "l": q["low"][i],
                                  "c": q["close"][i], "v": (q.get("volume") or [0] * len(q["close"]))[i] or 0})
                return filas, meta
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
                pass
        time.sleep(2 ** intento)
    raise requests.ConnectionError(f"{simbolo}: Yahoo Finance no respondió")


def _filas(simbolo, dias):
    """Filas de la serie larga solamente (sin completar)."""
    return _pedir(simbolo, _rango(dias))[0]


def vela_de_meta(meta, ultima=None):
    """La rueda CERRADA que Yahoo informa en los datos del papel (regularMarketTime, Price, DayHigh, DayLow, Volume), como fila {date, o, h, l, c, v}; None si falta algún dato
    o si esa rueda todavía no cerró (antes de las 16:00 de Nueva York). La apertura no viene ahí: se usa la de 'ultima' si es de la misma fecha, si no el cierre anterior ('ultima')
    o, si no hay, el precio. Ningún cálculo de esta herramienta usa la apertura (MACD con el cierre; Vortex y %R con máximo, mínimo y cierre)."""
    try:
        rt, c, h, l = int(meta["regularMarketTime"]), float(meta["regularMarketPrice"]), float(meta["regularMarketDayHigh"]), float(meta["regularMarketDayLow"])
        v = float(meta.get("regularMarketVolume") or 0)
    except (KeyError, TypeError, ValueError):
        return None
    local = datetime.fromtimestamp(rt + meta.get("gmtoffset", -18000), timezone.utc)
    if not calendario.es_habil(local.date(), "nueva_york") or (local.hour, local.minute) < CIERRE_REGULAR_NY or min(c, h, l) <= 0 or not (l <= c <= h):
        return None
    d = local.date().isoformat()
    o = ultima["o"] if ultima and ultima["date"] == d else (ultima["c"] if ultima else c)
    return {"date": d, "o": o, "h": max(h, o), "l": min(l, o), "c": c, "v": v}


def completar_serie(largo, corto, meta):
    """La serie larga con las ruedas que le faltan al final, tomadas del pedido corto y, si todavía falta la última rueda cerrada, de los datos del papel (meta).
    Nunca reemplaza una vela que la serie larga ya tiene. Si la serie larga termina ANTES de que empiece la corta, quedó muy vieja (el 02/12 y el 15/12/2026 llegó cortada en
    octubre): completarla dejaría un hueco de semanas, así que se trata como «sin respuesta» (ConnectionError). Devuelve (filas, de_dónde) con de_dónde en
    {'corto', 'meta', None}."""
    if not largo:
        return largo, None
    fechas = {f["date"] for f in largo}
    fin = max(fechas)
    if corto and fin < min(f["date"] for f in corto):
        raise requests.ConnectionError("la serie larga de Yahoo llegó vieja")
    agregadas = [f for f in corto if f["date"] > fin and f["date"] not in fechas]
    filas = sorted(largo + agregadas, key=lambda f: f["date"])
    de = "corto" if agregadas else None
    m = vela_de_meta(meta, filas[-1])
    if m and m["date"] > filas[-1]["date"]:
        filas.append(m)
        de = "meta"
    return filas, de


def get_daily_ohlc(simbolo, dias=400, corte_ts=None):
    """Velas diarias de la bolsa de Nueva York (USD), con la serie completada hasta la última rueda cerrada (completar_serie). Lista vacía si Yahoo no tiene el ticker.
    Si el pedido corto falla, se usa la serie larga sola (como antes)."""
    largo, meta = _pedir(simbolo, _rango(dias))
    if not largo:
        return []
    try:
        corto, meta_c = _pedir(simbolo, RANGO_CORTO)
    except requests.ConnectionError:
        corto, meta_c = [], {}
    try:
        filas, de = completar_serie(largo, corto, meta_c or meta)
    except requests.ConnectionError:
        with _candado:
            ESTADISTICA["serie_vieja"] += 1
        raise
    if de:
        with _candado:
            ESTADISTICA["completadas_" + de] += 1
    return fr._velas(filas, dias, corte_ts)


def _rueda_byma_cerrada_hoy(ahora_ar):
    """Día hábil de BYMA (calendario.py) con la rueda ya terminada (las líneas D operan hasta las 17). Un feriado no tiene rueda de hoy: se usa la anterior."""
    return calendario.es_habil(ahora_ar.date(), "byma") and (ahora_ar.hour, ahora_ar.minute) >= CIERRE_BYMA_AR


def historial_linea_d(simbolo, ahora_ar, dias=25):
    """Ruedas recientes de una línea D en BYMA: [{'date', 'c', 'v'}] (c en US$, v en nominales). Primero el histórico de BYMA (el mismo datafeed que usa conector.py,
    «SIMBOLO 24HS»; solo para la liquidez, los precios siguen siendo de Nueva York); si no responde o no lo tiene, el de data912. [] si ninguno lo tiene o no responden: sin dato no se marca «operable»."""
    hasta = int(ahora_ar.timestamp())
    for intento in range(REINTENTOS_BYMA):                                     # BYMA contesta 503 si se le pega rápido: unos reintentos cortos y después data912
        try:
            r = _http.get(BYMA_HISTORIA, params={"symbol": BYMA_SIMBOLO.format(ticker=simbolo), "resolution": "D", "from": hasta - dias * 86400, "to": hasta}, timeout=20)
            r.raise_for_status()
            d = r.json()
            if d.get("s") == "ok" and d.get("t"):
                v = d.get("v") or [0] * len(d["t"])
                return [{"date": datetime.fromtimestamp(t, AR).date().isoformat(), "c": float(c or 0), "v": float(x or 0)} for t, c, x in zip(d["t"], d["c"], v)]
            break                                                               # respondió sin datos: no tiene sentido insistir
        except (requests.RequestException, ValueError, KeyError, TypeError):
            if intento < REINTENTOS_BYMA - 1:
                time.sleep(1 + intento)
    try:
        filas = fr._get(fr.RUTA_HISTORICO["cedear"] + requests.utils.quote(simbolo))
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(filas, list):
        return []
    out = []
    for f in filas:
        try:
            out.append({"date": date.fromisoformat(str(f["date"])[:10]).isoformat(), "c": float(f.get("c") or 0), "v": float(f.get("v") or 0)})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _foto_del_dia():
    """{símbolo: fila} de lo operado HOY en las líneas de CEDEARs de BYMA según data912 (foto del día); {} si no responde."""
    try:
        filas = fr._get("/live/arg_cedears")
    except (requests.RequestException, ValueError):
        return {}
    if not isinstance(filas, list):
        return {}
    return {f["symbol"]: f for f in filas if f.get("symbol")}


def monto_rueda_cerrada(historial, foto, ahora_ar):
    """(monto US$, volumen, 'AAAA-MM-DD') de la ÚLTIMA RUEDA CERRADA de una línea D, o None. Con la rueda de hoy en curso (o antes de que abra, o un fin de semana): la última
    rueda anterior a hoy del histórico. Con la rueda de hoy ya cerrada: la de hoy del histórico y, si BYMA todavía no la publicó, la foto del día (que a esa hora está completa);
    si tampoco hay foto, la rueda anterior. Nunca la foto de una rueda en curso: con media rueda, un papel líquido parecía no operable (pasó el 23/12/2026 a las 13:27)."""
    hoy = ahora_ar.date().isoformat()
    previas = [x for x in historial if x["date"] < hoy and x["c"] > 0 and x["v"] > 0]
    if _rueda_byma_cerrada_hoy(ahora_ar):
        de_hoy = [x for x in historial if x["date"] == hoy and x["c"] > 0 and x["v"] > 0]
        if de_hoy:
            return de_hoy[-1]["c"] * de_hoy[-1]["v"], de_hoy[-1]["v"], hoy
        if foto and float(foto.get("v") or 0) > 0:
            return float(foto.get("c") or 0) * float(foto.get("v") or 0), float(foto.get("v") or 0), hoy
    if not previas:
        return None
    u = max(previas, key=lambda x: x["date"])
    return u["c"] * u["v"], u["v"], u["date"]


def liquidez_cedears(items, ahora=None, workers=3, guardada=None):
    """{yahoo: {'monto_dia': US$ operados en la última rueda cerrada en la línea D del CEDEAR (la de más monto si hay varias), 'volumen_dia': nominales, 'linea': símbolo D,
    'fecha': rueda medida}}. Se mide la última rueda CERRADA de BYMA (monto_rueda_cerrada), no la que está en curso. {} si no hay ningún dato: sin dato no se marca «operable».
    Es lo de una rueda, no un promedio.
    'guardada' (opcional): {yahoo: {...}} lo mismo medido por una corrida anterior (el informe anterior lo guarda cifrado); se usa para un papel sin histórico de su línea D
    cuando la rueda de hoy no cerró, siempre que sea de una rueda anterior a hoy (si el histórico de BYMA no trae las líneas D, la foto de la corrida de la noche sirve al día siguiente)."""
    ahora_ar = (ahora or datetime.now(timezone.utc)).astimezone(AR)
    foto = _foto_del_dia() if _rueda_byma_cerrada_hoy(ahora_ar) else {}
    simbolos = sorted({s for e in items for s in e["simbolos"]})
    with ThreadPoolExecutor(workers) as ex:
        historiales = dict(zip(simbolos, ex.map(lambda s: historial_linea_d(s, ahora_ar), simbolos)))
    out = {}
    for e in items:
        mejor = None
        for s in e["simbolos"]:
            m = monto_rueda_cerrada(historiales.get(s) or [], foto.get(s), ahora_ar)
            if m is None:
                continue
            if mejor is None or m[0] > mejor["monto_dia"]:
                mejor = {"monto_dia": m[0], "volumen_dia": m[1], "linea": s, "fecha": m[2]}
        g = (guardada or {}).get(e["yahoo"])
        if mejor is None and g and g.get("fecha") and g["fecha"] < ahora_ar.date().isoformat() and not _rueda_byma_cerrada_hoy(ahora_ar):
            mejor = {"monto_dia": float(g["monto_dia"]), "volumen_dia": float(g.get("volumen_dia") or 0), "linea": g.get("linea"), "fecha": g["fecha"], "de_corrida_anterior": True}
        if mejor:
            out[e["yahoo"]] = mejor
    return out


# ---------------------------------------------------------------- calendario de Nueva York

def _domingo(anio, mes, n):
    """El n-ésimo domingo del mes (n=1 es el primero)."""
    d = date(anio, mes, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def en_horario_de_verano(utc):
    """Horario de verano de EE.UU.: del 2.º domingo de marzo (2:00 hora local, 07:00 UTC) al 1.er domingo de noviembre (2:00 hora local de verano, 06:00 UTC)."""
    ini = datetime.combine(_domingo(utc.year, 3, 2), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=7)
    fin = datetime.combine(_domingo(utc.year, 11, 1), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=6)
    return ini <= utc < fin


def hora_ny(dt):
    """La misma hora de 'dt' (con zona) en Nueva York."""
    utc = dt.astimezone(timezone.utc)
    return utc.astimezone(timezone(timedelta(hours=-4 if en_horario_de_verano(utc) else -5)))


def sesion_cerrada_ny(ahora_ny):
    """Día hábil de Nueva York (calendario.py: lunes a viernes que no son feriado de la NYSE) con la rueda ya terminada (la vela de hoy está completa)."""
    return calendario.es_habil(ahora_ny.date(), "nueva_york") and (ahora_ny.hour, ahora_ny.minute) >= HORA_CIERRE_NY


def rueda_esperada_ny(ahora_ny):
    """La rueda que debe reflejar una corrida PROGRAMADA que arranca en 'ahora_ny' (hora de Nueva York). Igual criterio que generar_informe.rueda_esperada:
    GitHub atrasa las corridas horas, a veces al día siguiente con la rueda en curso. Día hábil con la rueda cerrada: la de hoy; cualquier otro momento: la última rueda hábil
    anterior a hoy (la vela de hoy, si la hay, queda afuera por corte_de_datos_ny). Los feriados de la NYSE salen de feriados.json: el 25/12/2026 no es una rueda faltante."""
    if sesion_cerrada_ny(ahora_ny):
        return ahora_ny.date()
    return calendario.habil_anterior(ahora_ny.date(), "nueva_york")


def corte_de_datos_ny(ahora_ny):
    """Fecha desde la cual se descartan velas: hoy si la rueda no cerró (la vela de hoy puede estar a medias); mañana si ya cerró o es fin de semana."""
    cerrada = not calendario.es_habil(ahora_ny.date(), "nueva_york") or (ahora_ny.hour, ahora_ny.minute) >= HORA_CIERRE_NY
    return ahora_ny.date() + timedelta(days=1) if cerrada else ahora_ny.date()
