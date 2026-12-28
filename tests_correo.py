"""Pruebas de la copia en claro por mail (correo.py), sin mandar nada de verdad:  python tests_correo.py"""
import contextlib, io, json, os, re, unittest

import correo

AQUI = os.path.dirname(os.path.abspath(__file__))
ENTORNO = {"GMAIL_USUARIO": "dueno@example.com", "GMAIL_CLAVE_APP": "abcd efgh ijkl mnop"}


def candidatos(**extra):
    return {"funcion": "informe", "fecha_datos": "2026-12-10", "generado": "2026-12-11T07:50:00-03:00", "contexto": {"origen": "programada"},
            "aviso": "Filtro objetivo.", "candidatos": [
                {"ticker": "ZZZ1", "senal": "REBOTE", "precio": 100.0, "soporte": 95.0, "resistencia": 120.0, "rr": 3.4, "recorrido_pct": 20.0, "monto_millones": 1500.0, "empresa": "Prueba"},
                {"ticker": "ZZZ2", "senal": "BOLLINGER", "precio": 50.0, "soporte": 47.0, "resistencia": 58.0, "rr": 2.7, "recorrido_pct": 16.0, "monto_millones": 2000.0, "empresa": "Otra"}],
            "mas_candidatos": 0, "listas_bollinger": {"lista1": [], "lista2": [{"ticker": "ZZZ3", "precio": 10.0, "operable": True, "monto5_millones": 1200.0, "empresa": "Tres"}]},
            "avisos": ["Un aviso."], **extra}


def macd(funcion="sanmarino"):
    fila = {"ticker": "QQQ1", "precio": 30.0, "hist_pct": -0.2, "dias_subiendo": 3, "ruedas_al_cruce": 1.5, "vel_prom_pct": 0.01, "ruedas_al_cruce_prom": 12.5, "ruedas_desde_cruce": None, "vortex_alcista": True,
            "operable": False, "monto_dia_millones": 0.25, "empresa": "Cuatro", "linea_d": "QQQ1D"}
    return {"funcion": funcion, "fecha_datos": "2026-12-10", "generado": "2026-12-11T08:05:00-03:00", "contexto": {"origen": "programada"},
            "lista": [fila], "lista2": [], "mensaje2": "Hoy ninguno despegó", "lista3": [{**fila, "ruedas_desde_cruce": 4}], "avisos": []}


class SmtpFalso:
    enviados, logins = [], []

    def __init__(self, falla=None):
        self.falla = falla

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, c):
        if self.falla:
            raise self.falla
        SmtpFalso.logins.append((u, c))

    def send_message(self, m):
        SmtpFalso.enviados.append(m)


class Asunto(unittest.TestCase):
    def test_asunto_fijo_por_sistema_con_la_fecha_de_la_rueda(self):
        self.assertEqual(correo.asunto(candidatos()), "Caídas BYMA | Candidatos | 2026-12-10")
        self.assertEqual(correo.asunto(macd()), "Caídas BYMA | San Marino | 2026-12-10")
        self.assertEqual(correo.asunto(macd("sanmarinodolar")), "Caídas BYMA | Saint Marino Dolar | 2026-12-10")

    def test_un_salteo_lo_dice_en_el_asunto_y_el_cuerpo(self):
        out = {"funcion": "sanmarino", "salteado": True, "motivo": "hoy no hubo rueda", "generado": "2026-12-08T18:20:00-03:00", "fecha_datos": None}
        self.assertEqual(correo.asunto(out), "Caídas BYMA | San Marino | 2026-12-08 | SALTEADO")
        self.assertIn("hoy no hubo rueda", correo.cuerpo(out))


