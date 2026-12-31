"""
generar_bollinger_lateral.py — Informe de la pestaña BOLLINGER LATERAL: CEDEARs en pesos con movimiento lateral que están en la banda inferior de Bollinger (listado «en zona») y los que
además dieron el gatillo de compra (el cierre volvió adentro de la banda y el Williams %R cruzó la sobreventa hacia arriba). bollinger_lateral.py explica las reglas.
Baja el mismo universo de BYMA que SAN MARINO y publica el resultado CIFRADO en docs/data (funcion = «bollingerlateral»). No es un backtest ni una recomendación.
Funciona igual que SAN MARINO: parámetros editables que quedan guardados (parametros_bl.json), corrida a demanda y programada, y si hoy no hubo rueda lo saltea y avisa.

    python generar_bollinger_lateral.py                          CLAVE_ACCESO en el entorno (en GitHub: un "secret")
    python generar_bollinger_lateral.py --programado             corrida automática: si hoy no hubo rueda o faltan datos, saltea y avisa (no falla)
    python generar_bollinger_lateral.py --programado --repaso    pasada de madrugada: publica la rueda anterior SOLO si todavía no tiene lista
    python generar_bollinger_lateral.py --valores "ancho_min_pct=18;stop_pct=3"   cambia parámetros (quedan guardados en parametros_bl.json)
    python generar_bollinger_lateral.py --cache c.json           guarda/usa el histórico bajado (desarrollo local)
    python generar_bollinger_lateral.py --solo-claro r.json      escribe el resultado SIN cifrar y no publica (desarrollo local; no subirlo al repositorio)
"""
import argparse, json, os, sys
from datetime import date, timedelta

import requests

import backtest as bt
import bollinger_lateral as bl
import conector, correo, generar, generar_backtest as gb, generar_informe as gi, indices, parametros_bl as pb, reloj, sectores

FUNCION = "bollingerlateral"
AVISO = "Filtro objetivo para decidir mirando el gráfico. No es una recomendación de compra."
NOTA = ("Todo se calcula sobre el precio del CEDEAR en pesos: mezcla el movimiento del activo con el del dólar. Objetivo y stop son brutos, antes de comisiones. "
        "El gatillo no es al tocar la banda: es cuando el cierre vuelve adentro y el Williams %R sale de la sobreventa.")


def anotar(texto, nivel="warning"):
    """Aviso visible en la corrida de GitHub Actions (anotación y resumen) sin hacerla fallar."""
    print(f"::{nivel} title=Bollinger lateral::{texto}")
    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen:
        with open(resumen, "a", encoding="utf-8") as f:
            f.write(f"### Bollinger lateral\n\n{texto}\n")


def armar_salteado(motivo, rel, valores, ref=None, datos=None):
    """Registro (cifrado como cualquier informe) que avisa en la página que ese día no se generó informe, y por qué."""
    ahora = rel.ahora().isoformat(timespec="seconds")
    return {"funcion": FUNCION, "salteado": True, "motivo": motivo, "generado": ahora, "fecha_datos": str(ref) if ref else None,
            "parametros": pb.descripcion(valores), "datos": datos or {},
            "contexto": {"hora_mercado": ahora, "fuente_hora": rel.fuente, "origen": "programada", "advertencias": []}}


def armar(res, fecha_datos, universo, rel, avisos, datos, valores, origen, cambios):
    """Diccionario del informe a partir del resultado de bollinger_lateral.listados."""
    p = bl.de_params(valores)
    return {"funcion": FUNCION, "generado": rel.ahora().isoformat(timespec="seconds"), "fecha_datos": str(fecha_datos), "aviso": AVISO, "nota": NOTA,
            "universo": {**universo, "evaluados": res["embudo"]["evaluados"]}, "embudo": res["embudo"], "resumen": res["resumen"], "piso_millones": p["piso_millones"],
            "gatillo": res["gatillo"], "zona": res["zona"],
            "mensaje": None if res["gatillo"] else "Hoy ningún CEDEAR lateral dio el gatillo de compra en la banda inferior",
            "mensaje_zona": None if res["zona"] else "Hoy ningún CEDEAR lateral está en la banda inferior esperando el gatillo",
            "avisos": avisos, "datos": datos, "parametros": {**pb.descripcion(valores), "cambios": cambios},
            "criterios": {**p, "ruedas_minimas": bl.ruedas_minimas(p)},
            "contexto": {"hora_mercado": rel.ahora().isoformat(timespec="seconds"), "fuente_hora": rel.fuente, "origen": origen, "advertencias": []}}


