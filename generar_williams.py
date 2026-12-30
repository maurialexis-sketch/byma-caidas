"""
generar_williams.py — Informe de la pestaña WILLIAMS: el Williams %R de la última rueda de TODAS las acciones y CEDEARs que se operan en BYMA (lo que ofrece Bull Market),
con los precios de Yahoo Finance. Solo información: no es un filtro de compra ni una recomendación. Publica el resultado CIFRADO en docs/data (funcion = «williams»).

Tres grupos (cada fila dice de cuál es):
  accion     acciones argentinas en pesos (paneles líder y general de BYMA)          → gráfico de Yahoo «<TICKER>.BA», en pesos
  cedear     CEDEARs en pesos (panel de CEDEARs de BYMA)                              → gráfico de Yahoo «<TICKER>.BA», en pesos (incluye el efecto del dólar y del ratio)
  cedear_ny  CEDEARs que Bull Market ofrece en dólares (cedears_dolar.json, del PDF)  → gráfico de la bolsa de Nueva York, en dólares (el mismo de SAINT MARINO DÓLAR)

La lista de papeles en pesos sale de los paneles de BYMA (conector.universo; si BYMA no responde, de data912); los PRECIOS, de Yahoo Finance. Un papel en pesos que Yahoo
no tiene se mide con el histórico de data912 o, si tampoco, con el de BYMA (serie_sin_yahoo).
El informe guarda, de cada papel, los máximos y mínimos de las últimas ruedas y los últimos cierres (config_osciladores.json → pantalla_williams), así la página recalcula
el %R con el período y los límites que se elijan ahí, sin volver a correr. El %R que viaja calculado (y el del mail) usa los de fábrica (config_osciladores.json → williams_r) o, en una corrida manual desde «Correr ahora»,
los que la persona tenía cargados en la página (--periodo, --sobrecompra, --sobreventa). El informe y el mail dicen con cuáles se corrió.
Segundo listado, «Doble pico Williams» (doble_pico): la figura de dos mínimos debajo de la sobreventa con un rebote corto entre ellos y el cruce hacia arriba después del segundo
(config_osciladores.json → doble_pico). Es un AVISO para mirar el gráfico, no una señal de compra.

    python generar_williams.py                      CLAVE_ACCESO en el entorno (en GitHub: un "secret")
    python generar_williams.py --periodo=14 --sobrecompra=-20 --sobreventa=-77   corrida manual con el período y los límites elegidos en la página (vacío = el de fábrica)
    python generar_williams.py --doble-pico=2,5,-70,5,2,3   corrida manual con los parámetros del listado «Doble pico Williams» elegidos en la página (vacío = los de fábrica)
    python generar_williams.py --programado         corrida automática: si ningún grupo tiene la rueda que corresponde, saltea y avisa (no falla)
    python generar_williams.py --programado --repaso  pasada de madrugada (Repaso de madrugada): publica solo si la rueda anterior todavía no tiene informe completo
    python generar_williams.py --cache c.json       guarda/usa el histórico bajado (desarrollo local)
    python generar_williams.py --solo-claro r.json  escribe el resultado SIN cifrar y no publica (desarrollo local)
"""
import argparse, json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import backtest as bt
import conector
import correo, fuente_ny as ny, fuente_respaldo as fr, generar, generar_backtest as gb, generar_informe as gi, osciladores, reloj
import parametros, parametros_macd, parametros_macd_dolar

FUNCION = "williams"
DIAS = 95                     # días corridos de histórico que se piden a Yahoo (~60 ruedas): alcanza para las ruedas que guarda el informe
WORKERS = 4
DECIMALES = 6                 # cifras significativas de los precios que viajan en el informe (con períodos cortos el rango es chico: con 5 el %R se movía una décima)
GRUPOS = {"accion": {"nombre": "Acciones argentinas", "moneda": "ARS", "fuente": "Yahoo Finance (.BA, en pesos)"},
          "cedear": {"nombre": "CEDEARs en pesos", "moneda": "ARS", "fuente": "Yahoo Finance (.BA, en pesos)"},
          "cedear_ny": {"nombre": "CEDEARs en dólares (gráfico de Nueva York)", "moneda": "USD", "fuente": ny.NOMBRE}}
AVISO = "Solo información: el Williams %R dice dónde cerró cada papel dentro de su rango reciente. No es una señal de compra o venta por sí solo."
NOTA = ("Precios de Yahoo Finance. Acciones y CEDEARs en pesos: la línea de BYMA en Yahoo («.BA»); el %R del CEDEAR en pesos incluye el movimiento del dólar. "
        "CEDEARs en dólares: el gráfico de la bolsa de Nueva York de la empresa (no el CEDEAR). Un papel con pocas operaciones puede tener máximos y mínimos pobres en Yahoo y un %R poco confiable.")


def anotar(texto, nivel="warning"):
    """Aviso visible en la corrida de GitHub Actions (anotación y resumen) sin hacerla fallar."""
    print(f"::{nivel} title=Williams::{texto}")
    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen:
        with open(resumen, "a", encoding="utf-8") as f:
            f.write(f"### Williams\n\n{texto}\n")


def config_pantalla(cfg=None):
    """{'periodo', 'sobrecompra', 'sobreventa', 'ruedas', 'historia', 'periodo_max'} validado, de config_osciladores.json."""
    cfg = cfg or osciladores.cargar()
    w, p = cfg["williams_r"], cfg.get("pantalla_williams") or {}
    ruedas, historia = p.get("ruedas"), p.get("historia")
    if not (osciladores._entero(ruedas, 3) and osciladores._entero(historia, 0) and ruedas - historia >= 2):
        raise ValueError("config_osciladores.json: 'pantalla_williams' tiene que tener 'ruedas' y 'historia' enteros con ruedas − historia >= 2")
    if w["periodo"] > ruedas - historia:
        raise ValueError(f"config_osciladores.json: el período de fábrica del %R ({w['periodo']}) no entra en la pantalla (ruedas − historia = {ruedas - historia})")
    fab = {"periodo": w["periodo"], "sobrecompra": w["sobrecompra"], "sobreventa": w["sobreventa"]}
    dp = validar_doble_pico(cfg.get("doble_pico"), historia, "config_osciladores.json: 'doble_pico'")
    return {**fab, "ruedas": ruedas, "historia": historia, "periodo_max": ruedas - historia, "fabrica": fab, "limites": "fabrica",
            "doble_pico": dp, "doble_pico_fabrica": dict(dp)}


