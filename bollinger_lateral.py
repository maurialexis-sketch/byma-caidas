"""
bollinger_lateral.py — Pantalla BOLLINGER LATERAL: CEDEARs en pesos con movimiento LATERAL que están en la banda inferior de Bollinger, y cuáles dieron el GATILLO de compra.
Criterio del dueño (31/12/2026): «activos con movimiento lateral ... en la banda inferior de Bollinger; la de 50 cerca de las velas y por encima de éstas, con la 200 por arriba de la de 50
con pendiente constante (casi 0), además con una separación entre las bandas de Bollinger cercana al 20%». Ninguna cifra está escrita acá: los valores de fábrica están en
config_bollinger_lateral.json y los editables en parametros_bl.py (claves 'bl_*').

Todo sobre el cierre ajustado por splits del CEDEAR en pesos, en la última rueda t (nada del futuro). Filtros, en orden (el embudo cuenta cada uno solo si pasaron los anteriores):
  1. LATERAL: la media de 'media_corta' ruedas (50) casi plana: entre t − 'pendiente_ruedas' y t no cayó más de 'caida_corta_max_pct'% ni subió más de 'subida_corta_max_pct'%;
     la media de 'media_larga' ruedas (200) POR ENCIMA de la de 50 y también plana: en el mismo lapso no se movió más de 'pendiente_larga_max_pct'% (ni para arriba ni para abajo).
  2. EN LA BANDA INFERIOR: en las últimas 'ruedas_banda' ruedas algún mínimo tocó o perforó la banda inferior (mínimo <= banda inferior × (1 + 'toque_pct'%)), y hoy la media de 50
     está POR ENCIMA del cierre a no más de 'dist_corta_max_pct'% («apenas por arriba de las velas»).
  3. ANCHO: separación entre bandas (superior − inferior) / central entre 'ancho_min_pct'% y 'ancho_max_pct'% («cercana al 20%»).
  4. LIQUIDEZ: monto promedio de 5 ruedas >= 'piso_millones' millones de $ (el mismo piso que San Marino). No borra papeles: los que no llegan quedan marcados «solo señal».
GATILLO DE COMPRA (sobre los que pasan 1 a 3): no al tocar la banda, sino cuando el cierre VUELVE ADENTRO y el Williams %R cruza la sobreventa hacia arriba:
  - en las últimas 'vigencia_gatillo' ruedas hubo una rueda con cierre >= su banda inferior después de una rueda con cierre debajo de la suya, y hoy el cierre sigue adentro;
  - en esas mismas ruedas el %R de 'wr_periodo' ruedas pasó de debajo de −'wr_sobreventa' a −'wr_sobreventa' o más, y hoy sigue en −'wr_sobreventa' o más.
NIVELES (brutos, antes de comisiones): stop = banda inferior × (1 − 'stop_pct'%); objetivo = la media central (de 'bb_periodo' ruedas). R/B = recorrido al objetivo / distancia al stop.
Es un filtro para mirar el gráfico, no una recomendación de compra.
"""
import json, os

import bollinger
import osciladores

ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_bollinger_lateral.json")
CLAVES = ("bb_periodo", "bb_desvios", "media_corta", "media_larga", "pendiente_ruedas", "caida_corta_max_pct", "subida_corta_max_pct", "pendiente_larga_max_pct",
          "dist_corta_max_pct", "toque_pct", "ruedas_banda", "ancho_min_pct", "ancho_max_pct", "wr_periodo", "wr_sobreventa", "vigencia_gatillo", "stop_pct", "piso_millones")
ETAPAS = ("lateral", "banda", "ancho", "liquidez")


def cargar(ruta=ARCHIVO):
    """Los valores de fábrica (config_bollinger_lateral.json)."""
    with open(ruta, encoding="utf-8") as f:
        c = json.load(f)
    faltan = [k for k in CLAVES if k not in c]
    if faltan:
        raise ValueError(f"{os.path.basename(ruta)}: faltan {', '.join(faltan)}")
    return {k: c[k] for k in CLAVES}


def de_params(valores):
    """Los parámetros de la lógica a partir de los editables ('bl_<clave>')."""
    return {k: valores["bl_" + k] for k in CLAVES}


def ruedas_minimas(p):
    """Ruedas que necesita un papel para poder evaluarse (la media larga medida 'pendiente_ruedas' atrás, y una rueda más para el gatillo)."""
    return max(p["media_larga"] + p["pendiente_ruedas"], p["bb_periodo"] + p["ruedas_banda"] + 1, p["wr_periodo"] + p["vigencia_gatillo"] + 1)


def _sma(c, n, i):
    return sum(c[i - n + 1:i + 1]) / n if i + 1 >= n else None


def _pct(a, b):
    return (a / b - 1) * 100


