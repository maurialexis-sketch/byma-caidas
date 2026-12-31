"""Pruebas de la pestaña BOLLINGER LATERAL (CEDEARs laterales en la banda inferior y gatillo de compra): filtros, gatillo, listados, parámetros, corrida, mail y página:
    python tests_bollinger_lateral.py"""
import ast, json, math, os, re, tempfile, unittest

import backtest as bt
import bollinger
import bollinger_lateral as bl
import correo
import generar_bollinger_lateral as gbl
import osciladores
import parametros_bl as pb
from tests_backtest import barras

AQUI = os.path.dirname(os.path.abspath(__file__))
P = bl.cargar()
CAIDA = [95, 92, 90, 89.5, 92.5, 94]                                 # cae a la banda inferior, la perfora y vuelve adentro con el %R saliendo de la sobreventa


def lateral(A=4.0, final=CAIDA, previo=108.0):
    """Precio que venía más arriba (la media de 200 queda por encima de la de 50) y después oscila alrededor de 100; termina con 'final'."""
    c = [previo] * 150 + [100 + A * math.sin(k / 6.4) for k in range(140, 300)]
    return c[:-len(final)] + list(final) if final else c


def papel(c, v=5e7, ticker="XX", tipo="cedear"):
    return bt.Papel(ticker, tipo, barras(c, v=v))


def estado(c):
    pa = papel(c)
    return bl.estado(pa.h, pa.l, pa.c, P)


class Filtros(unittest.TestCase):
    def test_un_lateral_en_la_banda_inferior_que_vuelve_adentro_da_el_gatillo(self):
        e = estado(lateral())
        self.assertEqual(e["pasa"], {"lateral": True, "banda": True, "ancho": True})
        self.assertTrue(e["gatillo"])
        self.assertGreaterEqual(e["precio"], e["banda_inf"])                       # hoy cerró adentro de la banda
        self.assertGreaterEqual(e["wr"], -P["wr_sobreventa"])                      # y el %R ya salió de la sobreventa
        self.assertGreater(e["media_larga"], e["media_corta"])                       # la de 200 por arriba de la de 50

    def test_los_valores_son_los_de_bollinger_y_williams(self):
        c = lateral()
        pa = papel(c)
        e = bl.estado(pa.h, pa.l, pa.c, P)
        bb = bollinger.bandas(pa.c, P["bb_periodo"], P["bb_desvios"])
        self.assertAlmostEqual(e["banda_inf"], bb["i"][-1]); self.assertAlmostEqual(e["media_central"], bb["c"][-1])
        self.assertAlmostEqual(e["ancho_pct"], (bb["s"][-1] - bb["i"][-1]) / bb["c"][-1] * 100)
        self.assertAlmostEqual(e["wr"], osciladores.williams_r(pa.h, pa.l, pa.c, P["wr_periodo"]))
        m50 = sum(pa.c[-50:]) / 50
        self.assertAlmostEqual(e["media_corta"], m50); self.assertAlmostEqual(e["dist_corta_pct"], (m50 / pa.c[-1] - 1) * 100)

    def test_niveles_stop_debajo_de_la_banda_y_objetivo_la_media(self):
        e = estado(lateral())
        self.assertAlmostEqual(e["stop"], e["banda_inf"] * (1 - P["stop_pct"] / 100))
        self.assertEqual(e["objetivo"], e["media_central"])
        self.assertAlmostEqual(e["objetivo_pct"], (e["objetivo"] / e["precio"] - 1) * 100)
        self.assertAlmostEqual(e["rb"], e["objetivo_pct"] / -e["stop_pct"])

    def test_mientras_sigue_debajo_de_la_banda_no_hay_gatillo(self):
        c = lateral()[:-2]                                                         # termina en 89,5: todavía perforando la banda
        e = estado(c)
        self.assertLess(e["precio"], e["banda_inf"])
        self.assertFalse(e["gatillo"])

    def test_una_tendencia_no_es_lateral(self):
        c = [50 + k * 0.3 for k in range(300)]
        e = estado(c)
        self.assertFalse(e["pasa"]["lateral"]); self.assertFalse(e["gatillo"] and all(e["pasa"].values()))

    def test_sin_la_media_de_200_por_arriba_no_es_lateral(self):
        e = estado(lateral(previo=92.0))                                            # venía de más abajo: la de 200 queda por debajo de la de 50
        self.assertLess(e["media_larga"], e["media_corta"])
        self.assertFalse(e["pasa"]["lateral"])

    def test_bandas_angostas_no_pasan_la_separacion(self):
        e = estado(lateral(A=1.0, final=[99, 98.2, 97.8, 97.6, 98.4, 98.8]))
        self.assertLess(e["ancho_pct"], P["ancho_min_pct"])
        self.assertFalse(e["pasa"]["ancho"])

    def test_lejos_de_la_banda_no_pasa(self):
        e = estado(lateral(final=[]))                                               # sin la caída final: el precio oscila lejos de la banda inferior
        self.assertIsNone(e["ruedas_desde_toque"])
        self.assertFalse(e["pasa"]["banda"]); self.assertFalse(e["gatillo"])

    def test_sin_historia_suficiente_no_se_evalua(self):
        c = lateral()[-(bl.ruedas_minimas(P) - 1):]
        self.assertIsNone(estado(c))

    def test_no_mira_el_futuro(self):
        """El estado de la rueda t es el mismo con o sin las ruedas que vienen después."""
        c = lateral()
        corto = estado(c[:-1])
        largo_pa = papel(c)
        n = len(c) - 1
        otro = bl.estado(largo_pa.h[:n], largo_pa.l[:n], largo_pa.c[:n], P)
        self.assertEqual(corto["precio"], otro["precio"]); self.assertEqual(corto["gatillo"], otro["gatillo"])