DP_CLAVES = ("separacion_min", "separacion_max", "techo_rebote", "rebote_minimo", "tolerancia", "vigencia")


def validar_doble_pico(dp, historia, donde="Doble pico"):
    """Los parámetros del listado «Doble pico Williams», validados (mismas reglas que la página, wrDpLeer). ValueError si no valen."""
    if not isinstance(dp, dict) or any(k not in dp for k in DP_CLAVES):
        raise ValueError(f"{donde}: faltan valores ({', '.join(DP_CLAVES)})")
    a, b, vig = dp["separacion_min"], dp["separacion_max"], dp["vigencia"]
    if not (osciladores._entero(a, 2) and osciladores._entero(b, 2) and a <= b and osciladores._entero(vig, 1)):
        raise ValueError(f"{donde}: la separación entre mínimos va de 2 ruedas en adelante (mínima <= máxima) y la vigencia del cruce es de 1 rueda o más")
    if b + vig + 1 > historia + 1:
        raise ValueError(f"{donde}: separación máxima ({b}) + vigencia ({vig}) + 1 no entra en las {historia + 1} ruedas de %R que trae el informe")
    if not (osciladores._numero(dp["techo_rebote"]) and -100 <= dp["techo_rebote"] <= 0):
        raise ValueError(f"{donde}: el techo del rebote es un número de 0 a −100")
    if not (osciladores._numero(dp["rebote_minimo"]) and dp["rebote_minimo"] >= 0 and osciladores._numero(dp["tolerancia"]) and dp["tolerancia"] >= 0):
        raise ValueError(f"{donde}: el rebote mínimo y la tolerancia son números de 0 o más")
    return {k: dp[k] for k in DP_CLAVES}


def _num(texto):
    """Texto del formulario (o de la línea de comandos) a número; '' o None = no se eligió. Acepta coma decimal."""
    if texto is None or str(texto).strip() == "":
        return None
    try:
        x = float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"«{texto}» no es un número")
    return int(x) if x == int(x) else x


def con_doble_pico(cp, texto=None):
    """El 'cp' con los parámetros del doble pico elegidos en la página: «separacion_min,separacion_max,techo_rebote,rebote_minimo,tolerancia,vigencia» (vacío = los de fábrica).
    Acepta coma decimal si los valores van separados por punto y coma. ValueError si no valen."""
    if texto is None or str(texto).strip() == "":
        return cp
    t = str(texto).strip()
    partes = [x.strip() for x in (t.split(";") if ";" in t else t.split(","))]
    if len(partes) != len(DP_CLAVES):
        raise ValueError(f"Doble pico: van {len(DP_CLAVES)} valores ({', '.join(DP_CLAVES)}); llegó «{texto}».")
    dp = dict(zip(DP_CLAVES, (_num(x) for x in partes)))
    dp = validar_doble_pico(dp, cp["historia"])
    return {**cp, "doble_pico": dp, "limites": "elegidos" if dp != cp["doble_pico_fabrica"] or cp["limites"] == "elegidos" else cp["limites"]}


def con_limites(cp, periodo=None, sobrecompra=None, sobreventa=None):
    """El 'cp' con el período y los límites que se eligieron al correr (los vacíos quedan los de fábrica). Mismas reglas que la página (wrLeer); ValueError si no valen."""
    p, sc, sv = _num(periodo), _num(sobrecompra), _num(sobreventa)
    if p is None and sc is None and sv is None:
        return cp
    p = cp["periodo"] if p is None else p
    sc = cp["sobrecompra"] if sc is None else sc
    sv = cp["sobreventa"] if sv is None else sv
    if not (isinstance(p, int) and 2 <= p <= cp["periodo_max"]):
        raise ValueError(f"Período: un número entero de 2 a {cp['periodo_max']} ruedas (llegó {periodo}).")
    if not (-100 <= sc <= 0 and -100 <= sv <= 0):
        raise ValueError(f"Sobrecompra y sobreventa: números de 0 a −100 (llegaron {sobrecompra} y {sobreventa}).")
    if not sv < sc:
        raise ValueError(f"La sobreventa ({sv}) tiene que ser más baja que la sobrecompra ({sc}).")
    elegidos = {"periodo": p, "sobrecompra": sc, "sobreventa": sv}
    return {**cp, **elegidos, "limites": "fabrica" if elegidos == cp["fabrica"] and cp.get("doble_pico") == cp.get("doble_pico_fabrica") else "elegidos"}


def pisos_liquidez():
    """Pisos para marcar «operable», los MISMOS que la persona tiene guardados en las otras pantallas (no hay cifras propias de Williams):
      accion     piso de liquidez de CANDIDATOS (parametros.json → piso_millones): monto promedio de 5 ruedas, en millones de $
      cedear     piso de SAN MARINO (parametros_macd.json → macd_piso_millones): monto promedio de 5 ruedas, en millones de $
      cedear_ny  piso de SAINT MARINO DÓLAR (parametros_macd_dolar.json → dolar_piso_miles): US$ operados en la última rueda CERRADA de la línea D, en miles."""
    return {"accion": {"piso": parametros.cargar()["piso_millones"], "unidad": "M$", "mide": "monto promedio de 5 ruedas", "de": "Candidatos"},
            "cedear": {"piso": parametros_macd.cargar()["macd_piso_millones"], "unidad": "M$", "mide": "monto promedio de 5 ruedas", "de": "San Marino"},
            "cedear_ny": {"piso": parametros_macd_dolar.cargar()["dolar_piso_miles"], "unidad": "mil US$", "mide": "operado en la última rueda cerrada de la línea D en BYMA",
                          "de": "Saint Marino Dólar"}}