def main():
    ap = argparse.ArgumentParser(description="Informe BOLLINGER LATERAL (CEDEARs laterales en la banda inferior), cifrado y publicado en docs/data")
    ap.add_argument("--cache", help="archivo JSON para guardar/leer el histórico (desarrollo local)")
    ap.add_argument("--solo-claro", metavar="ARCHIVO", help="escribe el resultado sin cifrar y no publica (desarrollo local)")
    ap.add_argument("--hoy", metavar="AAAA-MM-DD", help="solo desarrollo: fija la fecha de corte (se descartan las velas desde ese día)")
    ap.add_argument("--programado", action="store_true", help="corrida automática: si hoy no hubo rueda o faltan datos, la saltea y lo avisa (no falla)")
    ap.add_argument("--repaso", action="store_true", help="con --programado: pasada de madrugada; publica la rueda anterior solo si todavía no tiene lista, si no, no hace nada")
    ap.add_argument("--parametros", default=pb.ARCHIVO, help="archivo donde quedan guardados los parámetros editables")
    ap.add_argument("--valores", default="", help="parámetros a cambiar, «clave=valor;clave=valor» (vacío = los guardados)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    contrasena = os.environ.get("CLAVE_ACCESO", "")           # (la contraseña de cifrado: no reasignar este nombre en ningún bucle)
    if not a.solo_claro and len(contrasena) < generar.MIN_CLAVE:
        sys.exit(f"Falta CLAVE_ACCESO (mínimo {generar.MIN_CLAVE} caracteres). Sin clave no se publica nada.")

    try:
        guardados = pb.cargar(a.parametros)
        valores, cambios = pb.combinar(guardados, pb.leer_texto(a.valores))
        pb.validar(valores)
    except pb.ErrorParametro as ex:
        sys.exit(f"Parámetros inválidos, no se generó nada: {ex}")
    params = bl.de_params(valores)
    textos_cambios = [f"{pb.POR_CLAVE[c]['nombre']}: {v0:g} → {v1:g}" for c, (v0, v1) in cambios.items()]
    gb.log("Parámetros: " + ", ".join(f"{c}={v:g}" for c, v in valores.items()) + (" (cambiados en esta corrida: " + "; ".join(textos_cambios) + ")" if cambios else " (los guardados)"))
    origen = "programada" if a.programado else "manual"
    repaso = a.programado and a.repaso

    def publicar_salteo(motivo, rel, ref=None, datos=None):
        if repaso:                                                    # la pasada de madrugada nunca publica salteos: si no puede, no hace nada
            gb.log("Segunda pasada: " + motivo + " No se publica nada en la segunda pasada.")
            return
        out = armar_salteado(motivo, rel, guardados, ref, datos)      # un salteo no aplica ni guarda lo que se pidió en esta corrida
        anotar("SALTEADO: " + motivo)
        if a.solo_claro:
            with open(a.solo_claro, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
        else:
            gb.log("Guardado cifrado (aviso de informe salteado): docs/data/" + generar.guardar(FUNCION, out, generar.derivar(contrasena, generar.cargar_meta()), etiqueta="SALTEADO"))
            correo.enviar(out, gb.log)

    rel = reloj.Reloj()
    conector.RELOJ = rel.epoch
    try:
        rel.sincronizar()
    except reloj.RelojError as ex:
        if not a.programado:
            raise
        rel = gi.RelojServidor()
        conector.RELOJ = lambda: rel.ahora().timestamp()
        gb.log(f"AVISO: {ex}; se usa el reloj del servidor.")
    corte = date.fromisoformat(a.hoy) if a.hoy else gi.corte_de_datos(rel.ahora())
    gb.log(f"Hora de mercado: {rel.ahora().isoformat(timespec='seconds')} — {rel.fuente}. Se usan velas anteriores al {corte}.")
    if a.programado and not a.solo_claro:                             # la de la tarde y la de madrugada: una rueda que ya tiene lista no se vuelve a publicar ni a mandar
        esperada = gi.rueda_esperada(rel.ahora())
        if gi.rueda_ya_publicada(esperada, generar.derivar(contrasena, generar.cargar_meta()), funcion=FUNCION):
            gb.log(f"{'Segunda pasada' if repaso else 'Corrida programada'}: la rueda del {esperada:%d/%m/%Y} ya tiene lista. No se hace nada.")
            return

    try:
        especies = conector.universo()
        if not especies and a.programado:
            raise RuntimeError("BYMA devolvió un universo vacío")
    except (requests.RequestException, RuntimeError, ValueError) as ex:
        if not a.programado:
            raise
        return publicar_salteo(f"No se pudo obtener el universo de papeles de BYMA ({type(ex).__name__}): {ex}", rel)
    especies = {t: tipo for t, tipo in especies.items() if tipo == "cedear"}   # la pantalla es solo de CEDEARs: no se bajan las acciones
    gb.log(f"Universo: {len(especies)} CEDEARs en pesos.")
    barras, fallidos = gb.bajar_historico(especies, a.cache)
    ahora = rel.ahora()
    avisos, datos = [], {}
    avisos += gi.avisos_de_fuente(datos)
    if repaso:
        avisos += gi.aviso_de_repaso(ahora)
    elif a.programado:
        avisos += gi.aviso_de_atraso(ahora)
    if not a.hoy and gi.sesion_cerrada(ahora) and conector.FUENTE != "respaldo":   # con la fuente de respaldo no hay panel de BYMA con qué armar la vela de hoy
        try:
            barras, datos["vela_de_hoy"] = gi.completar_con_panel(barras, gi.filas_panel(), ahora.date())
        except (requests.RequestException, RuntimeError, ValueError) as ex:
            if not a.programado:
                raise
            datos["vela_de_hoy"] = {"revisados": 0, "coherentes": 0, "agregadas": 0, "usada": False, "motivo": f"el panel de BYMA no respondió ({type(ex).__name__})"}
            avisos.append("El panel de BYMA no respondió: no se pudo completar la vela de hoy.")
        aviso = gi.aviso_vela_de_hoy(datos["vela_de_hoy"])
        if aviso:
            avisos.append(aviso)
    papeles = [bt.Papel(t, especies.get(t, "cedear"), b, corte) for t, b in barras.items()]
    papeles = [p for p in papeles if p.f]
    ref = gi.fecha_de_referencia(papeles)
    if ref is None:
        if a.programado:
            return publicar_salteo("BYMA no devolvió datos de precios: no se puede generar el informe.", rel, None, datos)
        sys.exit("No hay datos para evaluar.")
    sin_fecha = [p.ticker for p in papeles if p.f[-1] != ref]
    papeles = [bt.Papel(p.ticker, p.tipo, barras[p.ticker], ref + timedelta(days=1)) for p in papeles if p.f[-1] == ref]   # todos, en la misma fecha
    datos["fecha_referencia"] = str(ref)
    datos["sin_cotizacion_en_la_fecha"] = len(sin_fecha)
    vol = gi.volumen_relativo(papeles, params["piso_millones"] * 1e6)
    datos["volumen_relativo_ultima_rueda"] = None if vol is None else round(vol, 2)
    if a.programado:
        motivo = gi.motivo_de_salteo(ahora, ref, len(especies), len(papeles) + len(sin_fecha), vol)
        if motivo:
            return publicar_salteo(motivo, rel, ref, datos)
    elif gi.sesion_cerrada(ahora) and ref < ahora.date() and not a.hoy:
        avisos.append(f"Los datos llegan hasta la rueda del {ref:%d/%m/%Y}. Si hoy hubo rueda, BYMA todavía no la publicó y el informe se refiere a la rueda anterior.")
    avisos += gi.avisos_de_rueda(ref, vol, a.programado)
    assert not any(indices.es_indice(p.ticker) for p in papeles), "un índice no puede ser un papel operable"

    datos_sectores = sectores.cargar()
    etiquetar = lambda t: sectores.etiquetar(t, "cedear", datos_sectores)["subyacente"]
    res = bl.listados(papeles, params, etiquetar)
    for f in res["gatillo"] + res["zona"]:
        et = sectores.etiquetar(f["ticker"], "cedear", datos_sectores)
        f["grupo"], f["sector"], f["subsector"] = et["grupo"], et["sector"], et["subsector"]
    universo = {"especies": len(especies), "con_datos": len(papeles), "sin_respuesta": fallidos, "sin_cotizacion_en_la_fecha": len(sin_fecha)}
    e = res["embudo"]
    gb.log(f"Bollinger lateral (CEDEARs, datos al {ref}): {e['evaluados']} evaluados, {e['lateral']} laterales, {e['banda']} en la banda inferior, {e['ancho']} con la separación pedida, "
           f"{e['liquidez']} con liquidez; {e['gatillo']} con gatillo ({e['gatillo_operables']} operables).")
    out = armar(res, ref, universo, rel, avisos, datos, valores, origen, textos_cambios)

    if a.solo_claro:
        with open(a.solo_claro, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        gb.log(f"Resultado SIN cifrar escrito en {a.solo_claro} (no subir a ningún repositorio).")
    else:
        archivo = generar.guardar(FUNCION, out, generar.derivar(contrasena, generar.cargar_meta()))
        gb.log(f"Guardado cifrado: docs/data/{archivo}")
        correo.enviar(out, gb.log)                                    # copia en claro SOLO por mail (ver correo.py); nunca al repositorio ni al log
        if cambios or not os.path.exists(a.parametros):
            pb.guardar(valores, a.parametros)
            gb.log(f"Parámetros guardados para la próxima corrida en {os.path.basename(a.parametros)}.")
    print(f"BOLLINGER LATERAL datos al {ref}: {e['evaluados']} CEDEARs evaluados → {e['gatillo']} con gatillo, {res['resumen']['zona']} en zona"
          + ("" if out["gatillo"] else f". {out['mensaje']}"))


if __name__ == "__main__":
    main()
