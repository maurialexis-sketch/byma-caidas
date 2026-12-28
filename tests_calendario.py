"""Pruebas del calendario de feriados y ruedas cortas (calendario.py + feriados.json) y de su uso en las corridas programadas. python tests_calendario.py"""
import json, os, tempfile, unittest
from datetime import date, datetime, timedelta, timezone

import calendario as cal
import fuente_ny as ny
import generar_informe as gi
import generar_sanmarino_dolar as gsd
import generar_williams as gw

AR = timezone(timedelta(hours=-3))


class Archivo(unittest.TestCase):
    def test_el_archivo_es_valido_y_cubre_todo_2027(self):
        self.assertIsNone(cal.error_de_carga())
        doc = cal.cargar()
        self.assertGreaterEqual(date.fromisoformat(doc["_cubre_hasta"]), date(2027, 12, 31))
        for m in cal.MERCADOS:
            años = {f[:4] for f in doc[m]["feriados"]}
            self.assertTrue({"2026", "2027"} <= años, m)
        self.assertIsNone(cal.aviso_de_vencimiento(date(2026, 12, 28)))
        self.assertIn("conviene cargar", cal.aviso_de_vencimiento(date(2027, 12, 1)))
        self.assertIn("Hay que cargar", cal.aviso_de_vencimiento(date(2028, 1, 3)))

    def test_un_archivo_roto_no_frena_las_corridas(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "f.json")
            with open(ruta, "w") as f:
                f.write("{ esto no es json")
            self.assertTrue(cal.es_habil(date(2026, 12, 25), "byma", ruta))           # sin calendario: solo lunes a viernes, como antes
            self.assertEqual(cal.habil_anterior(date(2026, 12, 28), "byma", ruta), date(2026, 12, 25))
            self.assertIn("No se pudo leer feriados.json", cal.aviso_de_vencimiento(date(2026, 12, 28), ruta))

    def test_validar_rechaza_errores_de_tipeo(self):
        base = {"_cubre_hasta": "2027-12-31", "byma": {"feriados": {}, "ruedas_cortas": {}}, "nueva_york": {"feriados": {}, "ruedas_cortas": {}}}
        for malo in ({"2026-13-01": "x"}, {"2026-12-26": "sábado"}, {"2026-12-25": ""}):
            doc = json.loads(json.dumps(base)); doc["byma"]["feriados"] = malo
            with self.assertRaises(ValueError):
                cal.validar(doc)
        doc = json.loads(json.dumps(base)); doc["byma"]["feriados"] = {"2026-12-24": "x"}; doc["byma"]["ruedas_cortas"] = {"2026-12-24": "y"}
        with self.assertRaises(ValueError):
            cal.validar(doc)