def marcar_operables(filas, grupos, pisos):
    """Pone en cada fila 'operable' (True/False) y, si no lo es, 'no_operable' con el motivo: 'sin_dato' (no hay monto), 'debajo_del_piso' o 'dato_viejo' (el papel no cotizó en la
    rueda de su grupo: su monto es de otro día). No saca filas: la página y el mail muestran los operables y cuentan aparte los que no lo son (como SAN MARINO, sin bajar el piso)."""
    for f in filas:
        g, piso = f["g"], pisos[f["g"]]["piso"]
        monto = f.get("monto_miles_usd") if g == "cedear_ny" else f.get("monto5_millones")
        ref = (grupos.get(g) or {}).get("fecha")
        motivo = ("sin_dato" if monto is None else "dato_viejo" if ref and f["f"] != ref else "debajo_del_piso" if monto < piso else None)
        f["operable"] = motivo is None
        f.pop("no_operable", None)
        if motivo:
            f["no_operable"] = motivo
    for g, x in grupos.items():
        propias = [f for f in filas if f["g"] == g]
        x["operables"] = sum(1 for f in propias if f.get("operable"))
        x["piso"] = dict(pisos[g])
    return filas


def sig(x, d=DECIMALES):
    """Redondeo a 'd' cifras significativas (enteros quedan enteros)."""
    if x is None:
        return None
    y = float(f"{x:.{d}g}")
    return int(y) if y == int(y) and abs(y) < 1e15 else y


def williams_en(h, l, c, n, atras=0):
    """%R de la rueda que está 'atras' ruedas antes de la última (0 = la última). Mismas listas alineadas por el final (h y l pueden ser más largas que c)."""
    if atras >= len(c):
        return None
    altos, bajos, cierre = h[:len(h) - atras], l[:len(l) - atras], c[len(c) - 1 - atras]
    return osciladores.williams_r(altos, bajos, [cierre] * n, n)      # la cuenta de las fichas; de los cierres solo usa el último (c puede ser más corta que h y l)


def cambio(hoy, ayer, sc, sv):
    """Qué pasó entre ayer y hoy respecto de los límites: 'sale_sobreventa' (estaba por debajo de sobreventa y hoy no), 'entra_sobreventa', 'sale_sobrecompra', 'entra_sobrecompra' o None."""
    if hoy is None or ayer is None:
        return None
    if ayer < sv <= hoy:
        return "sale_sobreventa"
    if hoy < sv <= ayer:
        return "entra_sobreventa"
    if ayer > sc >= hoy:
        return "sale_sobrecompra"
    if hoy > sc >= ayer:
        return "entra_sobrecompra"
    return None


def serie_wr(h, l, c, n, largo):
    """El %R de las últimas 'largo' ruedas, de la más vieja a la más nueva (None donde faltan ruedas). Misma cuenta que williams_en."""
    return [williams_en(h, l, c, n, atras) for atras in range(largo - 1, -1, -1)]


def doble_pico(s, sv, dp):
    """Figura «doble pico» en la serie del %R 's' (de la más vieja a la más nueva), o None. Solo AVISO: no es una señal de compra.
    Cuenta, con sv = límite de sobreventa:
      cruce      el %R pasa de debajo de sv a sv o más (s[k-1] < sv <= s[k]) en las últimas 'vigencia' ruedas (si hay varios, el más reciente);
      2º mínimo  el más bajo entre el rebote y el cruce, debajo de sv, y desde él hasta el cruce el %R sigue debajo de sv;
      1º mínimo  'separacion_min' a 'separacion_max' ruedas antes del 2º, debajo de sv, el más bajo entre él y el rebote, y no más alto que la rueda anterior;
      rebote     el %R más alto entre los dos mínimos: no pasa de 'techo_rebote' y sube al menos 'rebote_minimo' puntos sobre el más alto de los dos mínimos;
      el 2º mínimo es igual o más alto que el 1º, con 'tolerancia' puntos de margen (1º −96 y 2º −97 vale con tolerancia 2; 2º −99 no).
    Devuelve {'min1','rebote','min2','cruce'}: cada uno [ruedas atrás desde la última, %R]."""
    n = len(s)
    a, b, techo, reb, tol, vig = (dp[k] for k in DP_CLAVES)
    ok = lambda x: x is not None
    for k in range(n - 1, max(0, n - vig) - 1, -1):
        if k < 1 or not (ok(s[k]) and ok(s[k - 1]) and s[k - 1] < sv <= s[k]):
            continue
        j = k - 1
        while j >= 0 and ok(s[j]) and s[j] < sv:                         # el 2º mínimo está en el tramo debajo de sv que termina en el cruce
            tramo = s[j:k]
            if s[j] == min(tramo):
                for i in range(j - a, j - b - 1, -1):
                    if i < 0:
                        break
                    medio = s[i + 1:j]
                    if not ok(s[i]) or s[i] >= sv or not all(ok(x) for x in medio):
                        continue
                    r = max(medio)
                    p = i + 1 + medio.index(r)
                    if r > techo or r - max(s[i], s[j]) < reb:
                        continue
                    if s[i] != min(s[i:p + 1]) or s[j] != min(s[p:k]) or s[j] < s[i] - tol:
                        continue
                    if i > 0 and ok(s[i - 1]) and s[i - 1] < s[i]:
                        continue
                    r2 = lambda x: round(x, 2)
                    return {"min1": [n - 1 - i, r2(s[i])], "rebote": [n - 1 - p, r2(r)], "min2": [n - 1 - j, r2(s[j])], "cruce": [n - 1 - k, r2(s[k])]}
            j -= 1
    return None


