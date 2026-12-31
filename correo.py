"""
correo.py — Copia EN CLARO de cada informe (CANDIDATOS, SAN MARINO, SAINT MARINO DÓLAR) por mail, para leerla en el Gmail del dueño.

El repositorio es público y los informes se publican cifrados a propósito. Esta copia va SOLO por mail: nunca se escribe en el repositorio ni se imprime en los logs de Actions
(un fallo se informa con el tipo de error, sin el contenido). Si los secretos no están cargados, no se envía nada y la corrida sigue igual.

Secretos de GitHub (Settings → Secrets and variables → Actions):
    GMAIL_USUARIO     la dirección de Gmail (manda y recibe: el mail va a la misma cuenta)
    GMAIL_CLAVE_APP   una contraseña de aplicación de esa cuenta (16 letras; no es la contraseña de Gmail)

Asunto fijo, para encontrarlo con una búsqueda:  Caídas BYMA | <Sistema> | AAAA-MM-DD   (la fecha es la de la rueda informada; un salteo agrega «| SALTEADO»).
Cuerpo: texto con una fila por papel, columnas separadas por « | ». Adjunto: el informe completo en JSON (lo mismo que se cifra; en WILLIAMS, sin las series de precios de cada papel).
"""
import json, os, smtplib, ssl
from email.message import EmailMessage

SERVIDOR, PUERTO = "smtp.gmail.com", 465
SISTEMAS = {"informe": "Candidatos", "sanmarino": "San Marino", "sanmarinodolar": "Saint Marino Dolar", "williams": "Williams", "bollingerlateral": "Bollinger Lateral"}
BUFFER_STOP = 0.01                       # el mismo de informe.py (stop = soporte − 1% en RUPTURA y REBOTE; en BOLLINGER el stop es la banda inferior)


def asunto(out):
    sistema = SISTEMAS.get(out.get("funcion"), out.get("funcion") or "?")
    fecha = out.get("fecha_datos") or (out.get("generado") or "")[:10] or "sin-fecha"
    return f"Caídas BYMA | {sistema} | {fecha}" + (" | SALTEADO" if out.get("salteado") else "")


def _n(x, dec=2):
    """Número para la tabla: vacío si no hay dato, sin decimales de más."""
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "si" if x else "no"
    if isinstance(x, (int, float)):
        return f"{x:.{dec}f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)
    return str(x)


def _tabla(titulo, columnas, filas, vacio):
    lineas = [f"{titulo} ({len(filas)})"]
    if not filas:
        return lineas + [vacio or "Ninguno.", ""]
    lineas.append(" | ".join(c for c, _ in columnas))
    for f in filas:
        lineas.append(" | ".join(_n(g(f)) for _, g in columnas))
    return lineas + [""]


def stop_candidato(c):
    s = c.get("soporte")
    if s is None:
        return None
    return s if c.get("senal") == "BOLLINGER" else s * (1 - BUFFER_STOP)


def _osc(f):
    """Los dos osciladores de una fila (o {} si el informe es anterior y no los trae)."""
    return f if f and "williams_r" in f else {}


def _cols_osc(datos):
    """Las dos columnas de los osciladores (Williams %R y Ultimate Oscillator, valor y lectura); 'datos' = fila -> dict con los campos de osciladores.py. Vacío -> «sin datos»."""
    def uno(campo, lect):
        def g(f):
            d = datos(f)
            if not d:
                return None
            v = d.get(campo)
            return "sin datos" if v is None else f"{_n(v, 1)} {d.get(lect)}"
        return g
    return [("williams %R", uno("williams_r", "williams_r_lectura")), ("ultimate osc.", uno("ultimate_osc", "ultimate_osc_lectura"))]


def _indicadores_por_ticker(out):
    """{ticker: fila de la tabla de indicadores} del informe de candidatos (para los listados de Bollinger, que no traen los indicadores en la fila)."""
    I = out.get("indicadores") or {}
    cols = I.get("columnas") or []
    return {d.get("ticker"): d for d in (dict(zip(cols, f)) for f in I.get("filas") or [])}


