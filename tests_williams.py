"""Pruebas de WILLIAMS (%R de todas las acciones y CEDEARs con precios de Yahoo; generador, mail, workflow y página):  python tests_williams.py"""
import json, math, os, re, shutil, subprocess, sys, tempfile, unittest
from datetime import date, datetime, timedelta
from unittest import mock

import backtest as bt
import correo
import generar_williams as gw
import osciladores
from tests_backtest import barras
from tests_macd import RelojFalso

AQUI = os.path.dirname(os.path.abspath(__file__))
AR = bt.AR


def leer(*ruta):
    with open(os.path.join(AQUI, *ruta), encoding="utf-8") as f:
        return f.read()


def onda(n, base=100.0, amp=0.08, fase=0.0):
    return [base * (1 + amp * math.sin(k / 3.0 + fase)) for k in range(n)]


def velas_hasta(cierres, fin):
    return barras(cierres, inicio=fin - timedelta(days=len(cierres) - 1))


CP = gw.config_pantalla()


class Configuracion(unittest.TestCase):
    def test_los_de_fabrica_son_los_de_las_fichas(self):
        w = osciladores.cargar()["williams_r"]
        self.assertEqual((CP["periodo"], CP["sobrecompra"], CP["sobreventa"]), (w["periodo"], w["sobrecompra"], w["sobreventa"]))
        self.assertEqual((CP["periodo"], CP["sobrecompra"], CP["sobreventa"]), (14, -20, -80))
        self.assertEqual(CP["periodo_max"], CP["ruedas"] - CP["historia"])
        self.assertGreaterEqual(CP["periodo_max"], CP["periodo"])

    def test_config_invalida(self):
        cfg = json.loads(leer("config_osciladores.json"))
        cfg["pantalla_williams"] = {"ruedas": 10, "historia": 5}          # período de fábrica 14 no entra
        with self.assertRaises(ValueError):
            gw.config_pantalla(cfg)
        cfg["pantalla_williams"] = {"ruedas": 3, "historia": 2}
        with self.assertRaises(ValueError):
            gw.config_pantalla(cfg)


class Fila(unittest.TestCase):
    def papel(self, n=60, fase=0.0):
        return bt.Papel("XYZ", "accion", velas_hasta(onda(n, fase=fase), date(2025, 3, 7)))

    def test_el_wr_es_el_de_las_fichas_hoy_y_ayer(self):
        p = self.papel()
        f = gw.fila(p, "accion", CP)
        hoy = osciladores.williams_r(p.h, p.l, p.c, 14)
        ayer = osciladores.williams_r(p.h[:-1], p.l[:-1], p.c[:-1], 14)
        self.assertAlmostEqual(f["wr"], round(hoy, 2))
        self.assertAlmostEqual(f["wr_ant"], round(ayer, 2))
        self.assertEqual(f["lectura"], osciladores.lectura(hoy, -20, -80))
        self.assertEqual(f["f"], "2025-03-07")

    def test_las_series_alcanzan_para_recalcular(self):
        p = self.papel()
        f = gw.fila(p, "accion", CP)
        self.assertEqual(len(f["h"]), CP["ruedas"]); self.assertEqual(len(f["l"]), CP["ruedas"]); self.assertEqual(len(f["c"]), CP["historia"] + 1)
        for n in (2, 9, 14, CP["periodo_max"]):                         # con las series redondeadas, el %R da lo mismo que con todo el histórico
            for atras in range(CP["historia"] + 1):
                completo = gw.williams_en(p.h, p.l, p.c, n, atras)
                corto = gw.williams_en(f["h"], f["l"], f["c"], n, atras)
                self.assertAlmostEqual(completo, corto, delta=0.02 if n >= 9 else 0.05, msg=(n, atras))   # con 2 ruedas el rango es chico y el redondeo pesa más

    def test_papel_corto(self):
        p = bt.Papel("XYZ", "accion", velas_hasta(onda(8), date(2025, 3, 7)))
        f = gw.fila(p, "accion", CP)
        self.assertIsNone(f["wr"]); self.assertIsNone(f["lectura"])
        self.assertIsNone(gw.fila(bt.Papel("X", "accion", velas_hasta([100.0], date(2025, 3, 7))), "accion", CP))

    def test_sig(self):
        self.assertEqual(gw.sig(123456.78), 123457); self.assertEqual(gw.sig(0.01234567), 0.0123457); self.assertIsNone(gw.sig(None))

    def test_cambio(self):
        self.assertEqual(gw.cambio(-70, -85, -20, -80), "sale_sobreventa")
        self.assertEqual(gw.cambio(-85, -70, -20, -80), "entra_sobreventa")
        self.assertEqual(gw.cambio(-30, -10, -20, -80), "sale_sobrecompra")
        self.assertEqual(gw.cambio(-10, -30, -20, -80), "entra_sobrecompra")
        self.assertIsNone(gw.cambio(-50, -60, -20, -80)); self.assertIsNone(gw.cambio(None, -60, -20, -80))
        self.assertEqual(gw.cambio(-80, -85, -20, -80), "sale_sobreventa")   # justo en el límite = neutral (como osciladores.lectura)


