"""
calendario.py — Días con rueda en BYMA y en la bolsa de Nueva York, según feriados.json (se edita a mano; ver «_que_es» en el archivo).

  es_habil(d, mercado)           ¿hubo/hay rueda ese día? (lunes a viernes que no figuran como feriado). mercado = "byma" o "nueva_york"
  habil_anterior(d, mercado)     el último día con rueda ANTERIOR a 'd'
  feriado(d, mercado)            el texto del feriado, o None
  rueda_corta(d, mercado)        el texto de la rueda corta (hay rueda, pero corta o con poco movimiento), o None
  aviso_de_vencimiento(hoy)      texto si al calendario le quedan menos de DIAS_AVISO días (hay que cargar el año siguiente), o None

Si feriados.json falta o está mal escrito, las corridas NO fallan: se usa solo lunes a viernes (como antes) y error_de_carga() dice por qué.
No importa ningún otro módulo de la herramienta (lo usan fuente_ny y fuente_respaldo, que no pueden importar conector).
"""
import json, os
from datetime import date, timedelta

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "feriados.json")
MERCADOS = ("byma", "nueva_york")
DIAS_AVISO = 45
_cache = {}
_errores = {}


def _fecha(x):
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def validar(doc):
    """Lanza ValueError si el calendario no tiene la forma esperada (fechas AAAA-MM-DD, textos)."""
    if not isinstance(doc, dict):
        raise ValueError("feriados.json: no es un objeto")
    date.fromisoformat(doc.get("_cubre_hasta", ""))
    for m in MERCADOS:
        bloque = doc.get(m)
        if not isinstance(bloque, dict):
            raise ValueError(f"feriados.json: falta '{m}'")
        for tipo in ("feriados", "ruedas_cortas"):
            for f, texto in (bloque.get(tipo) or {}).items():
                d = date.fromisoformat(f)
                if not isinstance(texto, str) or not texto.strip():
                    raise ValueError(f"feriados.json: {m}.{tipo}.{f} sin texto")
                if d.weekday() >= 5:
                    raise ValueError(f"feriados.json: {m}.{tipo}.{f} cae sábado o domingo (no hace falta cargarlo)")
        if set(bloque.get("feriados") or {}) & set(bloque.get("ruedas_cortas") or {}):
            raise ValueError(f"feriados.json: en '{m}' una fecha figura como feriado y como rueda corta")
    return doc


def cargar(ruta=None):
    """El calendario (cacheado por ruta). Si no se puede leer o validar: calendario vacío (solo lunes a viernes) y error_de_carga() con el motivo."""
    ruta = ruta or RUTA
    if ruta not in _cache:
        try:
            with open(ruta, encoding="utf-8") as f:
                _cache[ruta] = validar(json.load(f))
        except (OSError, ValueError, TypeError) as ex:
            _errores[ruta] = f"{type(ex).__name__}: {ex}"
            _cache[ruta] = {"_cubre_hasta": "1900-01-01", **{m: {"feriados": {}, "ruedas_cortas": {}} for m in MERCADOS}}
    return _cache[ruta]


def error_de_carga(ruta=None):
    """Por qué no se pudo leer el calendario, o None si se leyó bien."""
    cargar(ruta)
    return _errores.get(ruta or RUTA)


def _bloque(mercado, ruta=None):
    if mercado not in MERCADOS:
        raise ValueError(f"mercado desconocido: {mercado}")
    return cargar(ruta)[mercado]


def feriado(d, mercado, ruta=None):
    return (_bloque(mercado, ruta).get("feriados") or {}).get(_fecha(d).isoformat())


def rueda_corta(d, mercado, ruta=None):
    return (_bloque(mercado, ruta).get("ruedas_cortas") or {}).get(_fecha(d).isoformat())


def es_habil(d, mercado, ruta=None):
    d = _fecha(d)
    return d.weekday() < 5 and feriado(d, mercado, ruta) is None


def habil_anterior(d, mercado, ruta=None):
    d = _fecha(d) - timedelta(days=1)
    while not es_habil(d, mercado, ruta):
        d -= timedelta(days=1)
    return d


def aviso_de_vencimiento(hoy, ruta=None):
    error = error_de_carga(ruta)
    if error:
        return f"No se pudo leer feriados.json ({error}): las corridas usan solo lunes a viernes, sin feriados."
    hasta = date.fromisoformat(cargar(ruta)["_cubre_hasta"])
    hoy = _fecha(hoy)
    if hoy > hasta:
        return f"feriados.json cubre hasta el {hasta:%d/%m/%Y}: desde entonces las corridas no conocen los feriados. Hay que cargar el año nuevo."
    if (hasta - hoy).days < DIAS_AVISO:
        return f"feriados.json cubre hasta el {hasta:%d/%m/%Y}: conviene cargar los feriados del año siguiente."
    return None