def estado(h, l, c, p):
    """Estado de la última rueda de un papel (listas de máximos, mínimos y cierres ajustados, alineadas). None si no tiene ruedas suficientes.
    Devuelve los valores medidos y si pasa cada filtro (sin la liquidez, que es del papel) y el gatillo."""
    N = len(c)
    if N < ruedas_minimas(p) or len(h) != N or len(l) != N:
        return None
    t, k = N - 1, p["pendiente_ruedas"]
    bb = bollinger.bandas(c, p["bb_periodo"], p["bb_desvios"])
    cen, sup, inf = bb["c"], bb["s"], bb["i"]
    if cen[t] is None or not cen[t] > 0:
        return None
    m50, m50a = _sma(c, p["media_corta"], t), _sma(c, p["media_corta"], t - k)
    m200, m200a = _sma(c, p["media_larga"], t), _sma(c, p["media_larga"], t - k)
    cambio50, cambio200 = _pct(m50, m50a), _pct(m200, m200a)
    lateral = -p["caida_corta_max_pct"] <= cambio50 <= p["subida_corta_max_pct"] and m200 > m50 and abs(cambio200) <= p["pendiente_larga_max_pct"]
    toques = [j for j in range(t - p["ruedas_banda"] + 1, t + 1) if inf[j] is not None and l[j] <= inf[j] * (1 + p["toque_pct"] / 100)]
    dist50 = _pct(m50, c[t])
    banda = bool(toques) and 0 < dist50 <= p["dist_corta_max_pct"]
    ancho = (sup[t] - inf[t]) / cen[t] * 100
    ancho_ok = p["ancho_min_pct"] <= ancho <= p["ancho_max_pct"]
    nivel, n, vig = -p["wr_sobreventa"], p["wr_periodo"], p["vigencia_gatillo"]
    wr = {j: osciladores.williams_r(h[:j + 1], l[:j + 1], c[:j + 1], n) for j in range(t - vig, t + 1)}
    vuelta = [j for j in range(t - vig + 1, t + 1) if None not in (inf[j], inf[j - 1]) and c[j - 1] < inf[j - 1] and c[j] >= inf[j]]
    cruce = [j for j in range(t - vig + 1, t + 1) if None not in (wr[j], wr[j - 1]) and wr[j - 1] < nivel <= wr[j]]
    gatillo = bool(vuelta) and bool(cruce) and c[t] >= inf[t] and wr[t] is not None and wr[t] >= nivel
    stop = inf[t] * (1 - p["stop_pct"] / 100)
    obj_pct, stop_pct = _pct(cen[t], c[t]), _pct(stop, c[t])
    return {"precio": c[t], "banda_inf": inf[t], "banda_sup": sup[t], "media_central": cen[t], "media_corta": m50, "media_larga": m200,
            "cambio_corta_pct": cambio50, "cambio_larga_pct": cambio200, "dist_corta_pct": dist50, "ancho_pct": ancho,
            "dist_banda_pct": _pct(c[t], inf[t]), "ruedas_desde_toque": t - toques[-1] if toques else None,
            "wr": wr[t], "wr_ant": wr[t - 1], "ruedas_desde_vuelta": t - vuelta[-1] if vuelta else None, "ruedas_desde_cruce_wr": t - cruce[-1] if cruce else None,
            "stop": stop, "objetivo": cen[t], "objetivo_pct": obj_pct, "stop_pct": stop_pct, "rb": obj_pct / -stop_pct if stop_pct < 0 and obj_pct > 0 else None,
            "pasa": {"lateral": lateral, "banda": banda, "ancho": ancho_ok}, "gatillo": gatillo}


def _fila(pa, e, piso, etiquetar):
    r = lambda x, d=4: None if x is None else round(x, d)
    return {"ticker": pa.ticker, "empresa": etiquetar(pa.ticker) if etiquetar else pa.ticker, "fecha": str(pa.f[-1]),
            **{k: r(v) for k, v in e.items() if k not in ("pasa", "gatillo")}, "gatillo": e["gatillo"],
            "monto5_millones": round(pa.monto5[-1] / 1e6, 1), "operable": pa.monto5[-1] >= piso}


def _por_empresa(filas):
    """Una empresa una vez: se queda la línea más líquida y las otras quedan anotadas en 'otras_lineas' (como en SAN MARINO)."""
    out = {}
    for f in filas:
        previa = out.get(f["empresa"])
        if previa is None or f["monto5_millones"] > previa["monto5_millones"]:
            f["otras_lineas"] = sorted(([previa["ticker"]] + previa.get("otras_lineas", [])) if previa else [])
            out[f["empresa"]] = f
        else:
            previa["otras_lineas"] = sorted(previa.get("otras_lineas", []) + [f["ticker"]])
    return list(out.values())


def listados(papeles, p, etiquetar=None):
    """Los dos listados sobre los CEDEARs ('papeles', bt.Papel): 'gatillo' (pasan los filtros 1 a 3 y dieron el gatillo) y 'zona' (pasan 1 a 3, todavía sin gatillo).
    Cada fila dice si es 'operable' (filtro 4); los operables van primero. Devuelve también el embudo (acumulado) y cuántos dieron gatillo en cada etapa."""
    piso = p["piso_millones"] * 1e6
    embudo = {"evaluados": 0, "sin_historia": 0, **{k: 0 for k in ETAPAS}, "gatillo": 0, "gatillo_operables": 0}
    gat, zona = [], []
    for pa in papeles:
        if pa.tipo != "cedear":
            continue
        e = estado(pa.h, pa.l, pa.c, p)
        if e is None:
            embudo["sin_historia"] += 1
            continue
        embudo["evaluados"] += 1
        if not all(e["pasa"][k] for k in ("lateral", "banda", "ancho")):
            for k in ("lateral", "banda", "ancho"):
                if not e["pasa"][k]:
                    break
                embudo[k] += 1
            continue
        for k in ("lateral", "banda", "ancho"):
            embudo[k] += 1
        f = _fila(pa, e, piso, etiquetar)
        if f["operable"]:
            embudo["liquidez"] += 1
        (gat if e["gatillo"] else zona).append(f)
    gat = sorted(_por_empresa(gat), key=lambda f: (not f["operable"], -(f["rb"] or 0)))
    zona = sorted(_por_empresa(zona), key=lambda f: (not f["operable"], f["dist_banda_pct"]))
    embudo["gatillo"] = len(gat)
    embudo["gatillo_operables"] = sum(f["operable"] for f in gat)
    return {"gatillo": gat, "zona": zona, "embudo": embudo,
            "resumen": {"gatillo": len(gat), "gatillo_operables": embudo["gatillo_operables"], "zona": len(zona), "zona_operables": sum(f["operable"] for f in zona)}}
