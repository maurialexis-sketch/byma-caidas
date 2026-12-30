"""
generar.py — Funciones compartidas por todos los informes: cifrado, guardado en docs/data con su índice, y «¿esta rueda ya tiene lista?».

Antes también corría las funciones COMPRA (12:00) y VENTA (15:50); se quitaron el 30/12/2026 a pedido del dueño (ya no las usaba).

El informe se cifra (AES-256-GCM, clave derivada de CLAVE_ACCESO con PBKDF2-SHA256, 600.000 vueltas). Lo que queda
publicado en Pages es ilegible sin la clave; la página lo descifra en el celular y la clave nunca sale de ahí.
"""
import base64, hashlib, json, os, re, unicodedata
from datetime import date

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

CARPETA = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(CARPETA, "docs", "data")
ITERACIONES = 600_000
MIN_CLAVE = 12


def b64(b):
    return base64.b64encode(b).decode()


# ---------------------------------------------------------------- cifrado

def cargar_meta(carpeta=DATOS):
    """Parámetros públicos de la derivación (sal + vueltas). La sal se crea una vez y se reutiliza."""
    ruta = os.path.join(carpeta, "meta.json")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    os.makedirs(carpeta, exist_ok=True)
    meta = {"v": 1, "salt": b64(os.urandom(16)), "iter": ITERACIONES}
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(meta, f)
    return meta


def derivar(clave, meta):
    return hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), base64.b64decode(meta["salt"]), meta["iter"], 32)


def cifrar(obj, key):
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode("utf-8"), None)   # ct incluye la etiqueta
    return {"v": 1, "iv": b64(iv), "ct": b64(ct)}


def descifrar(envoltorio, key):
    return json.loads(AESGCM(key).decrypt(base64.b64decode(envoltorio["iv"]), base64.b64decode(envoltorio["ct"]), None))


# ---------------------------------------------------------------- publicación

def guardar(fn, r, key, carpeta=DATOS, etiqueta=None):
    """Escribe el informe cifrado y suma la entrada al índice (que solo dice fecha, hora y archivo)."""
    ahora = r["contexto"]["hora_mercado"]                      # 2026-10-05T12:01:10-03:00
    fecha, hora = ahora[:10], ahora[11:16]
    archivo = f"{fecha}-{hora.replace(':', '')}-{fn}.json"
    if etiqueta:   # dos informes de la misma función en el mismo minuto (p. ej. dos variantes) no pueden pisarse el archivo
        archivo = archivo.replace(".json", "-" + re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", etiqueta).encode("ascii", "ignore").decode().lower()).strip("-") + ".json")
    os.makedirs(carpeta, exist_ok=True)
    with open(os.path.join(carpeta, archivo), "w", encoding="utf-8") as f:
        json.dump(cifrar(r, key), f)
    ruta = os.path.join(carpeta, "indice.json")
    indice = []
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8") as f:
            indice = json.load(f)
    entrada = {"archivo": archivo, "fecha": fecha, "hora": hora, "funcion": fn}
    if etiqueta:
        entrada["etiqueta"] = etiqueta                           # p. ej. qué variante del backtest es (no revela resultados)
    indice = [e for e in indice if e["archivo"] != archivo] + [entrada]
    indice.sort(key=lambda e: (e["fecha"], e["hora"]), reverse=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(indice, f, ensure_ascii=False)
    return archivo


def rueda_ya_publicada(fn, esperada, key, carpeta=None, revisar=6):
    """¿Alguno de los últimos informes programados de la función 'fn' (no los salteos) ya es de la rueda 'esperada' o de una posterior?
    Lo usan las corridas programadas (la de la tarde y la pasada de madrugada) para no volver a publicar ni a mandar por mail una rueda que ya tiene lista.
    Se mira la fecha de los datos dentro del informe (descifrado con la clave de la corrida), no la del archivo: una corrida de la noche puede haber salido con la rueda anterior.
    Una corrida manual no cuenta (pudo correr con otros parámetros): la programada sale igual."""
    carpeta = carpeta or DATOS
    ruta = os.path.join(carpeta, "indice.json")
    if not os.path.exists(ruta):
        return False
    with open(ruta, encoding="utf-8") as f:
        indice = json.load(f)
    propios = [e for e in indice if e.get("funcion") == fn and not e.get("etiqueta")][:revisar]          # el índice está de más nuevo a más viejo
    for e in propios:
        try:
            with open(os.path.join(carpeta, e["archivo"]), encoding="utf-8") as f:
                r = descifrar(json.load(f), key)
        except Exception:
            continue                                                                                      # uno que no se puede leer no cuenta como publicado
        if (r.get("contexto") or {}).get("origen", "programada") != "programada":
            continue
        fecha = r.get("fecha_datos")
        if fecha and date.fromisoformat(fecha) >= esperada:
            return True
    return False