def _cuerpo_candidatos(out):
    col = [("papel", lambda c: c["ticker"]), ("señal", lambda c: c.get("senal")), ("precio (entrada al cierre)", lambda c: c.get("precio")),
           ("soporte", lambda c: c.get("soporte")), ("objetivo (resistencia)", lambda c: c.get("resistencia")), ("stop", stop_candidato),
           ("R/B", lambda c: c.get("rr")), ("recorrido %", lambda c: c.get("recorrido_pct")), ("liquidez prom. 5 ruedas (M$)", lambda c: c.get("monto_millones"))]
    col += _cols_osc(lambda c: _osc(c.get("indicadores"))) + [("empresa", lambda c: c.get("empresa"))]
    lineas = _tabla("CANDIDATOS", col, out.get("candidatos") or [], out.get("mensaje"))
    if out.get("mas_candidatos"):
        lineas.insert(-1, f"(+{out['mas_candidatos']} que cumplen todo y quedaron fuera del tope)")
    lb = out.get("listas_bollinger") or {}
    ind = _indicadores_por_ticker(out)
    colb = [("papel", lambda f: f["ticker"]), ("precio", lambda f: f.get("precio")), ("operable", lambda f: f.get("operable")),
            ("liquidez prom. 5 ruedas (M$)", lambda f: f.get("monto5_millones"))] + _cols_osc(lambda f: _osc(ind.get(f["ticker"]))) + [("empresa", lambda f: f.get("empresa"))]
    lineas += _tabla("BOLLINGER CEDEARs, listado 1 (en caída)", colb, lb.get("lista1") or [], None)
    lineas += _tabla("BOLLINGER CEDEARs, listado 2 (giro confirmado)", colb, lb.get("lista2") or [], None)
    return lineas


def _cuerpo_macd(out):
    usd = out.get("funcion") == "sanmarinodolar"
    monto = "operado última rueda cerrada (miles US$)" if usd else "operado hoy (M$)"
    m = (lambda f: None if f.get("monto_dia_millones") is None else f["monto_dia_millones"] * 1000) if usd else (lambda f: f.get("monto_dia_millones"))
    base = [("papel", lambda f: f["ticker"]), ("precio", lambda f: f.get("precio")), ("histograma % precio", lambda f: f.get("hist_pct"))]
    fin = _cols_osc(_osc) + [("vortex alcista", lambda f: f.get("vortex_alcista")), ("operable", lambda f: f.get("operable")), (monto, m), ("empresa", lambda f: f.get("empresa"))]
    if usd:
        fin.insert(-1, ("línea D", lambda f: f.get("linea_d")))
    l1 = base + [("ruedas con histograma subiendo", lambda f: f.get("dias_subiendo")), ("ruedas estimadas al cruce (último salto)", lambda f: f.get("ruedas_al_cruce")),
                 ("acercamiento prom. % por rueda", lambda f: f.get("vel_prom_pct")), ("ruedas estimadas al cruce (promedio)", lambda f: f.get("ruedas_al_cruce_prom"))] + fin
    l23 = base + [("ruedas desde el cruce", lambda f: f.get("ruedas_desde_cruce"))] + fin
    lineas = _tabla("LISTADO 1, a punto de cruzar", l1, out.get("lista") or [], out.get("mensaje"))
    lineas += _tabla("LISTADO 2, despegó", l23, out.get("lista2") or [], out.get("mensaje2"))
    if "lista3" in out:
        lineas += _tabla("LISTADO 3, en curso", l23, out.get("lista3") or [], out.get("mensaje3"))
    return lineas