class Listados(unittest.TestCase):
    def test_gatillo_zona_embudo_y_liquidez(self):
        papeles = [papel(lateral(), ticker="AAA"), papel(lateral(), v=10, ticker="BBB"), papel(lateral()[:-2], ticker="CCC"),
                   papel([50 + k * 0.3 for k in range(300)], ticker="DDD"), papel(lateral()[-50:], ticker="EEE"), papel(lateral(), ticker="ACC", tipo="accion")]
        r = bl.listados(papeles, P)
        self.assertEqual([f["ticker"] for f in r["gatillo"]], ["AAA", "BBB"])     # el operable primero
        self.assertEqual([f["operable"] for f in r["gatillo"]], [True, False])
        self.assertEqual([f["ticker"] for f in r["zona"]], ["CCC"])
        e = r["embudo"]
        self.assertEqual((e["evaluados"], e["sin_historia"], e["lateral"], e["banda"], e["ancho"], e["liquidez"], e["gatillo"], e["gatillo_operables"]), (4, 1, 3, 3, 3, 2, 2, 1))
        self.assertEqual(r["resumen"], {"gatillo": 2, "gatillo_operables": 1, "zona": 1, "zona_operables": 1})

    def test_una_empresa_una_vez(self):
        papeles = [papel(lateral(), ticker="AAA"), papel(lateral(), v=1e8, ticker="AAAD")]
        r = bl.listados(papeles, P, etiquetar=lambda t: "Empresa A")
        self.assertEqual(len(r["gatillo"]), 1)
        self.assertEqual(r["gatillo"][0]["ticker"], "AAAD"); self.assertEqual(r["gatillo"][0]["otras_lineas"], ["AAA"])

    def test_si_nada_cumple_la_lista_queda_vacia(self):
        r = bl.listados([papel([50 + k * 0.3 for k in range(300)])], P)
        self.assertEqual(r["gatillo"], []); self.assertEqual(r["zona"], [])