class Corrida(unittest.TestCase):
    """De punta a punta con datos falsos: lista de BYMA, Yahoo .BA y Nueva York simulados."""
    def correr(self, ahora, args, fin_ar, fin_ny, yahoo_falla=(), fin_912=None, desde_912=None, sin_yahoo=(), en_912=None, fin_byma=None, byma_falla=False):
        self.d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.d)
        salida = os.path.join(self.d, "r.json")
        especies = {"GGAL": "accion", "YPFD": "accion", "AAPL": "cedear", "KO": "cedear"}
        items = [{"yahoo": "MSFT", "simbolos": ["MSFTD"], "nombre": "Microsoft"}, {"yahoo": "NVDA", "simbolos": ["NVDAD"], "nombre": "Nvidia"}]

        def yahoo(t, dias):
            if t in yahoo_falla:
                raise gw.fr.requests.ConnectionError("x")
            if t in sin_yahoo:                                               # Yahoo no tiene el papel (el 30/12/2026: META, VIST, AVGO, XLK...)
                return []
            k = sorted(especies).index(t)
            return [{"date": str(datetime.fromtimestamp(b["t"], AR).date()), **{c: b[c] for c in "ohlcv"}} for b in velas_hasta(onda(60, fase=k), fin_ar)]

        def d912(t, tipo):                                                   # data912 con la misma serie que Yahoo, pero hasta 'fin_912' (None = no tiene el papel)
            self.pedidos_912.append((t, tipo))
            if fin_912 is None or (en_912 is not None and t not in en_912):
                return []
            k = sorted(especies).index(t)
            filas = [{"date": str(datetime.fromtimestamp(b["t"], AR).date()), **{c: b[c] for c in "ohlcv"}}
                     for b in velas_hasta(onda(60 + (fin_912 - fin_ar).days, fase=k), fin_912)]
            return [f for f in filas if desde_912 is None or f["date"] >= desde_912.isoformat()]
        def byma(t, dias=95):                                                # histórico de BYMA (conector.get_daily_ohlc), hasta 'fin_byma' (None = no lo tiene)
            self.pedidos_byma.append(t)
            if byma_falla:
                raise gw.fr.requests.ConnectionError("BYMA")
            if fin_byma is None:
                return []
            return velas_hasta(onda(60, fase=sorted(especies).index(t)), fin_byma)
        self.pedidos_912, self.pedidos_byma = [], []
        patches = [mock.patch.object(gw.reloj, "Reloj", lambda: RelojFalso(ahora)), mock.patch.object(gw.conector, "universo", lambda: dict(especies)),
                   mock.patch.object(gw.fr, "_yahoo", yahoo), mock.patch.object(gw.fr, "historico_data912", d912), mock.patch.object(gw.conector, "get_daily_ohlc", byma),
                   mock.patch.object(gw.ny, "universo", lambda ruta=None: items),
                   mock.patch.object(gw.ny, "get_daily_ohlc", lambda t, d=400, c=None: velas_hasta(onda(60, fase=3 if t == "MSFT" else 5), fin_ny)),
                   mock.patch.object(gw.ny, "liquidez_cedears", lambda it: {"MSFT": {"monto_dia": 45000.0, "volumen_dia": 10, "linea": "MSFTD"}}),
                   mock.patch.object(gw, "anotar", lambda t, n="warning": None), mock.patch.object(gw.correo, "enviar", lambda out, log=print: False),
                   mock.patch.object(sys, "argv", ["generar_williams.py", "--solo-claro", salida] + args)]
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        gw.main()
        if not os.path.exists(salida):
            return None
        with open(salida, encoding="utf-8") as f:
            return json.load(f)

    def test_informe_completo(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)                    # viernes 20:00 AR = 18:00 en Nueva York: las dos ruedas cerradas
        r = self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7))
        self.assertEqual(r["funcion"], "williams")
        self.assertEqual({f["t"] for f in r["filas"]}, {"GGAL", "YPFD", "AAPL", "KO", "MSFT", "NVDA"})
        self.assertEqual(r["grupos"]["accion"]["con_datos"], 2); self.assertEqual(r["grupos"]["cedear"]["con_datos"], 2); self.assertEqual(r["grupos"]["cedear_ny"]["con_datos"], 2)
        msft = next(f for f in r["filas"] if f["t"] == "MSFT")
        self.assertEqual(msft["monto_miles_usd"], 45.0); self.assertEqual(msft["nombre"], "Microsoft"); self.assertEqual(msft["lineas_d"], ["MSFTD"])
        nvda = next(f for f in r["filas"] if f["t"] == "NVDA")
        self.assertTrue(msft["operable"]); self.assertNotIn("no_operable", msft)                  # US$ 45 mil en la última rueda cerrada >= el piso de Saint Marino Dólar
        self.assertFalse(nvda["operable"]); self.assertEqual(nvda["no_operable"], "sin_dato")      # sin dato de la línea D no es operable
        for f in r["filas"]:
            if f["g"] != "cedear_ny":                                       # velas de prueba con 5.000 M$ por rueda: arriba del piso de 1.000 M
                self.assertGreater(f["monto5_millones"], 1000); self.assertTrue(f["operable"], f["t"])
        self.assertEqual(r["liquidez"], gw.pisos_liquidez())
        self.assertEqual({g: x["operables"] for g, x in r["grupos"].items()}, {"accion": 2, "cedear": 2, "cedear_ny": 1})
        for g in r["grupos"].values():
            self.assertIn("doble_pico_operables", g); self.assertIn("piso", g)
        self.assertEqual(r["criterios"]["williams_r"], {"periodo": 14, "sobrecompra": -20, "sobreventa": -80})
        for f in r["filas"]:
            self.assertEqual(f["lectura"], osciladores.lectura(f["wr"], -20, -80))
        wrs = [f["wr"] for f in r["filas"]]
        self.assertEqual(wrs, sorted(wrs))                                # de más vendido a más comprado
        self.assertEqual(r["criterios"]["doble_pico"], DP); self.assertEqual(r["criterios"]["doble_pico_fabrica"], DP)
        for g in ("accion", "cedear", "cedear_ny"):                          # las fechas de las ruedas viajan una vez por grupo
            self.assertEqual(len(r["grupos"][g]["fechas"]), 16); self.assertEqual(r["grupos"][g]["fechas"][-1], "2025-03-07"); self.assertIn("doble_pico", r["grupos"][g])
        self.assertTrue(all("fs" not in f for f in r["filas"]))

    def test_programado_sin_la_rueda_saltea(self):
        ahora = datetime(2025, 3, 10, 22, 0, tzinfo=AR)                   # lunes con todo cerrado; los datos llegan al viernes 7
        r = self.correr(ahora, ["--programado"], date(2025, 3, 7), date(2025, 3, 7))
        self.assertTrue(r["salteado"]); self.assertIn("rueda", r["motivo"])

    def test_programado_con_un_grupo_al_dia_publica_con_aviso(self):
        ahora = datetime(2025, 3, 10, 22, 0, tzinfo=AR)
        r = self.correr(ahora, ["--programado"], date(2025, 3, 10), date(2025, 3, 7))    # Nueva York atrasada
        self.assertFalse(r.get("salteado"))
        self.assertTrue(any("Nueva York" in a or "dólares" in a for a in r["avisos"]), r["avisos"])

    def test_repaso_sin_la_rueda_no_publica_nada(self):
        ahora = datetime(2025, 3, 11, 8, 30, tzinfo=AR)                  # martes 08:30: esperada = lunes 10
        self.assertIsNone(self.correr(ahora, ["--programado", "--repaso"], date(2025, 3, 7), date(2025, 3, 7)))

    def test_yahoo_atrasado_en_pesos_se_completa_con_data912(self):
        # El 29/12/2026: Yahoo .BA no tenía la rueda del 28/12 en ningún papel en pesos (data912 y BYMA sí). El repaso tiene que salir con la rueda que corresponde.
        ahora = datetime(2025, 3, 11, 5, 15, tzinfo=AR)                  # martes 05:15: esperada = lunes 10
        r = self.correr(ahora, ["--programado", "--repaso"], date(2025, 3, 7), date(2025, 3, 10), fin_912=date(2025, 3, 10))
        for g in ("accion", "cedear"):
            self.assertEqual(r["grupos"][g]["fecha"], "2025-03-10", g); self.assertFalse(r["grupos"][g]["atrasada"], g)
            self.assertEqual(r["grupos"][g]["fechas"][-1], "2025-03-10")
        self.assertEqual(r["datos"]["completadas_data912"], {"accion": 2, "cedear": 2})
        self.assertTrue(any("data912" in a and "completaron" in a for a in r["avisos"]), r["avisos"])
        self.assertFalse(any("ni Yahoo ni data912" in a for a in r["avisos"]), r["avisos"])
        self.assertEqual(sorted(t for t, _ in self.pedidos_912), ["AAPL", "GGAL", "KO", "YPFD"])   # solo los papeles en pesos; Nueva York no va a data912

    def test_yahoo_al_dia_no_pide_a_data912(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7), fin_912=date(2025, 3, 7))
        self.assertEqual(self.pedidos_912, []); self.assertEqual(r["datos"]["completadas_data912"], {"accion": 0, "cedear": 0})

    def test_data912_con_hueco_no_completa(self):
        ahora = datetime(2025, 3, 11, 5, 15, tzinfo=AR)
        r = self.correr(ahora, ["--programado", "--repaso"], date(2025, 3, 7), date(2025, 3, 10), fin_912=date(2025, 3, 10), desde_912=date(2025, 3, 10))
        for g in ("accion", "cedear"):                                       # data912 no tiene la última rueda de Yahoo: quedaría un hueco, se deja como estaba (atrasada)
            self.assertEqual(r["grupos"][g]["fecha"], "2025-03-07"); self.assertTrue(r["grupos"][g]["atrasada"])
        self.assertTrue(any("ni Yahoo ni data912" in a for a in r["avisos"]), r["avisos"])

    def test_papeles_que_yahoo_no_tiene_se_miden_con_data912_o_byma(self):
        # El 30/12/2026 Yahoo no tenía 337 de 703 CEDEARs en pesos (META, VIST, AVGO, XLK...). data912 tenía algunos (META, AVGO) y BYMA el resto (VIST, XLK).
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7), sin_yahoo=("AAPL", "KO", "GGAL"), fin_912=date(2025, 3, 7), en_912=("AAPL",),
                        fin_byma=date(2025, 3, 7))
        self.assertEqual({f["t"] for f in r["filas"] if f["g"] != "cedear_ny"}, {"GGAL", "YPFD", "AAPL", "KO"})
        for g in ("accion", "cedear"):
            self.assertEqual(r["grupos"][g]["sin_datos"], []); self.assertEqual(r["grupos"][g]["fecha"], "2025-03-07")
        self.assertEqual(r["datos"]["sin_yahoo"], {"accion": {"data912": 0, "byma": 1}, "cedear": {"data912": 1, "byma": 1}})
        self.assertEqual(sorted(self.pedidos_byma), ["GGAL", "KO"])         # AAPL salió de data912: no se le pide a BYMA; YPFD salió de Yahoo
        self.assertTrue(any("CEDEARs en pesos: 2 papeles que Yahoo no tiene" in a and "1 con data912 y 1 con el histórico de BYMA" in a for a in r["avisos"]), r["avisos"])
        aapl = next(f for f in r["filas"] if f["t"] == "AAPL")
        self.assertTrue(aapl["operable"]); self.assertIsNotNone(aapl["monto5_millones"])     # el monto sale de la misma serie: puede ser operable

    def test_data912_atrasado_para_un_papel_sin_yahoo_usa_byma(self):
        ahora = datetime(2025, 3, 11, 5, 15, tzinfo=AR)                  # martes 05:15: esperada = lunes 10
        r = self.correr(ahora, ["--programado", "--repaso"], date(2025, 3, 10), date(2025, 3, 10), sin_yahoo=("KO",), fin_912=date(2025, 3, 7), fin_byma=date(2025, 3, 10))
        ko = next(f for f in r["filas"] if f["t"] == "KO")
        self.assertEqual(ko["f"], "2025-03-10"); self.assertEqual(r["datos"]["sin_yahoo"]["cedear"], {"data912": 0, "byma": 1})

    def test_ninguna_fuente_tiene_el_papel_sigue_sin_datos(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7), sin_yahoo=("KO",), fin_912=None, fin_byma=None)
        self.assertEqual(r["grupos"]["cedear"]["sin_datos"], ["KO"]); self.assertNotIn("KO", {f["t"] for f in r["filas"]})
        self.assertEqual(r["datos"]["sin_yahoo"]["cedear"], {"data912": 0, "byma": 0})
        self.assertFalse(any("Yahoo no tiene se midieron" in a for a in r["avisos"]), r["avisos"])

    def test_byma_caido_no_corta_la_corrida(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7), sin_yahoo=("KO",), fin_912=None, byma_falla=True)
        self.assertEqual(r["grupos"]["cedear"]["sin_datos"], ["KO"]); self.assertEqual(r["grupos"]["cedear"]["con_datos"], 1)

    def test_con_yahoo_no_se_pide_a_byma(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7), fin_912=date(2025, 3, 7), fin_byma=date(2025, 3, 7))
        self.assertEqual(self.pedidos_byma, []); self.assertEqual(self.pedidos_912, [])

    def test_yahoo_que_no_responde(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7), yahoo_falla=("KO",))
        self.assertNotIn("KO", {f["t"] for f in r["filas"]}); self.assertIn("KO", r["universo"]["sin_respuesta"])
        self.assertTrue(any("no respondió" in a for a in r["avisos"]))

    def test_corrida_manual_con_los_limites_elegidos(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, ["--periodo=10", "--sobrecompra=", "--sobreventa=-77"], date(2025, 3, 7), date(2025, 3, 7))
        self.assertEqual(r["criterios"]["williams_r"], {"periodo": 10, "sobrecompra": -20, "sobreventa": -77})
        self.assertEqual(r["criterios"]["williams_r_fabrica"], {"periodo": 14, "sobrecompra": -20, "sobreventa": -80})
        self.assertEqual(r["criterios"]["limites"], "elegidos")
        for f in r["filas"]:
            self.assertEqual(f["lectura"], osciladores.lectura(f["wr"], -20, -77))
            self.assertAlmostEqual(f["wr"], gw.williams_en(f["h"], f["l"], f["c"], 10), delta=0.05)   # las series del informe van redondeadas

    def test_corrida_manual_con_el_doble_pico_elegido(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, ["--periodo=", "--sobrecompra=", "--sobreventa=", "--doble-pico=3,6,-72,4,1,2"], date(2025, 3, 7), date(2025, 3, 7))
        self.assertEqual(r["criterios"]["doble_pico"], {"separacion_min": 3, "separacion_max": 6, "techo_rebote": -72, "rebote_minimo": 4, "tolerancia": 1, "vigencia": 2})
        self.assertEqual(r["criterios"]["doble_pico_fabrica"], DP); self.assertEqual(r["criterios"]["limites"], "elegidos")
        with self.assertRaises(SystemExit):
            self.correr(ahora, ["--doble-pico=1,5,-70,5,2,3"], date(2025, 3, 7), date(2025, 3, 7))

    def test_corrida_manual_sin_valores_es_de_fabrica(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, ["--periodo=", "--sobrecompra=", "--sobreventa="], date(2025, 3, 7), date(2025, 3, 7))
        self.assertEqual(r["criterios"]["williams_r"], {"periodo": 14, "sobrecompra": -20, "sobreventa": -80})
        self.assertEqual(r["criterios"]["limites"], "fabrica")

    def test_la_programada_ignora_los_limites(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, ["--programado", "--sobreventa=-77"], date(2025, 3, 7), date(2025, 3, 7))
        self.assertEqual(r["criterios"]["williams_r"]["sobreventa"], -80); self.assertEqual(r["criterios"]["limites"], "fabrica")

    def test_limites_no_validos_no_corre(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        for args in (["--sobreventa=-10"], ["--periodo=1"], ["--periodo=26"], ["--sobrecompra=5"], ["--sobreventa=abc"]):
            with self.assertRaises(SystemExit, msg=args):
                self.correr(ahora, args, date(2025, 3, 7), date(2025, 3, 7))

    def test_conteo_por_grupo(self):
        ahora = datetime(2025, 3, 7, 20, 0, tzinfo=AR)
        r = self.correr(ahora, [], date(2025, 3, 7), date(2025, 3, 7), yahoo_falla=("KO",))
        g = r["grupos"]
        self.assertEqual((g["cedear"]["pedidos"], g["cedear"]["con_datos"], g["cedear"]["sin_respuesta"], g["cedear"]["sin_datos"]), (2, 1, ["KO"], []))
        self.assertEqual((g["accion"]["pedidos"], g["accion"]["con_datos"], g["accion"]["sin_respuesta"]), (2, 2, []))
        self.assertEqual(g["cedear_ny"]["pedidos"], 2)
        for x in g.values():
            self.assertEqual(x["con_datos"] + len(x["sin_respuesta"]) + len(x["sin_datos"]), x["pedidos"])
            self.assertFalse(x["atrasada"]); self.assertEqual(x["rueda_esperada"], "2025-03-07")

    def test_grupo_atrasado_se_marca(self):
        ahora = datetime(2025, 3, 10, 22, 0, tzinfo=AR)
        r = self.correr(ahora, ["--programado"], date(2025, 3, 10), date(2025, 3, 7))    # Nueva York sin la rueda del lunes
        self.assertTrue(r["grupos"]["cedear_ny"]["atrasada"]); self.assertEqual(r["grupos"]["cedear_ny"]["rueda_esperada"], "2025-03-10")
        self.assertFalse(r["grupos"]["accion"]["atrasada"])
        c = correo.cuerpo(r)
        self.assertIn("ATENCIÓN: esta sección usa la rueda del 07/03/2025, no la del 10/03/2025", c); self.assertIn("(ATRASADA)", c)

    def test_sin_clave_no_publica(self):
        with mock.patch.object(sys, "argv", ["generar_williams.py"]), mock.patch.dict(os.environ, {"CLAVE_ACCESO": ""}):
            with self.assertRaises(SystemExit):
                gw.main()


class SegundaPasada(unittest.TestCase):
    def test_ya_publicada_mira_los_tres_grupos(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        key = gw.generar.derivar("una-clave-de-prueba-bien-larga", gw.generar.cargar_meta(d))
        esp = {"accion": date(2025, 3, 10), "cedear": date(2025, 3, 10), "cedear_ny": date(2025, 3, 10)}
        def informe(f_ny, hora):
            return {"funcion": "williams", "contexto": {"hora_mercado": f"2025-03-11T{hora}:00-03:00"},
                    "grupos": {"accion": {"fecha": "2025-03-10"}, "cedear": {"fecha": "2025-03-10"}, "cedear_ny": {"fecha": f_ny}}}
        gw.generar.guardar("williams", informe("2025-03-07", "00:10"), key, carpeta=d)
        self.assertFalse(gw.ya_publicada(esp, key, carpeta=d))           # Nueva York venía atrasada: la segunda pasada vuelve a correr
        gw.generar.guardar("williams", informe("2025-03-10", "08:30"), key, carpeta=d)
        self.assertTrue(gw.ya_publicada(esp, key, carpeta=d))

    def test_ya_publicada_con_pesos_atrasados_vuelve_a_correr(self):
        # Lo del 29/12/2026: la corrida de la noche salió con Nueva York al día y los dos grupos en pesos atrasados. El repaso la tiene que rehacer.
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        key = gw.generar.derivar("una-clave-de-prueba-bien-larga", gw.generar.cargar_meta(d))
        esp = {"accion": date(2025, 3, 10), "cedear": date(2025, 3, 10), "cedear_ny": date(2025, 3, 10)}
        gw.generar.guardar("williams", {"funcion": "williams", "contexto": {"hora_mercado": "2025-03-11T01:15:00-03:00"},
                                        "grupos": {"accion": {"fecha": "2025-03-07"}, "cedear": {"fecha": "2025-03-07"}, "cedear_ny": {"fecha": "2025-03-10"}}}, key, carpeta=d)
        self.assertFalse(gw.ya_publicada(esp, key, carpeta=d))

    def test_data912_que_no_responde_corta_a_tiempo(self):
        llamadas = []
        def caido(t, tipo):
            llamadas.append(t); return None
        filas = [{"date": "2025-03-07", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]
        with mock.patch.object(gw.fr, "historico_data912", caido), mock.patch.dict(gw.COMPLETADAS, {"accion": 0, "cedear": 0, "fallas_data912": 0}):
            for i in range(gw.TOPE_FALLAS_912 + 10):
                self.assertEqual(gw.completar_pesos(f"X{i}", "accion", filas, date(2025, 3, 10)), filas)
            self.assertEqual(len(llamadas), gw.TOPE_FALLAS_912)
            self.assertTrue(any("no respondió" in a for a in gw.avisos_completadas({"accion": date(2025, 3, 10)})))

    def test_la_vela_de_una_rueda_en_curso_no_tapa_la_que_falta(self):
        filas = [{"date": d, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1} for d in ("2025-03-06", "2025-03-07", "2025-03-11")]   # falta el lunes 10; la del 11 es la rueda en curso
        extra = [{"date": d, "o": 2, "h": 2, "l": 2, "c": 2, "v": 2} for d in ("2025-03-07", "2025-03-10", "2025-03-11")]
        with mock.patch.object(gw.fr, "historico_data912", lambda t, tipo: extra), mock.patch.dict(gw.COMPLETADAS, {"accion": 0, "cedear": 0, "fallas_data912": 0}):
            out = gw.completar_pesos("X", "cedear", filas, date(2025, 3, 10))
        self.assertEqual([f["date"] for f in out], ["2025-03-06", "2025-03-07", "2025-03-10", "2025-03-11"])
        self.assertEqual(out[1]["c"], 1); self.assertEqual(out[2]["c"], 2); self.assertEqual(out[3]["c"], 1)   # no pisa velas de Yahoo

    def test_una_manual_no_cuenta_como_publicada(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d)
        key = gw.generar.derivar("una-clave-de-prueba-bien-larga", gw.generar.cargar_meta(d))
        esp = {"accion": date(2025, 3, 10), "cedear": date(2025, 3, 10), "cedear_ny": date(2025, 3, 10)}
        gw.generar.guardar("williams", {"funcion": "williams", "contexto": {"hora_mercado": "2025-03-10T21:00:00-03:00", "origen": "manual"},
                                        "grupos": {g: {"fecha": "2025-03-10"} for g in esp}}, key, carpeta=d)
        self.assertFalse(gw.ya_publicada(esp, key, carpeta=d))          # pudo correr con otros límites: la programada sale igual


class Limites(unittest.TestCase):
    def test_con_limites(self):
        self.assertIs(gw.con_limites(CP), CP)                                # nada elegido: los de fábrica tal cual
        x = gw.con_limites(CP, "14", "-20", "-77")
        self.assertEqual((x["periodo"], x["sobrecompra"], x["sobreventa"], x["limites"]), (14, -20, -77, "elegidos"))
        self.assertEqual(gw.con_limites(CP, "", "", "-77,5")["sobreventa"], -77.5)
        self.assertEqual(gw.con_limites(CP, "14", "-20", "-80")["limites"], "fabrica")  # elegir los mismos de fábrica = de fábrica
        for malo in (("1", "", ""), ("14.5", "", ""), ("", "-90", "-80"), ("", "", "-101"), ("", "1", "")):
            with self.assertRaises(ValueError, msg=malo):
                gw.con_limites(CP, *malo)


class Mail(unittest.TestCase):
    def informe(self):
        f = lambda t, g, wr, lect: {"t": t, "g": g, "f": "2025-03-07", "cierre": 10, "wr": wr, "wr_ant": wr, "lectura": lect, "h": [1, 2], "l": [1, 2], "c": [1], "monto_millones": 5}
        return {"funcion": "williams", "fecha_datos": "2025-03-07", "generado": "2025-03-07T19:15:00-03:00", "contexto": {"origen": "programada"},
                "criterios": {"williams_r": {"periodo": 14, "sobrecompra": -20, "sobreventa": -80}},
                "grupos": {"accion": {"nombre": "Acciones argentinas", "moneda": "ARS", "fecha": "2025-03-07", "con_datos": 3, "sobreventa": 1, "sobrecompra": 1, "neutral": 1}},
                "filas": [f("AAA", "accion", -90.0, "sobreventa"), f("BBB", "accion", -50.0, "neutral"), f("CCC", "accion", -5.0, "sobrecompra")]}

    def test_asunto_y_cuerpo(self):
        r = self.informe()
        self.assertEqual(correo.asunto(r), "Caídas BYMA | Williams | 2025-03-07")
        c = correo.cuerpo(r)
        self.assertIn("SOBREVENTA (1)", c); self.assertIn("SOBRECOMPRA (1)", c); self.assertIn("AAA", c); self.assertIn("CCC", c)
        self.assertNotIn("BBB", c)                                           # los neutrales solo se cuentan

    def test_el_adjunto_va_sin_las_series(self):
        msg = correo.armar_mensaje(self.informe(), "x@example.com")
        adj = json.loads(next(msg.iter_attachments()).get_content())
        self.assertTrue(all("h" not in f and "l" not in f and "c" not in f for f in adj["filas"]))
        self.assertEqual(len(adj["filas"]), 3)

    def test_dice_con_que_limites_y_cuantos_quedaron_afuera(self):
        r = self.informe()
        self.assertIn("(los de fábrica;", correo.cuerpo(r))
        r["criterios"] = {"williams_r": {"periodo": 14, "sobrecompra": -20, "sobreventa": -77}, "williams_r_fabrica": {"periodo": 14, "sobrecompra": -20, "sobreventa": -80}, "limites": "elegidos"}
        r["grupos"]["accion"].update({"pedidos": 5, "sin_respuesta": ["DDD"], "sin_datos": ["EEE"], "con_dato_viejo": ["BBB"], "rueda_esperada": "2025-03-07", "atrasada": False})
        c = correo.cuerpo(r)
        self.assertIn("sobreventa debajo de -77 (LOS QUE ELEGISTE AL CORRER; los de fábrica son 14 ruedas, -20 y -80)", c)
        self.assertIn("Analizados: 3 de 5 pedidos. Sin datos: 2 (1 sin respuesta de Yahoo, 1 que no tiene ninguna fuente o con menos de 2 ruedas).", c)
        self.assertIn("Ni Yahoo, ni data912, ni BYMA los tienen o tienen menos de 2 ruedas: EEE", c)
        self.assertIn("Sin respuesta de Yahoo: DDD", c); self.assertIn("menos de 2 ruedas: EEE", c); self.assertIn("no cotizaron en la del 07/03/2025): 1: BBB", c)
        self.assertNotIn("ATENCIÓN", c)

    def test_doble_pico_en_el_mail(self):
        r = self.informe()
        r["criterios"].update({"doble_pico": dict(DP), "doble_pico_fabrica": dict(DP)})
        r["filas"][1]["doble_pico"] = {"min1": [4, -96.0, "2025-03-03"], "rebote": [3, -75.0, "2025-03-04"], "min2": [1, -90.0, "2025-03-06"], "cruce": [0, -78.0, "2025-03-07"]}
        r["filas"][1]["fs"] = ["2025-03-07"]
        c = correo.cuerpo(r)
        self.assertIn("DOBLE PICO WILLIAMS (aviso, no señal de compra) (1)", c)
        self.assertIn("BBB | -96 el 03/03 | -75 el 04/03 | -90 el 06/03 | -78 el 07/03 | -50", c)
        self.assertIn("Doble pico Williams: dos mínimos debajo de -80 separados por 2 a 5 ruedas", c)
        adj = json.loads(next(correo.armar_mensaje(r, "x@example.com").iter_attachments()).get_content())
        self.assertTrue(all("fs" not in f for f in adj["filas"]))
        self.assertNotIn("DOBLE PICO", correo.cuerpo(self.informe()))     # informes anteriores: sin la sección

    def test_salteo(self):
        c = correo.cuerpo({"funcion": "williams", "salteado": True, "motivo": "feriado", "generado": "2025-03-07T19:15:00-03:00"})
        self.assertIn("SALTEADO", c)


class Workflow(unittest.TestCase):
    def test_workflow(self):
        wf = leer(".github", "workflows", "williams.yml")
        for frag in ("python generar_williams.py $EXTRA", "python tests_williams.py", "group: caidas", "CLAVE_ACCESO: ${{ secrets.CLAVE_ACCESO }}", "publicar_cambios.sh",
                     "cron: '15 22 * * 1-5'", "workflow_dispatch",
                     "W_SOBREVENTA: ${{ inputs.sobreventa }}", "W_DOBLE_PICO: ${{ inputs.doble_pico }}",
                     '"--periodo=$W_PERIODO" "--sobrecompra=$W_SOBRECOMPRA" "--sobreventa=$W_SOBREVENTA" "--doble-pico=$W_DOBLE_PICO"'):
            self.assertIn(frag, wf, frag)
        self.assertNotIn("30 11 * * 2-6", wf); self.assertNotIn("--repaso", wf)          # la segunda pasada pasó al Repaso de madrugada
        self.assertNotIn("${{ inputs.", wf.split("run: |")[-1])          # lo que escribe la persona entra por variables de entorno, nunca pegado en el comando
        self.assertLessEqual(wf.count("description:"), 10)                   # tope de GitHub de entradas

    def test_repaso_de_madrugada(self):
        wf = leer(".github", "workflows", "madrugada.yml")
        self.assertIn("cron: '7 1,3,5,7,9 * * 2-6'", wf)                    # 22:07 a 06:07 de Argentina si GitHub las larga a horario; con el atraso, alguna cae antes de las 7:00
        for g in ("generar_informe.py", "generar_sanmarino.py", "generar_sanmarino_dolar.py", "generar_williams.py"):
            self.assertIn(f"run: python {g} --programado --repaso", wf, g)
        self.assertEqual(wf.count("CLAVE_ACCESO: ${{ secrets.CLAVE_ACCESO }}"), 5)        # Candidatos, San Marino, Saint Marino Dólar, Williams y Bollinger lateral
        self.assertEqual(wf.count("steps.pruebas.outcome == 'success'"), 5)     # si fallan las pruebas no corre ningún sistema
        for frag in ("group: caidas", "publicar_cambios.sh", "workflow_dispatch", "python tests_williams.py", "python tests_dolar.py", "python tests_macd.py", "python tests_informe.py"):
            self.assertIn(frag, wf, frag)
        self.assertNotIn("inputs.", wf)                                        # sin entradas: hace siempre lo mismo

    def test_no_se_imprimen_tickers(self):
        src = leer("generar_williams.py")
        self.assertIn("solo cantidades", src)
        self.assertNotRegex(src, r"print\([^)]*f\[\"t\"\]")


class Pagina(unittest.TestCase):
    H = leer("docs", "index.html")

    def test_segundo_listado(self):
        for frag in ("◆ Doble pico Williams", "function wrDoblePico(", "function wrTablaDp(", 'WR_CLAVE_DP="williams_doble_pico"', "Este informe es anterior al listado «Doble pico Williams»"):
            self.assertIn(frag, self.H, frag)

    def test_fragmentos(self):
        for frag in ('<button data-fn="williams">WILLIAMS</button>', 'fn==="williams"?pintarWilliams', 'WFACT=Wx?"williams"', 'inputs:Wx?inputsW(v)', 'f=Wx?wrParaCorrer()', 'c.williams_r_fabrica||c.williams_r',
                     'fn==="sanmarinodolar"?"sanmarinodolar":fn==="williams"?"williams"', 'fn==="sanmarinodolar"||fn==="williams"', "function pintarWilliams(", "rgba(53,179,126", "rgba(229,84,75"):
            self.assertIn(frag, self.H, frag)

    def test_el_js_calcula_igual_que_python(self):
        node = shutil.which("node") or ("/opt/node22/bin/node" if os.path.exists("/opt/node22/bin/node") else None)
        if not node:
            self.skipTest("sin node")
        js = re.search(r"(function wrCalc\(.*?\n)function wrDefectos", self.H, re.S).group(1)
        p = bt.Papel("XYZ", "accion", velas_hasta(onda(60, fase=1.3), date(2025, 3, 7)))
        f = gw.fila(p, "accion", CP)
        casos = [(n, a, -20 if n % 2 else -30, -80 if n % 3 else -70) for n in (2, 5, 14, 25) for a in range(6)]
        prog = js + "var f=" + json.dumps(f) + ",c=" + json.dumps(casos) + ";console.log(JSON.stringify(c.map(function(x){var v=wrCalc(f.h,f.l,f.c,x[0],x[1]),a=wrCalc(f.h,f.l,f.c,x[0],x[1]+1);return [v,wrLectura(v,x[2],x[3]),wrCambio(v,a,x[2],x[3])]})))"
        out = json.loads(subprocess.run([node, "-e", prog], capture_output=True, text=True, check=True).stdout)
        for (n, a, sc, sv), (v, lect, cam) in zip(casos, out):
            py = gw.williams_en(f["h"], f["l"], f["c"], n, a)
            ant = gw.williams_en(f["h"], f["l"], f["c"], n, a + 1)
            if py is None:
                self.assertIsNone(v)
            else:
                self.assertAlmostEqual(v, py, places=9)
            self.assertEqual(lect, osciladores.lectura(py, sc, sv)); self.assertEqual(cam, gw.cambio(py, ant, sc, sv))


DP = CP["doble_pico"]


class DoblePico(unittest.TestCase):
    """Segundo listado «Doble pico Williams»: dos mínimos debajo de la sobreventa, rebote corto, 2º mínimo igual o más alto, cruce hacia arriba."""
    BASE = [-50, -60, -85, -96, -75, -88, -90, -78]               # 1º −96, rebote −75, 2º −90, cruce −78 en la última rueda

    def test_los_de_fabrica(self):
        self.assertEqual(DP, {"separacion_min": 2, "separacion_max": 5, "techo_rebote": -70, "rebote_minimo": 5, "tolerancia": 2, "vigencia": 3})
        self.assertEqual(CP["historia"] + 1, 16)

    def test_figura(self):
        r = gw.doble_pico(self.BASE, -80, DP)
        self.assertEqual(r, {"min1": [4, -96], "rebote": [3, -75], "min2": [1, -90], "cruce": [0, -78]})

    def test_segundo_minimo_mas_bajo(self):
        s = list(self.BASE); s[6] = -97.5                             # 1,5 puntos debajo del primero: entra por la tolerancia de 2
        self.assertIsNotNone(gw.doble_pico(s, -80, DP))
        s[6] = -99                                                     # 3 puntos debajo: no
        self.assertIsNone(gw.doble_pico(s, -80, DP))

    def test_rebote(self):
        s = list(self.BASE); s[4] = -65                                # pasa el techo de −70
        self.assertIsNone(gw.doble_pico(s, -80, DP))
        s = [-50, -60, -85, -96, -89, -88, -90, -78]                   # el «rebote» sube 1 punto: no es rebote
        self.assertIsNone(gw.doble_pico(s, -80, DP))
        s = [-50, -100, -100, -100, -100, -100, -75]                   # pegado en −100: no hay rebote
        self.assertIsNone(gw.doble_pico(s, -80, DP))

    def test_separacion(self):
        self.assertIsNone(gw.doble_pico([-50, -96, -84, -90, -78], -80, {**DP, "separacion_min": 3}))
        s = [-50, -96, -75, -76, -77, -76, -75, -90, -78]             # 6 ruedas entre los mínimos: más que 5
        self.assertIsNone(gw.doble_pico(s, -80, DP))
        self.assertIsNotNone(gw.doble_pico(s, -80, {**DP, "separacion_max": 6}))

    def test_el_cruce_tiene_que_ser_reciente(self):
        s = self.BASE + [-60, -50, -40]                                # cruce hace 3 ruedas: fuera de la vigencia de 3 (0, 1 y 2)
        self.assertIsNone(gw.doble_pico(s, -80, DP))
        self.assertEqual(gw.doble_pico(s[:-1], -80, DP)["cruce"], [2, -78])
        sin_cruce = self.BASE[:-1] + [-85]
        self.assertIsNone(gw.doble_pico(sin_cruce, -80, DP))

    def test_primer_minimo_es_el_fondo_de_la_caida(self):
        s = [-50, -98, -96, -75, -88, -90, -78]                        # el fondo de la primera caída es −98, no −96
        self.assertEqual(gw.doble_pico(s, -80, DP)["min1"], [5, -98])

    def test_rebote_debajo_de_la_sobreventa_tambien_vale(self):
        self.assertIsNotNone(gw.doble_pico([-50, -97, -82, -84, -95, -78], -80, DP))

    def test_huecos_y_otro_limite(self):
        self.assertIsNone(gw.doble_pico([None] * 8, -80, DP))
        s = [x + 3 for x in self.BASE]                                 # con sobreventa −77 la misma figura corrida 3 puntos
        self.assertIsNotNone(gw.doble_pico(s, -77, DP))

    def test_validar(self):
        for malo in ("1,5,-70,5,2,3", "4,3,-70,5,2,3", "2,5,10,5,2,3", "2,5,-70,-1,2,3", "2,5,-70,5,2,0", "2,13,-70,5,2,3", "2,5,-70", "a,5,-70,5,2,3"):
            with self.assertRaises(ValueError, msg=malo):
                gw.con_doble_pico(CP, malo)
        self.assertIs(gw.con_doble_pico(CP, ""), CP)
        cp = gw.con_doble_pico(CP, "3;6;-72,5;4;1,5;2")                # con punto y coma acepta coma decimal
        self.assertEqual(cp["doble_pico"], {"separacion_min": 3, "separacion_max": 6, "techo_rebote": -72.5, "rebote_minimo": 4, "tolerancia": 1.5, "vigencia": 2})
        self.assertEqual(cp["limites"], "elegidos")
        self.assertEqual(gw.con_limites(gw.con_doble_pico(CP, "2,5,-70,5,2,3"), 14, -20, -80)["limites"], "fabrica")
        self.assertEqual(gw.con_limites(cp, 14, -20, -80)["limites"], "elegidos")
        cfg = json.loads(leer("config_osciladores.json")); del cfg["doble_pico"]
        with self.assertRaises(ValueError):
            gw.config_pantalla(cfg)

    def figura_en_precios(self):
        """Velas que dibujan la figura en el %R de 14: caída, rebote corto, otra caída menos profunda y suba."""
        c = [100 + 0.3 * k for k in range(40)] + [110, 104, 99, 95, 92, 95, 97, 95, 93.5, 94, 97, 100]
        return bt.Papel("FIG", "accion", velas_hasta(c, date(2025, 3, 7)))

    def test_fila_trae_la_figura_con_fechas(self):
        p = self.figura_en_precios()
        f = gw.fila(p, "accion", CP)
        s = gw.serie_wr(f["h"], f["l"], f["c"], 14, 16)
        self.assertIn("doble_pico", f, [round(x, 1) for x in s])
        dp = f["doble_pico"]
        self.assertEqual(len(f["fs"]), 16); self.assertEqual(f["fs"][-1], "2025-03-07")
        for z in ("min1", "rebote", "min2", "cruce"):
            atras, wr, fecha = dp[z]
            self.assertEqual(fecha, f["fs"][-1 - atras]); self.assertAlmostEqual(wr, s[-1 - atras], places=1)
        self.assertLess(dp["min1"][1], -80); self.assertLess(dp["min2"][1], -80); self.assertGreaterEqual(dp["cruce"][1], -80)

    def test_compactar_fechas(self):
        fs = ["2025-03-0%d" % d for d in range(1, 4)]
        filas = [{"t": "A", "g": "accion", "fs": fs}, {"t": "B", "g": "accion", "fs": fs}, {"t": "C", "g": "accion", "fs": fs[:2] + ["2025-03-04"]}, {"t": "D", "g": "cedear", "fs": fs}]
        out, cal = gw.compactar_fechas(filas)
        self.assertEqual(cal, {"accion": fs, "cedear": fs})
        self.assertEqual([f.get("fs") for f in out], [None, None, fs[:2] + ["2025-03-04"], None])

    def test_el_js_da_lo_mismo_que_python(self):
        import random
        node = shutil.which("node") or ("/opt/node22/bin/node" if os.path.exists("/opt/node22/bin/node") else None)
        if not node:
            self.skipTest("sin node")
        H = leer("docs", "index.html")
        js = re.search(r"(function wrCalc\(.*?\n)function wrDefectos", H, re.S).group(1)
        rnd = random.Random(7)
        series = [[round(rnd.uniform(-100, -60), 1) if rnd.random() > 0.05 else None for _ in range(16)] for _ in range(3000)]
        series += [self.BASE, [-50, -98, -96, -75, -88, -90, -78], [x + 3 for x in self.BASE]]
        casos = [(s, -80 if k % 3 else -77, DP if k % 2 else {**DP, "separacion_max": 3, "rebote_minimo": 2, "tolerancia": 0}) for k, s in enumerate(series)]
        f = gw.fila(self.figura_en_precios(), "accion", CP)
        prog = js + "var c=" + json.dumps(casos) + ",f=" + json.dumps(f) + ";console.log(JSON.stringify({dp:c.map(function(x){return wrDoblePico(x[0],x[1],x[2])}),serie:wrSerie(f,14,16)}))"
        out = json.loads(subprocess.run([node, "-"], input=prog, capture_output=True, text=True, check=True).stdout)   # por stdin: con 3000 series no entra en la línea de comandos
        hallados = 0
        for (s, sv, dp), js_r in zip(casos, out["dp"]):
            py = gw.doble_pico(s, sv, dp)
            self.assertEqual(js_r, py, (s, sv, dp))
            hallados += py is not None
        self.assertGreater(hallados, 20)                                   # la prueba sí ejercita la figura
        for a, b in zip(out["serie"], gw.serie_wr(f["h"], f["l"], f["c"], 14, 16)):
            self.assertAlmostEqual(a, b, places=9)
        self.assertEqual(gw.doble_pico(out["serie"], -80, DP), {z: x[:2] for z, x in f["doble_pico"].items()})


class PaginaCorrer(unittest.TestCase):
    def test_inputs_del_formulario(self):
        node = shutil.which("node") or ("/opt/node22/bin/node" if os.path.exists("/opt/node22/bin/node") else None)
        if not node:
            self.skipTest("sin node")
        H = leer("docs", "index.html")
        js = re.search(r"(function inputsW\(.*?\n)", H, re.S).group(1)
        out = subprocess.run([node, "-e", js + "console.log(JSON.stringify([inputsW({periodo:14,sobrecompra:-20,sobreventa:-77}),inputsW({})]))"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [{"periodo": "14", "sobrecompra": "-20", "sobreventa": "-77"}, {}])
        js2 = re.search(r"(function wrDpTxt\(.*?\n)", H, re.S).group(1) + re.search(r"(var WR_DP=.*?\]\];)", H, re.S).group(1) + "\n"
        dp = {"separacion_min": 2, "separacion_max": 4, "techo_rebote": -72.5, "rebote_minimo": 5, "tolerancia": 2, "vigencia": 3}
        out = subprocess.run([node, "-e", js2 + js + "console.log(JSON.stringify(inputsW({doble_pico:" + json.dumps(dp) + "})))"], capture_output=True, text=True, check=True).stdout
        txt = json.loads(out)["doble_pico"]
        self.assertEqual(txt, "2,4,-72.5,5,2,3")
        self.assertEqual(gw.con_doble_pico(CP, txt)["doble_pico"], dp)        # lo que manda la página lo entiende el generador


class Operables(unittest.TestCase):
    def test_los_pisos_son_los_guardados_en_las_otras_pantallas(self):
        import parametros, parametros_macd, parametros_macd_dolar
        p = gw.pisos_liquidez()
        self.assertEqual(p["accion"]["piso"], parametros.cargar()["piso_millones"])
        self.assertEqual(p["cedear"]["piso"], parametros_macd.cargar()["macd_piso_millones"])
        self.assertEqual(p["cedear_ny"]["piso"], parametros_macd_dolar.cargar()["dolar_piso_miles"])

    def test_marcar(self):
        pisos = {"accion": {"piso": 1000}, "cedear": {"piso": 1000}, "cedear_ny": {"piso": 20}}
        f = lambda t, g, fecha="2025-03-07", **k: {"t": t, "g": g, "f": fecha, **k}
        filas = [f("A", "accion", monto5_millones=1500.0, monto_millones=10.0),       # un día flojo no lo saca: cuenta el promedio de 5 ruedas
                 f("B", "cedear", monto5_millones=999.9, monto_millones=5000.0),      # un día fuerte no lo mete
                 f("C", "cedear", monto5_millones=None), f("D", "cedear", fecha="2025-03-06", monto5_millones=5000.0),
                 f("E", "cedear_ny", monto_miles_usd=20.0), f("F", "cedear_ny", monto_miles_usd=19.9), f("G", "cedear_ny", monto_miles_usd=None)]
        grupos = {g: {"fecha": "2025-03-07"} for g in pisos}
        gw.marcar_operables(filas, grupos, pisos)
        self.assertEqual({x["t"]: (x["operable"], x.get("no_operable")) for x in filas},
                         {"A": (True, None), "B": (False, "debajo_del_piso"), "C": (False, "sin_dato"), "D": (False, "dato_viejo"),
                          "E": (True, None), "F": (False, "debajo_del_piso"), "G": (False, "sin_dato")})
        self.assertEqual({g: x["operables"] for g, x in grupos.items()}, {"accion": 1, "cedear": 0, "cedear_ny": 1})

    def informe(self):
        f = lambda t, g, wr, lect, op, **k: {"t": t, "g": g, "f": "2025-03-07", "cierre": 10, "wr": wr, "wr_ant": wr, "lectura": lect, "operable": op, **k}
        dp = {"min1": [6, -95.0, "2025-02-27"], "rebote": [4, -75.0, "2025-03-03"], "min2": [2, -92.0, "2025-03-05"], "cruce": [0, -70.0, "2025-03-07"]}
        filas = [f("AAA", "cedear", -90.0, "sobreventa", True, monto_millones=1200.0, monto5_millones=1500.0),
                 f("BBB", "cedear", -91.0, "sobreventa", False, no_operable="debajo_del_piso", monto_millones=0.1, monto5_millones=0.2),
                 f("CCC", "cedear", -70.0, "neutral", True, monto5_millones=2000.0, doble_pico=dp),
                 f("DDD", "cedear", -71.0, "neutral", False, no_operable="debajo_del_piso", monto5_millones=3.0, doble_pico=dp)]
        return {"funcion": "williams", "fecha_datos": "2025-03-07", "generado": "2025-03-07T19:15:00-03:00", "contexto": {"origen": "programada"},
                "criterios": {"williams_r": {"periodo": 14, "sobrecompra": -20, "sobreventa": -80}, "doble_pico": DP},
                "grupos": {"cedear": {"nombre": "CEDEARs en pesos", "moneda": "ARS", "fecha": "2025-03-07", "con_datos": 4, "sobreventa": 2, "sobrecompra": 0, "neutral": 2,
                                      "operables": 2, "piso": {"piso": 1000, "unidad": "M$", "mide": "monto promedio de 5 ruedas", "de": "San Marino"}}},
                "filas": filas}

    def test_mail_lista_los_operables_y_cuenta_los_demas(self):
        c = correo.cuerpo(self.informe())
        self.assertIn("Operable: monto promedio de 5 ruedas de al menos 1000 M$ (el piso de San Marino). Operables: 2 de 4.", c)
        self.assertIn("SOBREVENTA, operables (1)", c); self.assertIn("No operables (1): BBB (debajo del piso)", c)
        self.assertIn("DOBLE PICO WILLIAMS (aviso, no señal de compra), operables (1)", c); self.assertIn("No operables (1): DDD (debajo del piso)", c)
        self.assertIn("prom. 5 ruedas (M$)", c)
        tabla = c.split("SOBREVENTA, operables (1)")[1].split("No operables")[0]
        self.assertIn("AAA", tabla); self.assertNotIn("BBB", tabla)

    def test_mail_de_un_informe_anterior_lista_todo(self):
        r = self.informe()
        for x in r["filas"]:
            x.pop("operable"); x.pop("no_operable", None)
        c = correo.cuerpo(r)
        self.assertIn("SOBREVENTA (2)", c); self.assertNotIn("No operables", c); self.assertNotIn("Operables:", c)

    def test_pagina_muestra_solo_los_operables(self):
        node = shutil.which("node") or ("/opt/node22/bin/node" if os.path.exists("/opt/node22/bin/node") else None)
        if not node:
            self.skipTest("sin node")
        js = re.search(r"<script>(.*?)</script>", leer("docs", "index.html"), re.S).group(1)
        ps = [bt.Papel(t, "cedear", velas_hasta(onda(60, fase=k), date(2025, 3, 7))) for k, t in enumerate(("OPA", "NOPB", "OPC", "NOPD"))]
        filas = [gw.fila(p, "cedear", CP, {"monto_millones": 1.0, "monto5_millones": m}) for p, m in zip(ps, (1500.0, 0.5, 2000.0, 1.0))]
        grupos = {"cedear": gw.resumen_grupo(filas, "cedear")}
        pisos = gw.pisos_liquidez()
        gw.marcar_operables(filas, grupos, pisos)
        r = gw.armar(filas, CP, RelojFalso(datetime(2025, 3, 7, 20, 0, tzinfo=AR)), "programada", {"pedidos": 4}, [], {}, grupos)
        r["liquidez"] = pisos
        prog = (STUB + js + "\nvar r=" + json.dumps(r) + ";WR_VISTA.zona='todos';pintarWilliams(r,{fecha:'2025-03-07',hora:'19:15'});var a=$('wr-lista').innerHTML,s1=$('wr-stats').innerHTML;"
                "WR_VISTA.liquidez='todos';wrPintarLista();var b=$('wr-lista').innerHTML;console.log(JSON.stringify([a,b,s1]))")
        a, b, s1 = json.loads(subprocess.run([node, "-"], input=prog, capture_output=True, text=True, check=True).stdout)
        for t in ("OPA", "OPC"):
            self.assertIn(">" + t + "<", a); self.assertIn(">" + t + "<", b)
        for t in ("NOPB", "NOPD"):
            self.assertNotIn(">" + t + "<", a); self.assertIn(">" + t + "<", b)
        self.assertIn("no operables ocultos", a); self.assertIn("no operables (ocultos)", s1); self.assertIn("no operable · debajo del piso", b)


STUB = r"""
var EL={};
function el(id){if(!EL[id]){var v="",m=(EL.out&&EL.out.innerHTML||"").match(new RegExp('id="'+id+'"[^>]*value="([^"]*)"'));if(m)v=m[1];
  EL[id]={id:id,innerHTML:"",textContent:"",hidden:false,value:v,href:"",style:{},classList:{add:function(){},remove:function(){},toggle:function(){}},addEventListener:function(){},setAttribute:function(){},querySelectorAll:function(){return []}}}return EL[id]}
global.document={getElementById:el,createElement:function(){var o={_t:""};Object.defineProperty(o,"textContent",{set:function(t){o._t=t},get:function(){return o._t}});
  Object.defineProperty(o,"innerHTML",{get:function(){return o._t.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")}});return o},
  querySelectorAll:function(){return []},querySelector:function(){return null},addEventListener:function(){},body:{classList:{add:function(){},remove:function(){},toggle:function(){}}}};
global.window=global;global.navigator={};global.location={hash:"",search:"",href:""};
var LS={};global.localStorage={getItem:function(k){return k in LS?LS[k]:null},setItem:function(k,v){LS[k]=String(v)},removeItem:function(k){delete LS[k]}};
global.fetch=function(){return new Promise(function(){})};global.addEventListener=function(){};global.matchMedia=function(){return {matches:false,addEventListener:function(){}}};
global.history={replaceState:function(){}};
"""


if __name__ == "__main__":
    unittest.main()