def _fecha_dm(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso and len(iso) >= 10 else (iso or "-")


def _limites_williams(out):
    """La primera línea del mail: con qué período y límites se corrió, y si son los de fábrica o los elegidos al correr."""
    c = out.get("criterios") or {}
    cr, fab = c.get("williams_r") or {}, c.get("williams_r_fabrica")
    txt = f"Williams %R de {cr.get('periodo', '-')} ruedas. Sobrecompra arriba de {cr.get('sobrecompra', '-')}, sobreventa debajo de {cr.get('sobreventa', '-')}"
    if c.get("limites") == "elegidos" and fab:
        return txt + (f" (LOS QUE ELEGISTE AL CORRER; los de fábrica son {fab.get('periodo')} ruedas, {fab.get('sobrecompra')} y {fab.get('sobreventa')})."
                      " Las listas y los conteos de abajo usan estos valores.")
    return txt + " (los de fábrica; en la página se pueden cambiar, y «Correr ahora» corre con los que estén cargados ahí)."


def _conteo_williams(x):
    """Las líneas de conteo de un grupo: cuántos se pidieron, cuántos quedaron sin datos (y cuáles), cuántos con un dato viejo, y si la rueda del grupo está atrasada."""
    lineas = []
    if x.get("atrasada"):
        lineas.append(f"ATENCIÓN: esta sección usa la rueda del {_fecha_dm(x.get('fecha'))}, no la del {_fecha_dm(x.get('rueda_esperada'))} que correspondía "
                      + ("(ni Yahoo ni data912 la tenían)" if x.get("moneda") == "ARS" else "(Yahoo todavía no la tenía)")
                      + ". No la compares con las secciones que están en otra rueda.")
    if "pedidos" in x:
        sr, sd = x.get("sin_respuesta") or [], x.get("sin_datos") or []
        lineas.append(f"Analizados: {x.get('con_datos', 0)} de {x['pedidos']} pedidos. Sin datos: {len(sr) + len(sd)} "
                      f"({len(sr)} sin respuesta de Yahoo, {len(sd)} que no tiene ninguna fuente o con menos de 2 ruedas).")
        if sr:
            lineas.append("Sin respuesta de Yahoo: " + ", ".join(sr))
        if sd:
            lineas.append(("Ni Yahoo, ni data912, ni BYMA los tienen" if x.get("moneda") == "ARS" else "Yahoo no los tiene") + " o tienen menos de 2 ruedas: " + ", ".join(sd))
    viejos = x.get("con_dato_viejo")
    if viejos:
        lineas.append(f"Con dato de una rueda anterior (no cotizaron en la del {_fecha_dm(x.get('fecha'))}): {len(viejos)}: " + ", ".join(viejos))
    elif x.get("sin_datos_en_la_fecha"):
        lineas.append(f"Con dato de una rueda anterior: {x['sin_datos_en_la_fecha']}")
    return lineas


def _cuerpo_williams(out):
    """WILLIAMS: por grupo, cuántos papeles entraron y cuáles quedaron afuera, los papeles en sobreventa y en sobrecompra con los valores de la corrida (los neutrales solo se cuentan)
    y el segundo listado, «Doble pico Williams»."""
    lineas = [_limites_williams(out)] + ([_doble_pico_txt(out)] if _doble_pico_txt(out) else []) + [""]
    filas = out.get("filas") or []
    for g, x in (out.get("grupos") or {}).items():
        usd = x.get("moneda") == "USD"
        monto = ("operado última rueda línea D (miles US$)", lambda f: f.get("monto_miles_usd")) if usd else ("operado última rueda (M$)", lambda f: f.get("monto_millones"))
        m5 = [] if usd or not any("monto5_millones" in f for f in filas) else [("prom. 5 ruedas (M$)", lambda f: f.get("monto5_millones"))]
        col = [("papel", lambda f: f["t"]), ("%R hoy", lambda f: f.get("wr")), ("%R ayer", lambda f: f.get("wr_ant")), ("cierre", lambda f: f.get("cierre")),
               ("rueda", lambda f: f.get("f")), monto] + m5 + ([("empresa", lambda f: f.get("nombre"))] if usd else [])
        propias = [f for f in filas if f.get("g") == g]
        lineas.append(f"== {x.get('nombre', g)}: {x.get('con_datos', 0)} papeles, rueda del {x.get('fecha') or '-'}{' (ATRASADA)' if x.get('atrasada') else ''} "
                      f"({x.get('sobreventa', 0)} en sobreventa, {x.get('sobrecompra', 0)} en sobrecompra, {x.get('neutral', 0)} neutrales)")
        lineas += _conteo_williams(x) + [""]
        con_marca = any("operable" in f for f in propias)                # informes anteriores no traen la marca: se listan todos, como antes
        if con_marca:
            lineas.append(_piso_txt(x) + f" Operables: {x.get('operables', sum(1 for f in propias if f.get('operable')))} de {len(propias)}. "
                          "Las listas de abajo muestran solo los operables; los demás van contados al pie de cada una.")
            lineas.append("")
        lineas += _tabla_op("SOBREVENTA", col, sorted([f for f in propias if f.get("lectura") == "sobreventa"], key=lambda f: f["wr"]), con_marca)
        lineas += _tabla_op("SOBRECOMPRA", col, sorted([f for f in propias if f.get("lectura") == "sobrecompra"], key=lambda f: -f["wr"]), con_marca)
        if "doble_pico" in ((out.get("criterios") or {})):                # informes anteriores no traen el segundo listado
            pico = lambda z: (lambda f: _punto_dp(f["doble_pico"][z]))
            col_dp = [("papel", lambda f: f["t"]), ("1er mínimo", pico("min1")), ("rebote", pico("rebote")), ("2do mínimo", pico("min2")), ("cruce", pico("cruce")),
                      ("%R hoy", lambda f: f.get("wr")), monto] + m5 + ([("empresa", lambda f: f.get("nombre"))] if usd else [])
            lineas += _tabla_op("DOBLE PICO WILLIAMS (aviso, no señal de compra)", col_dp,
                                sorted([f for f in propias if f.get("doble_pico")], key=lambda f: (f["doble_pico"]["cruce"][0], f["t"])), con_marca)
    return lineas


NO_OPERABLE = {"debajo_del_piso": "debajo del piso", "sin_dato": "sin dato de monto", "dato_viejo": "no cotizó en la última rueda"}


def _piso_txt(x):
    """«Operable: monto promedio de 5 ruedas de al menos 1.000 M$ (el piso de San Marino).»"""
    p = x.get("piso") or {}
    if not p:
        return "Operable: según el piso de liquidez guardado."
    return f"Operable: {p.get('mide')} de al menos {_n(p.get('piso'))} {p.get('unidad')} (el piso de {p.get('de')})."


def _tabla_op(titulo, columnas, filas, con_marca):
    """WILLIAMS: la tabla con los papeles operables y, al pie, cuántos no lo son y cuáles (no se ocultan del todo: se cuentan y se nombran). Sin la marca (informe anterior), la tabla de siempre."""
    if not con_marca:
        return _tabla(titulo, columnas, filas, None)
    op, no = [f for f in filas if f.get("operable")], [f for f in filas if not f.get("operable")]
    lineas = _tabla(f"{titulo}, operables", columnas, op, "Ninguno operable.")
    if no:
        lineas[-1:] = [f"No operables ({len(no)}): " + ", ".join(f"{f['t']} ({NO_OPERABLE.get(f.get('no_operable'), 'no operable')})" for f in no), ""]
    return lineas


def _punto_dp(x):
    """[ruedas atrás, %R, fecha] → «-96.4 el 15/12»."""
    return f"{_n(x[1], 1)} el {_fecha_dm(x[2])[:5]}" if x[2] else f"{_n(x[1], 1)} (hace {x[0]} ruedas)"


def _doble_pico_txt(out):
    """La línea que dice con qué parámetros se armó el listado «Doble pico Williams»."""
    c = out.get("criterios") or {}
    dp, fab, sv = c.get("doble_pico"), c.get("doble_pico_fabrica"), (c.get("williams_r") or {}).get("sobreventa", "-")
    if not dp:
        return None
    txt = (f"Doble pico Williams: dos mínimos debajo de {sv} separados por {dp['separacion_min']} a {dp['separacion_max']} ruedas, rebote entre ellos que no pasa de "
           f"{dp['techo_rebote']} y sube al menos {dp['rebote_minimo']} puntos, segundo mínimo igual o más alto que el primero (margen {dp['tolerancia']} puntos) "
           f"y cruce de {sv} hacia arriba en las últimas {dp['vigencia']} ruedas.")
    if fab and dp != fab:
        txt += " (LOS QUE ELEGISTE AL CORRER; los de fábrica son " + ", ".join(f"{k} {fab[k]}" for k in fab) + ".)"
    return txt + " Es un aviso para mirar el gráfico, no una señal de compra."


def sin_series(out):
    """El informe sin las series de precios de cada fila (máximos, mínimos y cierres que la página usa para recalcular): el adjunto queda liviano y legible."""
    if out.get("funcion") != "williams" or not out.get("filas"):
        return out
    return {**out, "filas": [{k: v for k, v in f.items() if k not in ("h", "l", "c", "fs")} for f in out["filas"]]}


def _cuerpo_bollinger_lateral(out):
    """BOLLINGER LATERAL: el embudo (cuántos pasaron cada filtro), los que dieron el gatillo con entrada, stop y objetivo, y los que están en zona esperando el gatillo."""
    e, c = out.get("embudo") or {}, out.get("criterios") or {}
    lineas = [f"CEDEARs evaluados: {e.get('evaluados', 0)} (sin historia suficiente: {e.get('sin_historia', 0)}). Laterales: {e.get('lateral', 0)}. En la banda inferior: {e.get('banda', 0)}. "
              f"Con la separación de bandas pedida: {e.get('ancho', 0)}. Con liquidez (>= {_n(c.get('piso_millones'))} M$ prom. 5 ruedas): {e.get('liquidez', 0)}. "
              f"Con gatillo: {e.get('gatillo', 0)} ({e.get('gatillo_operables', 0)} operables).", ""]
    col = [("papel", lambda f: f["ticker"]), ("precio", lambda f: f.get("precio")), ("banda inf.", lambda f: f.get("banda_inf")), ("stop", lambda f: f.get("stop")),
           ("stop %", lambda f: f.get("stop_pct")), ("objetivo (media)", lambda f: f.get("objetivo")), ("objetivo %", lambda f: f.get("objetivo_pct")), ("R/B", lambda f: f.get("rb")),
           ("%R", lambda f: f.get("wr")), ("separación %", lambda f: f.get("ancho_pct")), ("prom. 5 ruedas (M$)", lambda f: f.get("monto5_millones")),
           ("operable", lambda f: f.get("operable")), ("empresa", lambda f: f.get("empresa"))]
    lineas += _tabla("GATILLO DE COMPRA (volvió adentro de la banda y el %R salió de la sobreventa)", col, out.get("gatillo") or [], out.get("mensaje"))
    lineas += _tabla("EN ZONA (lateral en la banda inferior, esperando el gatillo)", col, out.get("zona") or [], out.get("mensaje_zona"))
    if out.get("nota"):
        lineas += [out["nota"], ""]
    return lineas


def cuerpo(out):
    sistema = SISTEMAS.get(out.get("funcion"), out.get("funcion"))
    cab = [f"Caídas BYMA — {sistema} — rueda del {out.get('fecha_datos') or '-'}",
           f"Generado {out.get('generado') or '-'} (corrida {(out.get('contexto') or {}).get('origen') or '-'}).", ""]
    if out.get("salteado"):
        return "\n".join(cab + ["SALTEADO: hoy no hay listas.", f"Motivo: {out.get('motivo')}", ""])
    if out.get("aviso"):
        cab += [out["aviso"], ""]
    fn = out.get("funcion")
    lineas = (_cuerpo_candidatos(out) if fn == "informe" else _cuerpo_williams(out) if fn == "williams" else _cuerpo_bollinger_lateral(out) if fn == "bollingerlateral"
              else _cuerpo_macd(out))
    avisos = out.get("avisos") or []
    if avisos:
        lineas += ["AVISOS"] + [f"- {a}" for a in avisos] + [""]
    lineas += ["El informe completo va adjunto en JSON (es lo mismo que se publica cifrado)."]
    return "\n".join(cab + lineas)


def armar_mensaje(out, usuario):
    msg = EmailMessage()
    msg["Subject"] = asunto(out)
    msg["From"] = usuario
    msg["To"] = usuario
    msg.set_content(cuerpo(out))
    nombre = f"{out.get('funcion') or 'informe'}-{out.get('fecha_datos') or 'sin-fecha'}.json"
    msg.add_attachment(json.dumps(sin_series(out), ensure_ascii=False, indent=1).encode("utf-8"), maintype="application", subtype="json", filename=nombre)
    return msg


def enviar(out, log=print, entorno=None, smtp=None):
    """Manda la copia en claro de 'out'. Devuelve True si salió. Nunca levanta excepción ni escribe el contenido en el log.
    'smtp' (solo pruebas): fábrica que reemplaza a smtplib.SMTP_SSL."""
    entorno = os.environ if entorno is None else entorno
    usuario, clave_app = entorno.get("GMAIL_USUARIO", "").strip(), entorno.get("GMAIL_CLAVE_APP", "").replace(" ", "")
    if not usuario or not clave_app:
        log("Correo: GMAIL_USUARIO / GMAIL_CLAVE_APP no están cargados; no se manda la copia por mail.")
        return False
    try:
        msg = armar_mensaje(out, usuario)
        fabrica = smtp or (lambda: smtplib.SMTP_SSL(SERVIDOR, PUERTO, context=ssl.create_default_context(), timeout=60))
        with fabrica() as s:
            s.login(usuario, clave_app)
            s.send_message(msg)
    except Exception as ex:                                               # el mail es una copia: si falla, el informe ya quedó guardado cifrado
        codigo = getattr(ex, "smtp_code", None)
        print(f"::warning title=Correo::No se pudo mandar la copia por mail ({type(ex).__name__}{f' {codigo}' if codigo else ''}).")
        return False
    log("Correo: copia en claro enviada.")
    return True
