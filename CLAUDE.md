# Caídas BYMA — guía para Claude Code

Herramienta de análisis de acciones y CEDEARs de BYMA en pesos. Corre en GitHub Actions y se publica en GitHub Pages (`docs/`), con los informes **cifrados**. El README tiene el detalle de cada estrategia.

## Reglas de trabajo (las pidió el dueño del proyecto)
- **Una sola cosa por experimento.** No optimizar parámetros para que un resultado salga bien. Mostrar los datos honestos, incluso cuando la estrategia pierde o no le gana al índice.
- **Toda estrategia se compara contra la vara** (Merval para acciones, S&P 500 en pesos para CEDEARs; en universo mixto, el mayor) y con los costos de siempre (≈0,70% por lado). Informar siempre cantidad de operaciones y el resultado sin las 3 mejores.
- **No bajar un filtro para llenar una lista.** Si nada cumple, la página lo dice.
- **Nunca pedir ni escribir la clave de acceso en el chat, en el código, en commits ni en logs.** Vive solo en el secreto `CLAVE_ACCESO` de GitHub. No imprimir tickers ni resultados de los informes en los logs de Actions (el repositorio es público; el contenido de los informes está cifrado a propósito).
- No subir informes descifrados ni archivos de prueba (`--solo-claro`) al repositorio.
- La copia en claro por mail (`correo.py`, secretos `GMAIL_USUARIO` y `GMAIL_CLAVE_APP`) sale **solo** por mail: nunca escribirla en el repositorio ni en los logs; si falla, se avisa con el tipo de error y la corrida sigue.
- Las cifras y los nombres de papeles de los informes son datos de BYMA con ~20 min de atraso; BYMA entrega como máximo ~2 años de histórico.

## Cómo está armado
- `conector.py`, `config.py`: acceso a BYMA. `fuente_respaldo.py`: si BYMA no responde al pedir el universo, esa corrida usa data912 + Yahoo (se avisa en el informe; ver README). `backtest.py`: motor de backtest. Estrategias: `ruptura.py`, `grilla.py`, `escalonada.py`, `bollinger.py`.
- `indicadores.py` + `config_indicadores.json`: medias móviles y Bollinger (los períodos NO van escritos en el código).
- `osciladores.py` + `config_osciladores.json`: Williams %R y Ultimate Oscillator con su lectura (sobrecompra/sobreventa/neutral) en la ficha de los tres sistemas; solo información, no filtran. Candidatos los lleva por `indicadores.de_papel`; San Marino y Saint Marino Dólar por `macd._fila`.
- `informe.py` / `generar_informe.py`: informe de candidatos. `generar_backtest.py`: todas las variantes de backtest.
- `parametros.py` + `parametros.json`: parámetros editables del informe y de Bollinger (se guardan al correr).
- `docs/index.html`: la página (un solo archivo, JS sin librerías, tiene que verse bien en celular). `docs/data/`: informes cifrados.
- Workflows en `.github/workflows/`: `informe.yml` (a demanda y L-V 18:00), `sanmarino.yml` (a demanda y L-V 18:20), `backtest.yml` (a demanda), `caidas.yml` (compra/venta). Guardan con `publicar_cambios.sh`.
- Pestaña SAN MARINO (MACD a punto de cruzar, solo CEDEARs): `macd.py` + `config_macd.json` (valores de fábrica) + `parametros_macd.py`/`parametros_macd.json` (editables) + `generar_sanmarino.py`. Dos listados: 1 «a punto de cruzar» y 2 «despegó» (cruce reciente + Vortex, `macd.listado2`/`macd.vortex`; su backtest está en `sanmarino_bt.py`, variante `sanmarino_listado2` de `generar_backtest.py`; usa `macd.etapas_listado2`, la misma regla que el listado). Tiene su propio informe (`funcion` = `sanmarino`), su panel de parámetros en la página (`PDEF_SM`) y sus pruebas (`tests_macd.py`); una falla ahí no debe tocar CANDIDATOS.
- Pestaña SAINT MARINO DÓLAR: el mismo análisis sobre el gráfico de Nueva York (Yahoo, en US$) de los CEDEARs en dólares de Bull Market (`cedears_dolar.json`, del PDF del dueño): `fuente_ny.py` + `generar_sanmarino_dolar.py` + `parametros_macd_dolar.py`/`parametros_macd_dolar.json` + `sanmarinodolar.yml`; funcion `sanmarinodolar`, `moneda` «USD». No usa BYMA. Pruebas: `tests_dolar.py`.

## Antes de dar algo por terminado
1. Correr **todas** las pruebas, una por una (`python <nombre>.py`):
   `tests_publicar`, `tests_indicadores`, `tests_parametros`, `tests_bollinger`, `tests_escalonada`, `tests_informe`, `tests_backtest`, `tests_ruptura`, `tests_indices`, `tests_sectores`, `tests_macd`, `tests_sanmarino_bt`, `tests_dolar`, `tests_respaldo`, `tests_correo` y `tests`. Deben pasar todas.
2. Si se toca `docs/index.html`, revisar que el JS no tenga errores de sintaxis y que se vea bien en pantalla de celular.
3. Si se agrega un parámetro editable: `parametros.py` es la fuente; la página repite sus valores y una prueba verifica que coincidan. GitHub permite **10 entradas como máximo** en un workflow manual (en el informe de candidatos ya están usadas: se agrupan en `bb_otros`; en `sanmarino.yml` también son 10: para agregar otra hay que agrupar).
4. Actualizar el README con lo que cambió y por qué.