def fila(papel, grupo, cp, extra=None):
    """La fila de un papel: sus últimas ruedas (para que la página recalcule) y el %R de fábrica de hoy y de ayer con su lectura. None si no tiene ruedas suficientes."""
    if len(papel.c) < 2:
        return None
    r, k = cp["ruedas"], cp["historia"] + 1
    wr = williams_en(papel.h, papel.l, papel.c, cp["periodo"])
    ant = williams_en(papel.h, papel.l, papel.c, cp["periodo"], 1)
    r2 = lambda x: None if x is None else round(x, 2)
    out = {"t": papel.ticker, "g": grupo, "f": str(papel.f[-1]), "cierre": sig(papel.c[-1]),
           "h": [sig(x) for x in papel.h[-r:]], "l": [sig(x) for x in papel.l[-r:]], "c": [sig(x) for x in papel.c[-k:]],
           "wr": r2(wr), "wr_ant": r2(ant), "lectura": osciladores.lectura(wr, cp["sobrecompra"], cp["sobreventa"]),
           "cambio": cambio(wr, ant, cp["sobrecompra"], cp["sobreventa"]), "fs": [str(x) for x in papel.f[-k:]]}
    dp = doble_pico(serie_wr(out["h"], out["l"], out["c"], cp["periodo"], k), cp["sobreventa"], cp["doble_pico"])   # sobre las series que viajan: la página da lo mismo
    if dp:
        out["doble_pico"] = {z: [d, v, out["fs"][len(out["fs"]) - 1 - d] if d < len(out["fs"]) else None] for z, (d, v) in dp.items()}   # [ruedas atrás, %R, fecha]
    if papel.ajustes:
        out["ajustes"] = [{"fecha": a["fecha"], "razon": a["razon"], "tipo": a["tipo"]} for a in papel.ajustes[-2:]]
    out.update(extra or {})
    return out


def resumen_grupo(filas, grupo, pedidos=None, sin_respuesta=(), sin_datos=(), esperada=None):
    """Cuántos hay en cada zona (con el período y los límites de la corrida) y la rueda de referencia del grupo (la de la mayoría de los papeles).
    Con 'pedidos' (cuántos papeles del grupo se pidieron a Yahoo), 'sin_respuesta' y 'sin_datos' (tickers del grupo), el resumen dice cuántos quedaron afuera y cuáles,
    para que dos corridas se puedan comparar. Con 'esperada' (la rueda que correspondía), marca 'atrasada' si el grupo quedó en una rueda anterior."""
    propias = [f for f in filas if f["g"] == grupo]
    fechas = {}
    for f in propias:
        fechas[f["f"]] = fechas.get(f["f"], 0) + 1
    ref = max(fechas, key=lambda d: (fechas[d], d)) if fechas else None
    cuenta = {z: sum(1 for f in propias if f["lectura"] == z) for z in ("sobreventa", "neutral", "sobrecompra")}
    out = {**GRUPOS[grupo], "fecha": ref, "con_datos": len(propias), "sin_datos_en_la_fecha": sum(1 for f in propias if f["f"] != ref),
           "con_dato_viejo": sorted(f["t"] for f in propias if f["f"] != ref), **cuenta}
    if pedidos is not None:
        out.update({"pedidos": pedidos, "sin_respuesta": sorted(sin_respuesta), "sin_datos": sorted(sin_datos)})
    if esperada is not None:
        out["rueda_esperada"] = str(esperada)
        out["atrasada"] = bool(ref) and date.fromisoformat(ref) < esperada
    return out


def resumenes(filas, pedidos, fallidos, sin_datos, esp):
    """Los tres resúmenes con sus conteos: 'pedidos' y 'fallidos' son listas de (grupo, ticker); 'sin_datos' también."""
    return {g: resumen_grupo(filas, g, sum(1 for x, _ in pedidos if x == g), [t for x, t in fallidos if x == g], [t for x, t in sin_datos if x == g], esp.get(g))
            for g in GRUPOS}


TOPE_FALLAS_912 = 20          # si data912 no responde esta cantidad de veces en una corrida, no se le pide más (la corrida sigue con Yahoo solo)
COMPLETADAS = {"accion": 0, "cedear": 0, "fallas_data912": 0}     # papeles en pesos cuya serie de Yahoo se completó con data912 en esta corrida
_candado = threading.Lock()


def completar_pesos(ticker, grupo, filas, esperada):
    """Serie de Yahoo (.BA) de un papel en pesos con las ruedas que le faltan hasta la 'esperada', tomadas de data912 (fr.completar_con_data912).
    Solo se pide a data912 si a Yahoo le falta la rueda esperada; nunca pisa una vela de Yahoo. Un papel que Yahoo no tiene va por serie_sin_yahoo."""
    if not filas or esperada is None:
        return filas
    hasta = esperada.isoformat()
    base, despues = [f for f in filas if f["date"] <= hasta], [f for f in filas if f["date"] > hasta]     # 'despues': la vela de una rueda en curso (la saca el corte)
    if not base or max(f["date"] for f in base) >= hasta:
        return filas
    with _candado:
        if COMPLETADAS["fallas_data912"] >= TOPE_FALLAS_912:
            return filas
    extra = fr.historico_data912(ticker, grupo)
    if extra is None:
        with _candado:
            COMPLETADAS["fallas_data912"] += 1
        return filas
    base, n = fr.completar_con_data912(base, extra, hasta)
    if not n:
        return filas
    with _candado:
        COMPLETADAS[grupo] += 1
    return base + despues