class Parametros(unittest.TestCase):
    def test_los_de_fabrica_salen_del_config(self):
        with open(os.path.join(AQUI, "config_bollinger_lateral.json"), encoding="utf-8") as f:
            c = json.load(f)
        self.assertEqual(pb.defectos(), {"bl_" + k: c[k] for k in bl.CLAVES})
        self.assertEqual(pb.validar(pb.defectos()), pb.defectos())

    def test_los_de_fabrica_son_los_pedidos(self):
        d = pb.defectos()
        self.assertEqual((d["bl_bb_periodo"], d["bl_bb_desvios"], d["bl_media_corta"], d["bl_media_larga"]), (20, 2, 50, 200))
        self.assertLessEqual(d["bl_ancho_min_pct"], 20); self.assertGreaterEqual(d["bl_ancho_max_pct"], 20)       # «cercana al 20%»
        self.assertEqual(d["bl_wr_sobreventa"], 80); self.assertEqual(d["bl_piso_millones"], 1000)
        self.assertTrue(2 <= d["bl_stop_pct"] <= 3)                                                              # «2 a 3% debajo de la banda»

    def test_rango_y_reglas_cruzadas(self):
        d = pb.defectos()
        with self.assertRaises(pb.ErrorParametro):
            pb.validar({**d, "bl_media_corta": 200})
        with self.assertRaises(pb.ErrorParametro):
            pb.validar({**d, "bl_ancho_min_pct": 30})
        with self.assertRaises(pb.ErrorParametro):
            pb.validar({**d, "bl_ruedas_banda": 2, "bl_vigencia_gatillo": 2})
        with self.assertRaises(pb.ErrorParametro):
            pb.validar({**d, "bl_stop_pct": 50})
        with self.assertRaises(pb.ErrorParametro):
            pb.leer("bl_wr_sobreventa", "-80")

    def test_texto_del_workflow(self):
        self.assertEqual(pb.leer_texto(""), {})
        self.assertEqual(pb.leer_texto("ancho_min_pct=18; bl_stop_pct=2,8 ;"), {"bl_ancho_min_pct": "18", "bl_stop_pct": "2,8"})
        v, cambios = pb.combinar(pb.defectos(), pb.leer_texto("stop_pct=2,8"))
        self.assertEqual(v["bl_stop_pct"], 2.8); self.assertEqual(cambios, {"bl_stop_pct": (pb.defectos()["bl_stop_pct"], 2.8)})
        with self.assertRaises(pb.ErrorParametro):
            pb.leer_texto("cualquiera=3")
        with self.assertRaises(pb.ErrorParametro):
            pb.leer_texto("stop_pct 3")

    def test_guardar_y_cargar(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "p.json")
            self.assertEqual(pb.cargar(ruta), pb.defectos())
            v = {**pb.defectos(), "bl_ancho_min_pct": 17.5}
            pb.guardar(v, ruta)
            self.assertEqual(pb.cargar(ruta)["bl_ancho_min_pct"], 17.5)
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump({"bl_media_corta": 300}, f)
            with self.assertRaises(pb.ErrorParametro):
                pb.cargar(ruta)

    def test_la_logica_usa_lo_editado(self):
        v = {**pb.defectos(), "bl_stop_pct": 3.0}
        e = bl.estado(*(lambda pa: (pa.h, pa.l, pa.c))(papel(lateral())), bl.de_params(v))
        self.assertAlmostEqual(e["stop"], e["banda_inf"] * 0.97)