class FinDeAño(unittest.TestCase):
    def test_dias_de_fin_de_2026_y_principio_de_2027(self):
        self.assertTrue(cal.es_habil(date(2026, 12, 24), "byma")); self.assertTrue(cal.rueda_corta(date(2026, 12, 24), "byma"))
        self.assertTrue(cal.es_habil(date(2026, 12, 24), "nueva_york")); self.assertTrue(cal.rueda_corta(date(2026, 12, 24), "nueva_york"))
        for m in cal.MERCADOS:
            self.assertFalse(cal.es_habil(date(2026, 12, 25), m)); self.assertFalse(cal.es_habil(date(2027, 1, 1), m))
        self.assertFalse(cal.es_habil(date(2026, 12, 31), "byma"))                     # BYMA sin rueda el 31/12/2026
        self.assertTrue(cal.es_habil(date(2026, 12, 31), "nueva_york"))                # Nueva York opera normal
        self.assertIsNone(cal.rueda_corta(date(2026, 12, 31), "nueva_york"))

    def test_rueda_esperada_de_byma(self):
        self.assertEqual(gi.rueda_esperada(datetime(2026, 12, 24, 18, 0, tzinfo=AR)), date(2026, 12, 24))    # rueda corta: es rueda
        self.assertEqual(gi.rueda_esperada(datetime(2026, 12, 25, 18, 0, tzinfo=AR)), date(2026, 12, 24))    # Navidad: no se espera rueda del 25
        self.assertEqual(gi.rueda_esperada(datetime(2026, 12, 28, 4, 7, tzinfo=AR)), date(2026, 12, 24))     # lunes de madrugada: el jueves 24
        self.assertEqual(gi.rueda_esperada(datetime(2026, 12, 31, 18, 0, tzinfo=AR)), date(2026, 12, 30))
        self.assertEqual(gi.rueda_esperada(datetime(2027, 1, 1, 18, 0, tzinfo=AR)), date(2026, 12, 30))
        self.assertEqual(gi.rueda_esperada(datetime(2027, 1, 2, 1, 7, tzinfo=AR)), date(2026, 12, 30))       # repaso del sábado
        self.assertEqual(gi.rueda_esperada(datetime(2027, 1, 4, 18, 0, tzinfo=AR)), date(2027, 1, 4))
        self.assertEqual(gi.corte_de_datos(datetime(2026, 12, 25, 12, 0, tzinfo=AR)), date(2026, 12, 26))   # feriado: no hay vela «a medias» de hoy

    def test_rueda_esperada_de_nueva_york(self):
        h = lambda *x: ny.hora_ny(datetime(*x, tzinfo=AR))
        self.assertEqual(ny.rueda_esperada_ny(h(2026, 12, 24, 18, 30)), date(2026, 12, 24))
        self.assertEqual(ny.rueda_esperada_ny(h(2026, 12, 25, 18, 30)), date(2026, 12, 24))    # el SALTEADO del 25/12: «Hoy 25/12 no hay datos»
        self.assertEqual(ny.rueda_esperada_ny(h(2026, 12, 27, 12, 0)), date(2026, 12, 24))     # la manual del domingo 27/12 avisaba que faltaba la del 25
        self.assertEqual(ny.rueda_esperada_ny(h(2026, 12, 31, 18, 30)), date(2026, 12, 31))
        self.assertEqual(ny.rueda_esperada_ny(h(2027, 1, 1, 18, 30)), date(2026, 12, 31))
        self.assertFalse(gsd.datos_atrasados(h(2026, 12, 27, 12, 0), date(2026, 12, 24), None))
        self.assertIsNone(gsd.motivo_de_salteo(h(2026, 12, 25, 18, 30), date(2026, 12, 24), 100, 100))

    def test_williams_no_marca_atrasada_la_rueda_de_un_feriado(self):
        esp = gw.esperadas(datetime(2026, 12, 26, 1, 7, tzinfo=AR))
        self.assertEqual(esp, {"accion": date(2026, 12, 24), "cedear": date(2026, 12, 24), "cedear_ny": date(2026, 12, 24)})
        esp31 = gw.esperadas(datetime(2026, 12, 31, 19, 15, tzinfo=AR))
        self.assertEqual((esp31["accion"], esp31["cedear_ny"]), (date(2026, 12, 30), date(2026, 12, 31)))
        grupos = {"accion": {"fecha": "2026-12-30"}, "cedear": {"fecha": "2026-12-30"}, "cedear_ny": {"fecha": "2026-12-31"}}
        self.assertEqual(len(gw.grupos_al_dia(grupos, esp31)), 3)

    def test_rueda_corta_se_publica_con_aviso_y_una_rueda_normal_floja_se_saltea(self):
        n24 = datetime(2026, 12, 24, 18, 0, tzinfo=AR)
        self.assertIsNone(gi.motivo_de_salteo(n24, date(2026, 12, 24), 100, 95, 0.3))           # el 24/12 dos listas salieron SALTEADO por esto
        a = gi.avisos_de_rueda(date(2026, 12, 24), 0.3, True)
        self.assertEqual(len(a), 1); self.assertIn("24/12/2026", a[0]); self.assertIn("30%", a[0])
        self.assertIn("incompleta", gi.motivo_de_salteo(datetime(2026, 12, 23, 18, 0, tzinfo=AR), date(2026, 12, 23), 100, 95, 0.3))
        self.assertEqual(gi.avisos_de_rueda(date(2026, 12, 23), 1.0, True), [])
        self.assertIn("incompleta", gi.avisos_de_rueda(date(2026, 12, 23), 0.3, False)[0])      # manual: aviso, como antes

    def test_aviso_de_un_feriado_en_vez_de_atraso(self):
        a = gi.aviso_de_atraso(datetime(2027, 1, 1, 18, 0, tzinfo=AR))
        self.assertIn("no hay rueda en BYMA", a[0]); self.assertIn("30/12/2026", a[0])
        self.assertIn("llegó con atraso", gi.aviso_de_atraso(datetime(2026, 12, 29, 2, 7, tzinfo=AR))[0])
        b = gsd.aviso_de_atraso(ny.hora_ny(datetime(2027, 1, 1, 18, 30, tzinfo=AR)))
        self.assertIn("no hay rueda en Nueva York", b[0]); self.assertIn("31/12/2026", b[0])

    def test_liquidez_de_las_lineas_d_un_feriado_usa_la_rueda_anterior(self):
        hist = [{"date": "2026-12-30", "c": 10.0, "v": 5000.0}]
        foto = {"c": 10.0, "v": 9999.0}                                                         # data912 repite la última rueda
        self.assertEqual(ny.monto_rueda_cerrada(hist, foto, datetime(2026, 12, 31, 19, 0, tzinfo=AR)), (50000.0, 5000.0, "2026-12-30"))


if __name__ == "__main__":
    unittest.main()
