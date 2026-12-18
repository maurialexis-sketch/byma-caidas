"""
osciladores.py — Williams %R y Ultimate Oscillator de la última rueda de cada activo, con su lectura (sobrecompra, sobreventa o neutral). SOLO información: no cambian ningún filtro
ni la lista de activos que pasan. Períodos, pesos y umbrales en config_osciladores.json (no están escritos en el código).

WILLIAMS %R (Larry Williams), período n (14 de fábrica), sobre máximos, mínimos y cierres ajustados:
  %R = (máximo de n ruedas − cierre) ÷ (máximo de n ruedas − mínimo de n ruedas) × −100        va de 0 (cierre en el máximo) a −100 (cierre en el mínimo)
  Lectura de fábrica: por encima de −20 sobrecompra; por debajo de −80 sobreventa.

ULTIMATE OSCILLATOR (Larry Williams, 1985), períodos 7/14/28 y pesos 4/2/1 de fábrica:
  BP (presión compradora) = cierre − mín(mínimo de hoy, cierre de ayer)        TR (rango verdadero) = máx(máximo de hoy, cierre de ayer) − mín(mínimo de hoy, cierre de ayer)
  promedio(n) = Σ BP ÷ Σ TR de las últimas n ruedas
  UO = 100 × (4 × promedio(7) + 2 × promedio(14) + 1 × promedio(28)) ÷ (4 + 2 + 1)        va de 0 a 100
  Lectura de fábrica: por encima de 70 sobrecompra; por debajo de 30 sobreventa.

REGLA DE DATOS (la misma de indicadores.py): si faltan ruedas para el período (el UO necesita el período más largo + 1, por el cierre de ayer), o el rango es cero, el valor queda
VACÍO (None) y la lectura también: la ficha muestra «sin datos». No se rellena ni se aproxima.
"""
import json, os

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_osciladores.json")
_CACHE = {}
CAMPOS = ("williams_r", "williams_r_lectura", "ultimate_osc", "ultimate_osc_lectura")


def _entero(x, minimo):
    return isinstance(x, int) and not isinstance(x, bool) and x >= minimo


def _numero(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def cargar(ruta=None):
    """La configuración (validada). Sin ruta, la del repositorio (se lee una vez)."""
    ruta = ruta or RUTA
    if ruta not in _CACHE:
        with open(ruta, encoding="utf-8") as f:
            c = json.load(f)
        nombre = os.path.basename(ruta)
        w, u = c.get("williams_r") or {}, c.get("ultimate") or {}
        if not _entero(w.get("periodo"), 2):
            raise ValueError(f"{nombre}: 'williams_r.periodo' tiene que ser un entero >= 2")
        if not (_numero(w.get("sobrecompra")) and _numero(w.get("sobreventa")) and -100 <= w["sobreventa"] < w["sobrecompra"] <= 0):
            raise ValueError(f"{nombre}: en 'williams_r' tiene que ser -100 <= sobreventa < sobrecompra <= 0")
        per, pes = u.get("periodos"), u.get("pesos")
        if not (isinstance(per, list) and per and all(_entero(n, 1) for n in per)):
            raise ValueError(f"{nombre}: 'ultimate.periodos' tiene que ser una lista de enteros >= 1")
        if not (isinstance(pes, list) and len(pes) == len(per) and all(_numero(x) and x > 0 for x in pes)):
            raise ValueError(f"{nombre}: 'ultimate.pesos' tiene que tener un número > 0 por cada período")
        if not (_numero(u.get("sobrecompra")) and _numero(u.get("sobreventa")) and 0 <= u["sobreventa"] < u["sobrecompra"] <= 100):
            raise ValueError(f"{nombre}: en 'ultimate' tiene que ser 0 <= sobreventa < sobrecompra <= 100")
        _CACHE[ruta] = c
    return _CACHE[ruta]


def williams_r(altos, bajos, cierres, n):
    """Williams %R de la última rueda; None si hay menos de n ruedas o si el máximo y el mínimo de las n ruedas son iguales."""
    if n < 1 or len(cierres) < n or len(altos) < n or len(bajos) < n:
        return None
    hh, ll = max(altos[-n:]), min(bajos[-n:])
    if hh - ll <= 0:
        return None
    return (hh - cierres[-1]) / (hh - ll) * -100.0


def ultimate(altos, bajos, cierres, periodos, pesos):
    """Ultimate Oscillator de la última rueda; None si faltan ruedas (el período más largo + 1, por el cierre de ayer) o si algún rango verdadero sumado es cero."""
    largo = max(periodos)
    N = len(cierres)
    if N < largo + 1 or len(altos) < N or len(bajos) < N:
        return None
    bp, tr = [], []
    for t in range(N - largo, N):
        piso = min(bajos[t], cierres[t - 1])
        bp.append(cierres[t] - piso)
        tr.append(max(altos[t], cierres[t - 1]) - piso)
    total = 0.0
    for n, w in zip(periodos, pesos):
        s = sum(tr[-n:])
        if s <= 0:
            return None
        total += w * sum(bp[-n:]) / s
    return 100.0 * total / sum(pesos)


def lectura(valor, sobrecompra, sobreventa):
    """'sobrecompra' (por encima del umbral), 'sobreventa' (por debajo) o 'neutral'; None sin valor."""
    if valor is None:
        return None
    return "sobrecompra" if valor > sobrecompra else "sobreventa" if valor < sobreventa else "neutral"


def calcular(altos, bajos, cierres, cfg=None):
    """Los dos osciladores de la última rueda con su lectura: {'williams_r', 'williams_r_lectura', 'ultimate_osc', 'ultimate_osc_lectura'} (valores redondeados a 2 decimales)."""
    cfg = cfg or cargar()
    w, u = cfg["williams_r"], cfg["ultimate"]
    wr = williams_r(altos, bajos, cierres, w["periodo"])
    uo = ultimate(altos, bajos, cierres, u["periodos"], u["pesos"])
    r = lambda x: None if x is None else round(x, 2)
    return {"williams_r": r(wr), "williams_r_lectura": lectura(wr, w["sobrecompra"], w["sobreventa"]),
            "ultimate_osc": r(uo), "ultimate_osc_lectura": lectura(uo, u["sobrecompra"], u["sobreventa"])}


def de_papel(papel, cfg=None):
    """Los osciladores de la última rueda de un Papel (máximos, mínimos y cierres ajustados)."""
    return calcular(papel.h, papel.l, papel.c, cfg)


def publico(cfg=None):
    """La configuración sin comentarios, para que el informe diga con qué valores se calculó (sin el bloque de la pantalla WILLIAMS, que no es de las fichas)."""
    cfg = cfg or cargar()
    return {k: v for k, v in cfg.items() if not k.startswith("_") and k != "pantalla_williams"}