## Cosas que ya nos mordieron
- Un nombre de archivo o ticker no puede pisar a otro: los informes llevan fecha, hora y función en el nombre.
- Dos workflows lanzados juntos chocan en `indice.json`: por eso se guarda con `publicar_cambios.sh` (fusiona el índice y falla en voz alta si no puede).
- Los saltos de precio de razón entera (2:1, 3:1) se tratan como splits en `Papel`: cuidado con los datos de prueba.
- Si una lógica no da lo que el dueño espera (por ejemplo un papel que "debería" aparecer), mostrar día por día por qué, no forzar la regla.
- En `generar_informe.py` la variable `clave` es la contraseña de cifrado: no usarla como variable de bucle ni reasignarla (el 14/11 un `for clave, ...` hizo que dos informes se cifraran con la palabra 'lista2' y nadie pudiera abrirlos). Una prueba en `tests_informe.py` lo vigila. `verificar_informes.py` (workflow «Verificar informes») dice qué informes publicados abre la clave guardada en GitHub, sin imprimir contenido.
- En `generar_sanmarino.py` la contraseña de cifrado se llama `contrasena` (no `clave`) y una prueba verifica que se asigna una sola vez. Un histograma de MACD de «cero» con ruido de punto flotante (precio en línea recta) no cuenta como «debajo de la señal» (`EPS` en `macd.py`).
- `fuente_respaldo.py` no puede importar `conector` ni `backtest` (backtest importa conector: import circular). Con el respaldo no hay panel de BYMA: los generadores no arman la vela de hoy y el informe lleva el aviso de fuente.
- GitHub atrasa las corridas programadas horas (a veces pasada la medianoche): `generar_informe.rueda_esperada` (y `fuente_ny.rueda_esperada_ny`) decide qué rueda informa una corrida programada según la hora: fuera de un día hábil con la rueda cerrada, la rueda hábil anterior (también con la rueda en curso, desde el 15/12/2026). No volver a salteo por «hora» sin pasar por esa función.
- Saint Marino Dólar: el piso de operable de fábrica es US$ 20 mil (`config_macd_dolar.json`), el mismo que eligió el dueño; si la fábrica difiere de lo elegido, una corrida manual desde la página puede volver a guardar el valor de fábrica.
- Saint Marino Dólar: la página manda al workflow solo los valores que la persona cambió en el formulario (`TOCADOS_SD`); los demás van vacíos (= el guardado). No volver a mandar todos: el formulario se llena con los del último informe y una corrida desde la página volvía a guardar un valor viejo (pasó el 13/12 y el 16/12 con el piso de 100 mil).
- Saint Marino Dólar tiene una segunda pasada a la mañana (`--repaso`, cron `0 11 * * 2-6`): Yahoo a veces no tiene la rueda del día a la noche. Decide por la fecha de los datos de los últimos informes (`rueda_ya_publicada`), no por la del archivo, y nunca publica salteos.
- `backtest.yml` ya tiene las 10 entradas de GitHub: la variante `sanmarino_listado2` no puede tener parámetros propios; usa los guardados de San Marino. En el backtest el MACD se lee con `macd.estado_en` sobre la serie completa: no recalcular `macd.estado` en cada rueda (es cuadrático).
- El despliegue de la página (`actions/deploy-pages`) falla a veces por un error de GitHub («Fetching artifact metadata failed»): el informe queda guardado pero la página no lo muestra. Todos los workflows lo reintentan una vez (`tests_respaldo.py` lo vigila). Si aun así falla: Actions → la corrida → «Re-run failed jobs».
- Saint Marino Dólar: el calendario es el de Nueva York (`fuente_ny.rueda_esperada_ny`), no el de Argentina. `cedears_dolar.json` se armó verificando cada ticker contra Yahoo (17 correcciones a mano, ver README): si se agrega un CEDEAR, verificar que el ticker de Yahoo sea la MISMA empresa (cuatro daban otra: ALA, BBDC, TEN, TXR). `workflows` con 10 entradas: el de esta pantalla también está en el tope.
- El backtest de Saint Marino Dólar (`generar_backtest_dolar.py`, workflow `backtestdolar.yml`, sin entradas) reutiliza `sanmarino_bt` con `parametros(dolar=True)` (capital US$ 100.000, sin filtro de liquidez) y `generar_backtest.comparacion_sanmarino`. `gb.resumen(res, clave, p)` necesita el `p` de la corrida (capital y costos); no volver a usar `bt.PARAMS` ahí.
- El acercamiento promedio al cruce del listado 1 (`vel_prom_pct`, `ruedas_al_cruce_prom`, `velocidad_ruedas` en `config_macd.json`) es solo información: no filtra ni ordena. `estado_en` lee `velocidad_ruedas` una vez (`macd._velocidad_ruedas`), no en cada rueda.
- El listado 3 «en curso» (`macd.listado3`) está en San Marino y en Saint Marino Dólar: papeles con el MACD sobre la señal y un cruce hacia arriba a la vista, hasta que el MACD cruza hacia abajo. Es seguimiento, no entrada; no filtra por ruedas, separación ni Vortex. Los informes viejos no traen `lista3` y la página no la dibuja.