TOPE_FALLAS_BYMA = 20         # si el histórico de BYMA no responde esta cantidad de veces en una corrida, no se le pide más
SIN_YAHOO = {"accion": {"data912": 0, "byma": 0}, "cedear": {"data912": 0, "byma": 0}, "fallas_byma": 0}   # papeles en pesos que Yahoo no tiene, medidos con otra fuente


def serie_sin_yahoo(ticker, grupo, esperada):
    """Velas de un papel en pesos que Yahoo (.BA) no tiene (o tiene con menos de 2 ruedas): primero el histórico de data912 y, si data912 tampoco lo tiene
    o no llega a la rueda 'esperada', el histórico de BYMA (conector.get_daily_ohlc, el mismo que usan Candidatos y San Marino). Lista vacía si ninguna lo tiene
    (un papel que no cotiza hace tiempo sigue sin datos). El 30/12/2026 Yahoo no tenía 337 de 703 CEDEARs en pesos, entre ellos META, VIST, AVGO y XLK."""
    v912 = []
    with _candado:
        pedir_912 = COMPLETADAS["fallas_data912"] < TOPE_FALLAS_912
    if pedir_912:
        extra = fr.historico_data912(ticker, grupo)
        if extra is None:
            with _candado:
                COMPLETADAS["fallas_data912"] += 1
        elif extra:
            v912 = fr._velas(extra, DIAS, None)
    al_dia = esperada is None or (v912 and datetime.fromtimestamp(v912[-1]["t"], fr.AR).date() >= esperada)
    if len(v912) >= 2 and al_dia:
        with _candado:
            SIN_YAHOO[grupo]["data912"] += 1
        return v912
    with _candado:
        pedir_byma = conector.FUENTE != "respaldo" and SIN_YAHOO["fallas_byma"] < TOPE_FALLAS_BYMA   # con el respaldo, BYMA no responde
    vb = []
    if pedir_byma:
        try:
            vb = conector.get_daily_ohlc(ticker, DIAS)
        except Exception:                                                   # BYMA caído o con error: el papel sigue con lo que haya
            with _candado:
                SIN_YAHOO["fallas_byma"] += 1
    if len(vb) >= 2 and (not v912 or vb[-1]["t"] > v912[-1]["t"]):
        with _candado:
            SIN_YAHOO[grupo]["byma"] += 1
        return vb
    if len(v912) >= 2:
        with _candado:
            SIN_YAHOO[grupo]["data912"] += 1
        return v912
    return []


def avisos_sin_yahoo():
    """Avisos (texto) de los grupos en pesos con papeles que Yahoo no tiene y se midieron con data912 o con el histórico de BYMA."""
    out = []
    for g in ("accion", "cedear"):
        n912, nb = SIN_YAHOO[g]["data912"], SIN_YAHOO[g]["byma"]
        if n912 or nb:
            de = " y ".join(x for x in (f"{n912} con data912" if n912 else "", f"{nb} con el histórico de BYMA" if nb else "") if x)
            out.append(f"{GRUPOS[g]['nombre']}: {n912 + nb} papeles que Yahoo no tiene se midieron con otra fuente ({de}).")
    if SIN_YAHOO["fallas_byma"] >= TOPE_FALLAS_BYMA:
        out.append(f"El histórico de BYMA no respondió {SIN_YAHOO['fallas_byma']} veces: algunos papeles que Yahoo no tiene quedaron sin datos.")
    return out


def avisos_completadas(esp):
    """Avisos (texto) de los grupos en pesos que se completaron con data912 en esta corrida."""
    out = []
    for g in ("accion", "cedear"):
        if COMPLETADAS[g] and esp.get(g):
            out.append(f"{GRUPOS[g]['nombre']}: a {COMPLETADAS[g]} papeles Yahoo les faltaban las últimas ruedas (hasta la del {esp[g]:%d/%m/%Y}); se completaron con data912, "
                       "otra fuente gratuita (sus cierres coinciden con los de Yahoo con ~0,1% de diferencia mediana).")
    if COMPLETADAS["fallas_data912"] >= TOPE_FALLAS_912:
        out.append(f"data912 no respondió {COMPLETADAS['fallas_data912']} veces: no se completaron con ella los papeles en pesos que le faltaban a Yahoo.")
    return out


