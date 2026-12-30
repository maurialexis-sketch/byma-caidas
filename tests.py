"""Pruebas de la lógica sin red:  python tests.py"""
import json, os, tempfile, unittest
import generar

class Cifrado(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.meta = generar.cargar_meta(self.dir)
    def test_ida_y_vuelta(self):
        k = generar.derivar("una clave larga de prueba", self.meta)
        obj = {"papeles": [{"ticker": "GGAL", "caida_pct": -5.2}], "txt": "ñandú ⚠"}
        self.assertEqual(generar.descifrar(generar.cifrar(obj, k), k), obj)
    def test_clave_equivocada_no_descifra(self):
        k, mala = generar.derivar("una clave larga de prueba", self.meta), generar.derivar("otra clave distinta!!", self.meta)
        env = generar.cifrar({"x": 1}, k)
        with self.assertRaises(Exception): generar.descifrar(env, mala)
    def test_lo_publicado_no_contiene_el_texto(self):
        k = generar.derivar("una clave larga de prueba", self.meta)
        self.assertNotIn("GGAL", json.dumps(generar.cifrar({"ticker": "GGAL"}, k)))
    def test_iv_distinto_cada_vez(self):
        k = generar.derivar("una clave larga de prueba", self.meta)
        self.assertNotEqual(generar.cifrar({"a": 1}, k)["iv"], generar.cifrar({"a": 1}, k)["iv"])
    def test_la_sal_se_crea_una_vez(self):
        self.assertEqual(generar.cargar_meta(self.dir)["salt"], self.meta["salt"])
        self.assertEqual(self.meta["iter"], 600_000)

class Indice(unittest.TestCase):
    def informe(self, hora): return {"contexto": {"hora_mercado": f"2026-10-05T{hora}:00-03:00"}}
    def test_historial_ordenado_y_sin_duplicar(self):
        d = tempfile.mkdtemp(); k = generar.derivar("una clave larga de prueba", generar.cargar_meta(d))
        generar.guardar("informe", self.informe("12:01:10"), k, d)
        generar.guardar("informe", self.informe("14:30:00"), k, d)
        generar.guardar("informe", self.informe("12:01:40"), k, d)          # mismo minuto: pisa el archivo
        ind = json.load(open(os.path.join(d, "indice.json"), encoding="utf-8"))
        self.assertEqual([e["hora"] for e in ind], ["14:30", "12:01"])
        self.assertEqual(ind[1]["archivo"], "2026-10-05-1201-informe.json")
        self.assertEqual(set(ind[0]), {"archivo", "fecha", "hora", "funcion"})   # el índice no revela resultados
    def test_dos_informes_del_mismo_minuto_con_distinta_etiqueta_no_se_pisan(self):
        d = tempfile.mkdtemp(); k = generar.derivar("una clave larga de prueba", generar.cargar_meta(d))
        a = generar.guardar("backtest", self.informe("12:01:10"), k, d, etiqueta="Ruptura · Trailing 15% + stop de ruptura")
        b = generar.guardar("backtest", self.informe("12:01:40"), k, d, etiqueta="Ruptura · Solo trailing 15%")
        self.assertNotEqual(a, b)
        self.assertEqual(a, "2026-10-05-1201-backtest-ruptura-trailing-15-stop-de-ruptura.json")
        ind = json.load(open(os.path.join(d, "indice.json"), encoding="utf-8"))
        self.assertEqual(len(ind), 2)
        self.assertTrue(all(os.path.exists(os.path.join(d, e["archivo"])) for e in ind))
        env_a = json.load(open(os.path.join(d, a), encoding="utf-8")); env_b = json.load(open(os.path.join(d, b), encoding="utf-8"))
        self.assertNotEqual(env_a["ct"], env_b["ct"])
        # sin etiqueta el nombre es el de siempre
        self.assertEqual(generar.guardar("informe", self.informe("12:01:10"), k, d), "2026-10-05-1201-informe.json")


if __name__ == "__main__":
    unittest.main(verbosity=1)
