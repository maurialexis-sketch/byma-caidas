"""
parametros_bl.py — Parámetros EDITABLES de la pestaña BOLLINGER LATERAL. Mismas reglas que parametros_macd.py: validados contra un rango; fuera de rango o con texto inválido la corrida
NO corre y no guarda nada (no se corrige en silencio). Los valores de fábrica salen de config_bollinger_lateral.json (no están escritos acá) y los últimos usados quedan en
parametros_bl.json (se commitea con el informe, y la corrida siguiente —incluida la automática— parte de ellos). Todos los porcentajes son brutos (sin comisiones).
El nivel de sobreventa del Williams %R se escribe en positivo (80 = −80), porque los campos no aceptan negativos.
"""
import json, os

import bollinger_lateral as bl
import parametros
from parametros import ErrorParametro

ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parametros_bl.json")
_C = bl.cargar()


def _e(clave, nombre, detalle, unidad, minimo, maximo, entero):
    return {"clave": "bl_" + clave, "nombre": nombre, "detalle": detalle, "unidad": unidad, "defecto": _C[clave], "minimo": minimo, "maximo": maximo, "entero": entero}


EDITABLES = [
    _e("bb_periodo", "Bollinger: período", "ruedas de la media central de las bandas (también es el objetivo)", "ruedas", 5, 100, True),
    _e("bb_desvios", "Bollinger: desvíos", "cuántos desvíos estándar separan cada banda de la media central", "desvíos", 0.5, 4, False),
    _e("media_corta", "Media corta", "ruedas de la media que tiene que estar casi plana y apenas por arriba de las velas", "ruedas", 5, 150, True),
    _e("media_larga", "Media larga", "ruedas de la media que tiene que estar por arriba de la corta y plana (mayor que la corta)", "ruedas", 20, 400, True),
    _e("pendiente_ruedas", "Ruedas para medir la pendiente", "cuántas ruedas atrás se compara cada media para saber si está plana", "ruedas", 2, 60, True),
    _e("caida_corta_max_pct", "Media corta: caída máxima", "cuánto pudo bajar la media corta en esas ruedas y seguir contando como lateral", "%", 0, 20, False),
    _e("subida_corta_max_pct", "Media corta: subida máxima", "cuánto pudo subir la media corta en esas ruedas y seguir contando como lateral", "%", 0, 20, False),
    _e("pendiente_larga_max_pct", "Media larga: movimiento máximo", "cuánto pudo moverse la media larga (para arriba o para abajo) en esas ruedas", "%", 0, 20, False),
    _e("dist_corta_max_pct", "Media corta sobre el precio: máximo", "cuánto por encima del cierre puede estar la media corta («apenas por arriba de las velas»)", "%", 0.1, 50, False),
    _e("toque_pct", "Margen para el toque de la banda", "el mínimo cuenta como toque si quedó a este % o menos por encima de la banda inferior (0 = tocarla o perforarla)", "%", 0, 10, False),
    _e("ruedas_banda", "Ruedas para buscar el toque", "en cuántas de las últimas ruedas puede estar el toque de la banda inferior (más que la vigencia del gatillo)", "ruedas", 1, 30, True),
    _e("ancho_min_pct", "Separación de bandas: mínima", "(banda superior − inferior) / media central", "%", 1, 100, False),
    _e("ancho_max_pct", "Separación de bandas: máxima", "(banda superior − inferior) / media central", "%", 1, 100, False),
    _e("wr_periodo", "Williams %R: período", "ruedas del oscilador del gatillo", "ruedas", 2, 100, True),
    _e("wr_sobreventa", "Williams %R: sobreventa", "nivel que tiene que cruzar hacia arriba, escrito en positivo (80 = −80)", "", 1, 99, True),
    _e("vigencia_gatillo", "Vigencia del gatillo", "ruedas, terminando hoy, en que pudo darse la vuelta adentro de la banda y el cruce del %R (1 = solo hoy)", "ruedas", 1, 10, True),
    _e("stop_pct", "Stop debajo de la banda inferior", "el stop va a este % por debajo de la banda inferior", "%", 0.1, 20, False),
    _e("piso_millones", "Piso de liquidez para «operable»", "monto promedio de 5 ruedas, en millones de $ (no descarta: marca «solo señal»)", "M $", 1, 100000, True),
]
POR_CLAVE = {e["clave"]: e for e in EDITABLES}