def bajar(pedidos, cache=None, esperada=None):
    """{(grupo, ticker): velas} con pedidos en paralelo y un segundo pase de a uno para los que fallaron; también la lista de los que no respondieron.
    Con 'esperada' ({grupo: fecha}), a la serie de Yahoo de un papel en pesos que no llega a esa rueda se le agregan las que faltan de data912 (completar_pesos)."""
    esperada = esperada or {}
    with _candado:
        COMPLETADAS.update({"accion": 0, "cedear": 0, "fallas_data912": 0})
        SIN_YAHOO.update({"accion": {"data912": 0, "byma": 0}, "cedear": {"data912": 0, "byma": 0}, "fallas_byma": 0})
    if cache and os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            c = json.load(f)
        gb.log(f"Histórico leído de la caché ({len(c['barras'])} papeles).")
        return {tuple(k.split("|", 1)): v for k, v in c["barras"].items()}, [tuple(x) for x in c["fallidos"]]

    def uno(gt):
        g, t = gt
        try:
            if g == "cedear_ny":
                return ny.get_daily_ohlc(t, DIAS)
            filas = fr._yahoo(t, DIAS)
            if len(filas) < 2:                                              # Yahoo no tiene el papel: data912 o el histórico de BYMA
                return serie_sin_yahoo(t, g, esperada.get(g))
            return fr._velas(completar_pesos(t, g, filas, esperada.get(g)), DIAS, None)
        except Exception as e:
            return e
    t0 = time.time()
    with ThreadPoolExecutor(WORKERS) as ex:
        res = list(ex.map(uno, pedidos))
    res = [uno(p) if isinstance(r, Exception) else r for p, r in zip(pedidos, res)]
    barras = {p: r for p, r in zip(pedidos, res) if not isinstance(r, Exception) and r}
    fallidos = [p for p, r in zip(pedidos, res) if isinstance(r, Exception)]
    otras = sum(SIN_YAHOO[g][f] for g in ("accion", "cedear") for f in ("data912", "byma"))      # los que Yahoo no tiene y salieron de otra fuente
    gb.log(f"Yahoo Finance: {len(barras) - otras} papeles con datos, {len(fallidos)} sin respuesta, {len(pedidos) - len(barras) + otras - len(fallidos)} que Yahoo no tiene "
           f"({otras} de ellos medidos con otra fuente), {time.time() - t0:.0f} s.")
    if any(COMPLETADAS.values()):
        gb.log(f"Completados con data912 (a Yahoo le faltaba la última rueda): {COMPLETADAS['accion']} acciones y {COMPLETADAS['cedear']} CEDEARs en pesos; "
               f"data912 no respondió {COMPLETADAS['fallas_data912']} veces.")
    if any(SIN_YAHOO[g][f] for g in ("accion", "cedear") for f in ("data912", "byma")) or SIN_YAHOO["fallas_byma"]:
        gb.log("Papeles en pesos que Yahoo no tiene, medidos con otra fuente: "
               + "; ".join(f"{GRUPOS[g]['nombre']} {SIN_YAHOO[g]['data912']} con data912 y {SIN_YAHOO[g]['byma']} con BYMA" for g in ("accion", "cedear"))
               + f"; el histórico de BYMA no respondió {SIN_YAHOO['fallas_byma']} veces.")
    if cache:
        with open(cache, "w", encoding="utf-8") as f:
            json.dump({"barras": {f"{g}|{t}": v for (g, t), v in barras.items()}, "fallidos": fallidos}, f)
    return barras, fallidos


def criterios(cp):
    """Con qué período y límites se corrió, y los de fábrica (la página vuelve a estos con su botón)."""
    return {"williams_r": {k: cp[k] for k in ("periodo", "sobrecompra", "sobreventa")}, "williams_r_fabrica": dict(cp["fabrica"]), "limites": cp["limites"],
            "doble_pico": dict(cp["doble_pico"]), "doble_pico_fabrica": dict(cp["doble_pico_fabrica"])}


def compactar_fechas(filas):
    """Las fechas de las últimas ruedas de cada fila ('fs') viajan una sola vez por grupo (las de la mayoría de sus papeles); una fila con otras fechas (no cotizó algún día)
    conserva las suyas. Devuelve (filas, {grupo: fechas})."""
    cuenta = {}
    for f in filas:
        if f.get("fs"):
            cuenta.setdefault(f["g"], {}).setdefault(tuple(f["fs"]), 0)
            cuenta[f["g"]][tuple(f["fs"])] += 1
    cal = {g: list(max(c, key=lambda t: (c[t], t))) for g, c in cuenta.items()}
    out = [({k: v for k, v in f.items() if k != "fs"} if f.get("fs") == cal.get(f["g"]) else f) for f in filas]
    return out, cal


def armar(filas, cp, rel, origen, universo, avisos, datos, grupos=None):
    """Diccionario del informe."""
    grupos = grupos or {g: resumen_grupo(filas, g) for g in GRUPOS}
    filas, cal = compactar_fechas(filas)
    for g, fs in cal.items():
        if g in grupos:
            grupos[g] = {**grupos[g], "fechas": fs, "doble_pico": sum(1 for f in filas if f["g"] == g and f.get("doble_pico")),
                         "doble_pico_operables": sum(1 for f in filas if f["g"] == g and f.get("doble_pico") and f.get("operable"))}
    fechas = [g["fecha"] for g in grupos.values() if g["fecha"]]
    filas = sorted(filas, key=lambda f: (f["wr"] is None, f["wr"] if f["wr"] is not None else 0, f["g"], f["t"]))
    return {"funcion": FUNCION, "generado": rel.ahora().isoformat(timespec="seconds"), "fecha_datos": max(fechas) if fechas else None, "aviso": AVISO, "nota": NOTA,
            "grupos": grupos, "universo": universo, "filas": filas, "avisos": avisos, "datos": datos,
            "criterios": {**criterios(cp), "ruedas": cp["ruedas"], "historia": cp["historia"], "periodo_max": cp["periodo_max"]},
            "contexto": {"hora_mercado": rel.ahora().isoformat(timespec="seconds"), "fuente_hora": rel.fuente, "origen": origen, "advertencias": []}}


def armar_salteado(motivo, rel, cp, datos=None):
    """Registro (cifrado como cualquier informe) que avisa en la página que ese día no se generó informe, y por qué."""
    ahora = rel.ahora().isoformat(timespec="seconds")
    return {"funcion": FUNCION, "salteado": True, "motivo": motivo, "generado": ahora, "fecha_datos": None, "datos": datos or {},
            "criterios": criterios(cp),
            "contexto": {"hora_mercado": ahora, "fuente_hora": rel.fuente, "origen": "programada", "advertencias": []}}


def esperadas(ahora):
    """La rueda que debería tener cada grupo en una corrida programada: Buenos Aires para los dos en pesos, Nueva York para el de dólares."""
    ar, nyr = gi.rueda_esperada(ahora), ny.rueda_esperada_ny(ny.hora_ny(ahora))
    return {"accion": ar, "cedear": ar, "cedear_ny": nyr}


def grupos_al_dia(grupos, esp):
    """Los grupos cuya rueda de referencia ya es la esperada (o posterior)."""
    return [g for g, x in grupos.items() if x.get("fecha") and esp.get(g) and date.fromisoformat(x["fecha"]) >= esp[g]]