class Cuerpo(unittest.TestCase):
    def test_candidatos_lleva_niveles_y_stop_segun_la_senal(self):
        c = correo.cuerpo(candidatos())
        self.assertIn("ZZZ1 | REBOTE | 100 | 95 | 120 | 94.05 | 3.4 | 20 | 1500 | - | - | Prueba", c)   # stop = soporte − 1%; sin osciladores (informe anterior): «-»
        self.assertIn("ZZZ2 | BOLLINGER | 50 | 47 | 58 | 47 |", c)                             # Bollinger: el stop es la banda inferior
        self.assertIn("ZZZ3", c)
        self.assertIn("Un aviso.", c)

    def test_los_osciladores_van_con_valor_y_lectura_en_los_tres_sistemas(self):
        osc = {"williams_r": -12.4, "williams_r_lectura": "sobrecompra", "ultimate_osc": None, "ultimate_osc_lectura": None}
        out = candidatos()
        out["candidatos"][0]["indicadores"] = dict(osc)
        out["indicadores"] = {"columnas": ["ticker", "williams_r", "williams_r_lectura", "ultimate_osc", "ultimate_osc_lectura"], "filas": [["ZZZ3", -85.0, "sobreventa", 25.5, "sobreventa"]]}
        c = correo.cuerpo(out)
        self.assertIn("williams %R | ultimate osc.", c)
        self.assertIn("| 1500 | -12.4 sobrecompra | sin datos | Prueba", c)                  # candidatos: lo que falta dice «sin datos»
        self.assertIn("ZZZ3 | 10 | si | 1200 | -85 sobreventa | 25.5 sobreventa | Tres", c)    # listados de Bollinger: de la tabla de indicadores
        for f in ("sanmarino", "sanmarinodolar"):
            m = macd(f)
            m["lista"][0].update({"williams_r": -50.0, "williams_r_lectura": "neutral", "ultimate_osc": 71.2, "ultimate_osc_lectura": "sobrecompra"})
            self.assertIn("QQQ1 | 30 | -0.2 | 3 | 1.5 | 0.01 | 12.5 | -50 neutral | 71.2 sobrecompra |", correo.cuerpo(m))

    def test_sin_candidatos_dice_el_mensaje_de_la_pagina(self):
        c = correo.cuerpo(candidatos(candidatos=[], mensaje="Hoy ningún papel cumple todos los filtros"))
        self.assertIn("CANDIDATOS (0)", c)
        self.assertIn("Hoy ningún papel cumple todos los filtros", c)

    def test_macd_tres_listados_y_en_dolares_la_linea_d(self):
        c = correo.cuerpo(macd())
        self.assertIn("LISTADO 1, a punto de cruzar (1)", c)
        self.assertIn("Hoy ninguno despegó", c)
        self.assertIn("LISTADO 3, en curso (1)", c)
        self.assertNotIn("QQQ1D", c)
        d = correo.cuerpo(macd("sanmarinodolar"))
        self.assertIn("QQQ1D", d)
        self.assertIn("| 250 |", d)                                                           # US$ 0,25 M = 250 miles

    def test_adjunta_el_informe_completo(self):
        m = correo.armar_mensaje(candidatos(), "dueno@example.com")
        adj = [p for p in m.iter_attachments()]
        self.assertEqual(adj[0].get_filename(), "informe-2026-12-10.json")
        self.assertEqual(json.loads(adj[0].get_content())["candidatos"][0]["ticker"], "ZZZ1")


class Envio(unittest.TestCase):
    def setUp(self):
        SmtpFalso.enviados.clear()
        SmtpFalso.logins.clear()

    def correr(self, out, entorno, smtp=None):
        logs, salida = [], io.StringIO()
        with contextlib.redirect_stdout(salida):
            ok = correo.enviar(out, logs.append, entorno, smtp)
        return ok, "\n".join(logs) + salida.getvalue()

    def test_sin_secretos_no_manda_y_no_falla(self):
        ok, log = self.correr(candidatos(), {})
        self.assertFalse(ok)
        self.assertEqual(SmtpFalso.enviados, [])

    def test_manda_a_la_misma_cuenta_y_saca_los_espacios_de_la_clave(self):
        ok, log = self.correr(candidatos(), ENTORNO, SmtpFalso)
        self.assertTrue(ok)
        self.assertEqual(SmtpFalso.logins, [("dueno@example.com", "abcdefghijklmnop")])
        m = SmtpFalso.enviados[0]
        self.assertEqual((m["To"], m["From"]), ("dueno@example.com", "dueno@example.com"))

    def test_el_log_nunca_lleva_papeles_ni_la_direccion(self):
        for falla in (None, OSError("conexión rechazada para dueno@example.com con ZZZ1")):
            ok, log = self.correr(candidatos(), ENTORNO, (lambda f=falla: SmtpFalso(f)))
            self.assertEqual(ok, falla is None)
            for prohibido in ("ZZZ1", "ZZZ2", "ZZZ3", "dueno@example.com", "abcd"):
                self.assertNotIn(prohibido, log)

    def test_los_generadores_mandan_despues_de_guardar_cifrado_y_nunca_en_solo_claro(self):
        for nombre in ("generar_informe.py", "generar_sanmarino.py", "generar_sanmarino_dolar.py"):
            with open(os.path.join(AQUI, nombre), encoding="utf-8") as f:
                codigo = f.read()
            self.assertEqual(codigo.count("correo.enviar(out, gb.log)"), 2, nombre)       # el informe y el aviso de salteo
            for bloque in re.findall(r"if a\.solo_claro:\n(.*?)\n\s+else:", codigo, re.S):
                self.assertNotIn("correo.enviar", bloque, nombre)

    def test_los_workflows_pasan_los_secretos_del_correo(self):
        for nombre in ("informe.yml", "sanmarino.yml", "sanmarinodolar.yml", "williams.yml", "madrugada.yml"):
            with open(os.path.join(AQUI, ".github", "workflows", nombre), encoding="utf-8") as f:
                w = f.read()
            self.assertIn("GMAIL_USUARIO: ${{ secrets.GMAIL_USUARIO }}", w, nombre)
            self.assertIn("GMAIL_CLAVE_APP: ${{ secrets.GMAIL_CLAVE_APP }}", w, nombre)


if __name__ == "__main__":
    unittest.main()