def defectos():
    return {e["clave"]: e["defecto"] for e in EDITABLES}


def leer(clave, texto):
    return parametros.leer(clave, texto, POR_CLAVE)


def validar(valores):
    """Valida todos los valores (tienen que estar todos). Devuelve el diccionario limpio."""
    faltan = [c for c in POR_CLAVE if c not in valores]
    if faltan:
        raise ErrorParametro("Faltan parámetros: " + ", ".join(faltan))
    v = {c: leer(c, valores[c]) for c in POR_CLAVE}
    if v["bl_media_corta"] >= v["bl_media_larga"]:
        raise ErrorParametro(f"Bollinger lateral: la media corta ({v['bl_media_corta']}) tiene que ser menor que la larga ({v['bl_media_larga']}).")
    if v["bl_ancho_min_pct"] > v["bl_ancho_max_pct"]:
        raise ErrorParametro(f"Bollinger lateral: la separación mínima ({v['bl_ancho_min_pct']}%) no puede ser mayor que la máxima ({v['bl_ancho_max_pct']}%).")
    if v["bl_ruedas_banda"] <= v["bl_vigencia_gatillo"]:
        raise ErrorParametro(f"Bollinger lateral: las ruedas para buscar el toque ({v['bl_ruedas_banda']}) tienen que ser más que la vigencia del gatillo ({v['bl_vigencia_gatillo']}),"
                             " porque el toque tiene que venir antes de la vuelta adentro de la banda.")
    return v


def cargar(ruta=ARCHIVO):
    """Los valores guardados; si todavía no hay archivo, los de fábrica. Un archivo inválido NO se corrige: se avisa."""
    if not os.path.exists(ruta):
        return defectos()
    with open(ruta, encoding="utf-8") as f:
        guardados = json.load(f)
    try:
        return validar({**defectos(), **guardados})
    except ErrorParametro as ex:
        raise ErrorParametro(f"El archivo {os.path.basename(ruta)} tiene valores inválidos ({ex}). Corregilo o borralo para volver a los valores de fábrica.")


def guardar(valores, ruta=ARCHIVO):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(validar(valores), f, ensure_ascii=False, indent=1)
        f.write("\n")


def combinar(guardados, pedidos):
    """Parte de los valores guardados y aplica los que se pidieron (los vacíos o None quedan como estaban). Devuelve (valores, cambios)."""
    valores = dict(guardados)
    cambios = {}
    for c, t in (pedidos or {}).items():
        if c not in POR_CLAVE:
            raise ErrorParametro(f"Parámetro desconocido: {c}")
        if t is None or (isinstance(t, str) and not t.strip()):
            continue
        v = leer(c, t)
        if v != valores[c]:
            cambios[c] = (valores[c], v)
        valores[c] = v
    return valores, cambios


def leer_texto(texto):
    """El campo único del workflow: «clave=valor;clave=valor» (la clave con o sin 'bl_'; coma decimal vale). Devuelve {clave: texto}."""
    pedidos = {}
    for parte in (texto or "").split(";"):
        if not parte.strip():
            continue
        if "=" not in parte:
            raise ErrorParametro(f"«{parte.strip()}»: falta el '=' (formato clave=valor;clave=valor).")
        c, t = (x.strip() for x in parte.split("=", 1))
        c = c if c.startswith("bl_") else "bl_" + c
        if c not in POR_CLAVE:
            raise ErrorParametro(f"Parámetro desconocido: {c}")
        pedidos[c] = t
    return pedidos


def descripcion(valores):
    """Lo que se muestra en el informe: cada editable con su valor, el de fábrica y si fue cambiado."""
    v = validar(valores)
    return {"editables": [{"clave": e["clave"], "nombre": e["nombre"], "detalle": e["detalle"], "unidad": e["unidad"], "valor": v[e["clave"]], "defecto": e["defecto"],
                           "cambiado": v[e["clave"]] != e["defecto"], "minimo": e["minimo"], "maximo": e["maximo"], "entero": e["entero"], "tipo": e.get("tipo", "numero")}
                          for e in EDITABLES]}