def ya_publicada(esp, key, carpeta=None, revisar=4):
    """Corridas programadas (la de la tarde y la de madrugada): ¿alguno de los últimos informes programados de Williams (no los salteos) ya tiene la rueda esperada en los tres grupos?
    Se mira la fecha de los datos dentro del informe. Si ya la tiene, no se vuelve a publicar ni a mandar por mail."""
    carpeta = carpeta or generar.DATOS
    ruta = os.path.join(carpeta, "indice.json")
    if not os.path.exists(ruta):
        return False
    with open(ruta, encoding="utf-8") as f:
        indice = json.load(f)
    for e in [e for e in indice if e.get("funcion") == FUNCION and not e.get("etiqueta")][:revisar]:
        try:
            with open(os.path.join(carpeta, e["archivo"]), encoding="utf-8") as f:
                r = generar.descifrar(json.load(f), key)
        except Exception:
            continue
        if (r.get("contexto") or {}).get("origen", "programada") != "programada":      # una manual pudo correr con otros límites: la programada sale igual
            continue
        if len(grupos_al_dia(r.get("grupos") or {}, esp)) == len(GRUPOS):
            return True
    return False


def motivo_de_salteo(grupos, esp, n_pedidos, n_con_datos):
    """Corrida programada: por qué no corresponde publicar (texto), o None."""
    if not n_con_datos:
        return "Yahoo Finance no devolvió datos de precios: no se puede generar el informe."
    if not grupos_al_dia(grupos, esp):
        return ("Ningún grupo tiene todavía la rueda que corresponde (acciones y CEDEARs en pesos: " + f"{esp['accion']:%d/%m/%Y}; Nueva York: {esp['cedear_ny']:%d/%m/%Y}). "
                "Pudo ser feriado o Yahoo todavía no publicó el cierre.")
    if n_con_datos < 0.5 * n_pedidos:
        return f"Yahoo Finance respondió con datos para solo {n_con_datos} de {n_pedidos} papeles: el informe saldría incompleto."
    return None