class Corrida(unittest.TestCase):
    def test_la_contrasena_se_asigna_una_vez(self):
        with open(os.path.join(AQUI, "generar_bollinger_lateral.py"), encoding="utf-8") as f:
            arbol = ast.parse(f.read())
        asignadas = {}
        for n in ast.walk(arbol):
            for x in (n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, (ast.For, ast.AugAssign, ast.AnnAssign)) else []):
                for y in ast.walk(x):
                    if isinstance(y, ast.Name):
                        asignadas.setdefault(y.id, []).append(getattr(n, "lineno", 0))
        self.assertEqual(len(asignadas.get("contrasena", [])), 1, asignadas.get("contrasena"))
        self.assertNotIn("clave", asignadas)

    def test_el_informe_y_el_mail(self):
        class Rel:
            fuente = "prueba"
            def ahora(self):
                from datetime import datetime
                return datetime(2026, 12, 30, 18, 40, tzinfo=bt.AR)
        res = bl.listados([papel(lateral(), ticker="AAA"), papel(lateral()[:-2], ticker="CCC")], P)
        out = gbl.armar(res, "2026-12-30", {"especies": 2, "con_datos": 2, "sin_respuesta": [], "sin_cotizacion_en_la_fecha": 0}, Rel(), [], {}, pb.defectos(), "manual", [])
        self.assertEqual(out["funcion"], "bollingerlateral")
        json.dumps(out)
        self.assertEqual([f["ticker"] for f in out["gatillo"]], ["AAA"]); self.assertIsNone(out["mensaje"])
        self.assertEqual(correo.asunto(out), "Caídas BYMA | Bollinger Lateral | 2026-12-30")
        texto = correo.cuerpo(out)
        self.assertIn("GATILLO DE COMPRA", texto); self.assertIn("EN ZONA", texto); self.assertIn("AAA", texto); self.assertIn("CCC", texto)
        self.assertIn("Con gatillo: 1", texto)

    def test_salteado(self):
        class Rel:
            fuente = "prueba"
            def ahora(self):
                from datetime import datetime
                return datetime(2026, 12, 31, 18, 40, tzinfo=bt.AR)
        out = gbl.armar_salteado("hoy no hubo rueda", Rel(), pb.defectos())
        self.assertTrue(out["salteado"]); self.assertEqual(out["funcion"], "bollingerlateral")
        self.assertIn("SALTEADO", correo.asunto(out))


class Pagina(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(AQUI, "docs", "index.html"), encoding="utf-8") as f:
            self.html = f.read()
        with open(os.path.join(AQUI, ".github", "workflows", "bollingerlateral.yml"), encoding="utf-8") as f:
            self.wf = f.read()

    def pdef(self):
        i = self.html.index("var PDEF_BL=") + len("var PDEF_BL=")
        return json.loads(self.html[i:self.html.index("];", i) + 1])

    def test_los_editables_de_la_pagina_son_los_de_parametros_bl_py(self):
        self.assertEqual([(p["k"], p["def"], p["min"], p["max"], p["ent"]) for p in self.pdef()],
                         [(e["clave"], e["defecto"], e["minimo"], e["maximo"], e["entero"]) for e in pb.EDITABLES])

    def test_el_workflow_tiene_una_sola_entrada_y_corre_a_las_18_40(self):
        entradas = re.findall(r"(?m)^      (\w+):\s*\n\s+description", self.wf)
        self.assertEqual(entradas, ["valores"])
        self.assertIn("inputsBL", self.html); self.assertIn("valores:", self.html)
        self.assertIn("cron: '40 21 * * 1-5'", self.wf)
        self.assertIn("CLAVE_ACCESO", self.wf); self.assertIn("generar_bollinger_lateral.py", self.wf); self.assertIn("publicar_cambios.sh", self.wf)

    def test_el_repaso_de_madrugada_la_incluye(self):
        with open(os.path.join(AQUI, ".github", "workflows", "madrugada.yml"), encoding="utf-8") as f:
            self.assertIn("generar_bollinger_lateral.py --programado --repaso", f.read())

    def test_el_guardado_incluye_sus_parametros(self):
        with open(os.path.join(AQUI, "publicar_cambios.sh"), encoding="utf-8") as f:
            self.assertIn("parametros_bl.json", f.read())

    def test_la_pestana_existe(self):
        self.assertIn('data-fn="bollingerlateral"', self.html); self.assertIn("function pintarBollingerLateral", self.html)
        self.assertIn('id="params-bl"', self.html); self.assertIn('fn==="bollingerlateral"?pintarBollingerLateral', self.html)


if __name__ == "__main__":
    unittest.main()