def main():
    ap = argparse.ArgumentParser(description="Informe WILLIAMS (%R de todas las acciones y CEDEARs, precios de Yahoo Finance), cifrado y publicado en docs/data")
    ap.add_argument("--cache", help="archivo JSON para guardar/leer el histórico (desarrollo local)")
    ap.add_argument("--solo-claro", metavar="ARCHIVO", help="escribe el resultado sin cifrar y no publica (desarrollo local)")
    ap.add_argument("--programado", action="store_true", help="corrida automática: si ningún grupo tiene la rueda que corresponde, la saltea y lo avisa (no falla)")
    ap.add_argument("--repaso", action="store_true", help="con --programado: pasada de madrugada; publica solo si la rueda anterior todavía no tiene informe completo")
    ap.add_argument("--periodo", help="corrida manual: período del %%R elegido en la página (vacío = el de fábrica)")
    ap.add_argument("--sobrecompra", help="corrida manual: límite de sobrecompra elegido en la página (vacío = el de fábrica)")
    ap.add_argument("--sobreventa", help="corrida manual: límite de sobreventa elegido en la página (vacío = el de fábrica)")
    ap.add_argument("--doble-pico", help="corrida manual: parámetros del listado Doble pico elegidos en la página, «sep_min,sep_max,techo,rebote_min,tolerancia,vigencia» (vacío = los de fábrica)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    contrasena = os.environ.get("CLAVE_ACCESO", "")           # (la contraseña de cifrado: no reasignar este nombre en ningún bucle)
    if not a.solo_claro and len(contrasena) < generar.MIN_CLAVE:
        sys.exit(f"Falta CLAVE_ACCESO (mínimo {generar.MIN_CLAVE} caracteres). Sin clave no se publica nada.")
    cp = config_pantalla()
    origen = "programada" if a.programado else "manual"
    if not a.programado:                                                    # la corrida automática usa siempre los de fábrica
        try:
            cp = con_limites(con_doble_pico(cp, a.doble_pico), a.periodo, a.sobrecompra, a.sobreventa)
        except ValueError as ex:
            sys.exit(f"Valores de Williams no válidos: {ex}")
    gb.log(f"%R de {cp['periodo']} ruedas, sobrecompra arriba de {cp['sobrecompra']}, sobreventa debajo de {cp['sobreventa']} "
           f"({'elegidos al correr' if cp['limites'] == 'elegidos' else 'de fábrica'}).")
    repaso = a.programado and a.repaso

    rel = reloj.Reloj()
    try:
        rel.sincronizar()
    except reloj.RelojError as ex:
        if not a.programado:
            raise
        rel = gi.RelojServidor()
        gb.log(f"AVISO: {ex}; se usa el reloj del servidor.")
    ahora = rel.ahora()
    ahora_ny = ny.hora_ny(ahora)
    esp = esperadas(ahora)
    corte = {"accion": gi.corte_de_datos(ahora), "cedear": gi.corte_de_datos(ahora), "cedear_ny": ny.corte_de_datos_ny(ahora_ny)}
    gb.log(f"Hora de mercado: {ahora.isoformat(timespec='seconds')} — {rel.fuente}. Se usan velas anteriores al {corte['accion']} (pesos) y al {corte['cedear_ny']} (Nueva York).")
    if a.programado and not a.solo_claro and ya_publicada(esp, generar.derivar(contrasena, generar.cargar_meta())):
        gb.log(f"{'Segunda pasada' if repaso else 'Corrida programada'}: la rueda ya tiene informe completo. No se hace nada.")
        return

    avisos, datos = [], {"fuente_precios": "Yahoo Finance"}
    especies = conector.universo()                                          # {ticker: 'accion' | 'cedear'}, solo líneas en pesos
    datos["fuente_lista"] = "data912 (BYMA no respondió)" if conector.FUENTE == "respaldo" else "paneles de BYMA"
    if conector.FUENTE == "respaldo":
        avisos.append("La lista de papeles en pesos salió de data912 porque los paneles de BYMA no respondieron. Los precios son de Yahoo Finance igual.")
    items_ny = ny.universo()
    pedidos = [(tipo, t) for t, tipo in sorted(especies.items())] + [("cedear_ny", e["yahoo"]) for e in items_ny]
    gb.log(f"Universo: {sum(1 for g, _ in pedidos if g == 'accion')} acciones y {sum(1 for g, _ in pedidos if g == 'cedear')} CEDEARs en pesos, {len(items_ny)} CEDEARs en dólares.")
    barras, fallidos = bajar(pedidos, a.cache, esp)
    if not a.cache:
        avisos += avisos_completadas(esp) + avisos_sin_yahoo()
        datos["completadas_data912"] = {g: COMPLETADAS[g] for g in ("accion", "cedear")}
        datos["sin_yahoo"] = {g: dict(SIN_YAHOO[g]) for g in ("accion", "cedear")}

    liq = ny.liquidez_cedears(items_ny)
    nombre = {e["yahoo"]: e["nombre"] for e in items_ny}
    lineas = {e["yahoo"]: e["simbolos"] for e in items_ny}
    filas, sin_datos = [], []                                               # sin_datos: (grupo, ticker) con menos de 2 ruedas
    for (g, t), b in barras.items():
        p = bt.Papel(t, "cedear" if g != "accion" else "accion", b, corte[g])
        if g == "cedear_ny":
            l = liq.get(t)
            extra = {"nombre": nombre.get(t), "lineas_d": lineas.get(t, []), "monto_miles_usd": None if not l else round(l["monto_dia"] / 1000, 1),
                     "fecha_liquidez": None if not l else l.get("fecha")}
        else:
            extra = {"monto_millones": round(p.monto[-1] / 1e6, 1) if p.monto else None,
                     "monto5_millones": round(p.monto5[-1] / 1e6, 1) if p.monto5 and len(p.monto) >= bt.PARAMS["ruedas_liquidez"] else None}
        f = fila(p, g, cp, extra)
        if f:
            filas.append(f)
        else:
            sin_datos.append((g, t))
    if not liq:
        avisos.append("No se pudo consultar lo operado hoy en las líneas en dólares de BYMA: los CEDEARs en dólares salen sin monto.")
    sin_datos += [(g, t) for (g, t) in pedidos if (g, t) not in barras and (g, t) not in fallidos]     # no lo tiene ninguna fuente
    grupos = resumenes(filas, pedidos, fallidos, sin_datos, esp)
    pisos = pisos_liquidez()
    marcar_operables(filas, grupos, pisos)
    if liq:
        fechas_liq = sorted({f["fecha_liquidez"] for f in filas if f.get("fecha_liquidez")})
        if fechas_liq:
            avisos.append("CEDEARs en dólares: «operable» se midió con lo operado en la línea D de BYMA en la última rueda cerrada ("
                          + ", ".join(f"{date.fromisoformat(d):%d/%m/%Y}" for d in fechas_liq[-2:]) + "), nunca con la rueda en curso.")
    universo = {"pedidos": len(pedidos), "con_datos": len(filas), "sin_respuesta": [t for _, t in fallidos], "sin_datos_en_yahoo": sorted(t for _, t in sin_datos)}
    for g, x in grupos.items():
        if x["fecha"] and esp.get(g) and date.fromisoformat(x["fecha"]) < esp[g]:
            quien = "ni Yahoo ni data912 tenían todavía" if g in ("accion", "cedear") else "Yahoo todavía no tenía"
            avisos.append(f"{x['nombre']}: los datos llegan hasta la rueda del {date.fromisoformat(x['fecha']):%d/%m/%Y}; {quien} la del {esp[g]:%d/%m/%Y}.")
    if fallidos:
        avisos.append(f"Yahoo Finance no respondió para {len(fallidos)} papeles: no están en la lista.")

    if a.programado:
        motivo = motivo_de_salteo(grupos, esp, len(pedidos), len(filas))
        if motivo:
            if repaso:
                gb.log("Segunda pasada: " + motivo + " No se publica nada.")
                return
            out = armar_salteado(motivo, rel, cp, datos)
            anotar("SALTEADO: " + motivo)
            if a.solo_claro:
                with open(a.solo_claro, "w", encoding="utf-8") as f:
                    json.dump(out, f, ensure_ascii=False, indent=1)
            else:
                gb.log("Guardado cifrado (aviso de informe salteado): docs/data/" + generar.guardar(FUNCION, out, generar.derivar(contrasena, generar.cargar_meta()), etiqueta="SALTEADO"))
                correo.enviar(out, gb.log)
            return
        if repaso:
            avisos.append("Segunda pasada de madrugada: la corrida de la noche no encontró en Yahoo la rueda del día (o no llegó a correr).")

    out = armar(filas, cp, rel, origen, universo, avisos, datos, grupos)
    out["liquidez"] = pisos
    if a.solo_claro:
        with open(a.solo_claro, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        gb.log(f"Resultado SIN cifrar escrito en {a.solo_claro} (no subir a ningún repositorio).")
    else:
        archivo = generar.guardar(FUNCION, out, generar.derivar(contrasena, generar.cargar_meta()))
        gb.log(f"Guardado cifrado: docs/data/{archivo}")
        correo.enviar(out, gb.log)                                         # copia en claro SOLO por mail, sin las series (ver correo.py)
    print("WILLIAMS: " + "; ".join(f"{x['nombre']} {x['con_datos']} de {x.get('pedidos', '-')} papeles al {x['fecha'] or '-'}" for x in out["grupos"].values()))   # solo cantidades: nada de tickers en el log


if __name__ == "__main__":
    main()
