# Caídas BYMA en GitHub (Actions + Pages)

Corre solo en GitHub, sin tu PC: trabajos programados arman los informes de CANDIDATOS, SAN MARINO, SAINT MARINO DÓLAR y WILLIAMS,
**cifran** cada informe con tu clave y lo publican en una página que abrís desde el celular y podés instalar como app.

- **Pantallas COMPRA 12:00 y VENTA 15:50: quitadas el 30/12/2026** a pedido del dueño (eran la estrategia de caídas del panel líder, que ya no usaba).
  Se borraron el workflow `caidas.yml` (las corridas de las 12:00 y las 15:50), `caidas.py` y las dos pestañas de la página. `generar.py` se queda:
  sus funciones de cifrado, guardado e índice las usan todos los informes. Los informes viejos de compra siguen en `docs/data` (cifrados) como historial; la página ya no los muestra.
- **Hora de mercado**: `reloj.py` toma la mediana de Cloudflare, Google, Microsoft y BYMA. No usa el reloj del servidor.
- **Historial**: cada informe queda guardado (cifrado) en `docs/data`, con su fecha y hora. La página tiene un selector.

## Puesta en marcha (una sola vez)
1. Subir esta carpeta a un repositorio **público** de GitHub (Pages gratis lo exige).
2. Settings → Pages → *Source*: **GitHub Actions**.
3. Settings → Secrets and variables → Actions → **New repository secret**: nombre `CLAVE_ACCESO`, valor = tu clave
   (**mínimo 12 caracteres; usá una frase larga**, ver "Seguridad"). O desde una terminal: `gh secret set CLAVE_ACCESO`.
4. Actions → *Informe diario* → **Run workflow** para generar el primer informe y publicar la página.
5. En el celular (Chrome): abrir `https://TU-USUARIO.github.io/NOMBRE-DEL-REPO/`, escribir la clave, menú ⋮ →
   **Instalar app** / *Agregar a la pantalla de inicio*. La clave queda derivada en ese dispositivo; "Cerrar sesión" la borra.

## Copia en claro por mail (CANDIDATOS, SAN MARINO, SAINT MARINO DÓLAR, WILLIAMS, BOLLINGER LATERAL)
Cada corrida de esas cinco pestañas, además de publicar el informe cifrado, manda una copia **en claro** al Gmail del dueño (`correo.py`).
Sirve para que otra herramienta (por ejemplo un asistente con acceso a ese Gmail) lea las listas sin la clave de la página.
- **Va solo por mail.** La copia en claro nunca se escribe en el repositorio ni en los logs de Actions (el repositorio es público). Si el envío
  falla, la corrida sigue: el informe ya quedó guardado cifrado y Actions muestra un aviso con el tipo de error, sin contenido.
- **Asunto fijo**: `Caídas BYMA | Candidatos | AAAA-MM-DD`, `Caídas BYMA | San Marino | AAAA-MM-DD`, `Caídas BYMA | Saint Marino Dolar | AAAA-MM-DD`
  (la fecha es la de la rueda informada; un día salteado agrega `| SALTEADO` y el motivo).
- **Cuerpo**: una tabla por listado, una fila por papel, columnas separadas por ` | `. CANDIDATOS: papel, señal, precio (entrada al cierre), soporte,
  objetivo (resistencia), stop (soporte − 1%; en BOLLINGER, la banda inferior), R/B, recorrido %, liquidez, y los dos listados de Bollinger.
  SAN MARINO y SAINT MARINO DÓLAR: los tres listados del MACD (histograma, ruedas, Vortex, operable, monto del día). Adjunto: el informe completo en JSON.
- **Puesta en marcha** (Settings → Secrets and variables → Actions → *New repository secret*):
  - `GMAIL_USUARIO`: la dirección de Gmail (manda y recibe: el mail va a la misma cuenta).
  - `GMAIL_CLAVE_APP`: una *contraseña de aplicación* de esa cuenta (myaccount.google.com/apppasswords; exige la verificación en dos pasos).
    No es la contraseña de Gmail y se puede revocar sola sin tocar la cuenta.
  Sin esos dos secretos no se manda nada y todo funciona como antes.
- **Límite real**: quien tenga acceso a ese Gmail ve las listas sin la clave. La contraseña de aplicación solo sirve para mandar/leer mail de esa cuenta: si se filtra, se revoca.

## Cómo funciona el horario
GitHub atrasa los trabajos programados (a veces horas). Cada sistema decide qué rueda informa con `generar_informe.rueda_esperada`
(o `fuente_ny.rueda_esperada_ny`) y el repaso de madrugada completa la que falte. Lunes a viernes; los feriados salen de `feriados.json` (ver «Feriados y ruedas cortas»).
El botón del pie de la página ("Correr ahora") abre GitHub para lanzar una corrida a mano.

### Feriados y ruedas cortas: `feriados.json` (28/12/2026)
- **Por qué**: sin calendario, un feriado parecía una rueda faltante. El 25/12/2026 Saint Marino Dólar salió SALTEADO («Hoy 25/12 no hay datos de la rueda de Nueva York»),
  Williams también y el 26/12 marcó ATRASADA la rueda de Nueva York; la manual del 27/12 avisó que faltaba la del 25. Y el 24/12 (rueda corta de BYMA, hasta las 15:00)
  Candidatos y San Marino salieron SALTEADO por «la rueda de hoy parece incompleta» (monto mediano bajo).
- **Qué es**: `feriados.json` lista, para `byma` y `nueva_york`, los `feriados` (no hay rueda) y las `ruedas_cortas` (hay rueda, corta o con poco movimiento),
  fecha `AAAA-MM-DD` y un texto. Cubre 2026 y 2027 (`_cubre_hasta`); `_pendientes_2027` dice qué falta confirmar (el 20/11 que cae sábado, los días turísticos, 24 y 31/12/2027).
  Fuentes: calendario bursátil de BYMA (2026), feriados nacionales 2027 y el calendario de la NYSE 2026-2028. Lo lee `calendario.py`.
- **Qué cambia**: `generar_informe.rueda_esperada` y `fuente_ny.rueda_esperada_ny` saltan los feriados (un feriado no se espera, no da salteo ni ATRASADA; la rueda esperada es la
  hábil anterior). Lo usan los cuatro sistemas y el repaso de madrugada. En una **rueda corta** de BYMA el monto bajo no saltea: la lista sale con un aviso. En Nueva York
  (sin chequeo de monto) solo se avisa. Un informe de un día feriado dice «Hoy no hay rueda (feriado): el informe es de la rueda del …» en vez de «llegó con atraso».
  La liquidez de las líneas D en un feriado usa la rueda anterior (no la foto del día).
- **Qué no cambia**: reglas de los sistemas, filtros y pisos de liquidez. Una rueda normal con monto muy bajo se sigue salteando.
- **Cómo editarlo**: agregar la fecha con su texto. Ante la duda, **no** poner un día como feriado: si figura como feriado y hubo rueda, esa lista no sale (la programada
  espera la rueda anterior, que ya está publicada). Si el archivo queda mal escrito, las corridas no fallan: usan solo lunes a viernes y lo anotan en la corrida.
  Desde 45 días antes de `_cubre_hasta`, el informe diario deja una anotación en Actions para cargar el año siguiente. Pruebas: `tests_calendario.py`.

### Listas en el mail antes de las 7:30: «Repaso de madrugada» (28/12/2026)
Pedido del dueño: tener las cuatro listas (Candidatos, San Marino, Saint Marino Dólar y Williams) de la última rueda cerrada en el mail a las 7:30, para trabajar con ellas
(la mesa las lee a las 7:17). Lo que pasaba: GitHub atrasa las corridas programadas de este repositorio **entre 4 y 7 horas** (diciembre de 2026: la de las 18:00 llegó entre
las 21:40 y las 23:30; la segunda pasada de Saint Marino Dólar de las 08:00 llegó entre las 13:40 y las 14:50). Saint Marino Dólar salió SALTEADO a la noche el 22, el 23 y el
24/12 (Yahoo todavía no tenía la rueda) y la lista real recién llegó a las 13:27, 14:33 y 14:29 del día siguiente.

Qué cambió:
- Workflow nuevo **`madrugada.yml`** («Repaso de madrugada»), cron `7 1,3,5,7,9 * * 2-6`: cinco pasadas por noche (22:07, 00:07, 02:07, 04:07 y 06:07 de Argentina si GitHub
  las larga a horario; con el atraso de siempre, alguna cae entre la madrugada y las 7:00). Corre los cuatro sistemas con `--programado --repaso`, uno detrás de otro
  (cada uno en su paso: si uno falla, los demás corren igual).
- `--repaso` ahora existe en los cuatro (antes solo Saint Marino Dólar y Williams). Si la rueda que corresponde ya tiene lista, **no hace nada** (ni informe, ni salteo, ni
  mail); si no la tiene (la de la tarde salió SALTEADO o GitHub no la corrió), la publica y la manda por mail con el aviso «Segunda pasada de madrugada»; si la fuente sigue
  sin la rueda (feriado, o todavía no la publicó), no publica nada y lo intenta la pasada siguiente.
- **Criterio para no duplicar mails**: toda corrida programada (la de la tarde y las de madrugada) mira primero si la rueda ya tiene lista programada
  (`generar.rueda_ya_publicada`, por la fecha de los datos dentro de los últimos informes, no por la del archivo; los salteos no cuentan). Si ya la tiene, no la vuelve a
  publicar ni a mandar. Una corrida manual no cuenta (pudo correr con otros parámetros), así que la programada sale igual. Williams cuenta como publicada solo si los tres
  grupos están al día: si a la noche salió con Nueva York atrasada, la de madrugada la vuelve a mandar completa.
- Se sacaron las segundas pasadas de las 08:00 (Saint Marino Dólar) y 08:30 (Williams): las reemplaza el repaso de madrugada. Los horarios de la tarde no cambian.
- No cambia ninguna regla, filtro ni umbral de los sistemas.

Riesgo que queda: el atraso de GitHub no se controla desde acá. Si un día atrasa más de lo habitual (a principios de diciembre llegó a 10-14 horas) o Yahoo tarda en publicar
la rueda de Nueva York, puede que ninguna pasada caiga antes de las 7:30; la lista llega igual, más tarde, con la siguiente pasada. Cómo verlo: Actions → «Repaso de madrugada»
(hora de cada corrida y, en el registro, «ya tiene lista» o «Segunda pasada: …» con el motivo).

## Seguridad: qué es público y qué no
- **Público**: el código (reglas y umbrales incluidos), el calendario de corridas, y los archivos cifrados de `docs/data`
  (fecha, hora y nombre de archivo se ven; el contenido no).
- **Privado**: el contenido de los informes. Se cifra con AES-256-GCM; la clave se deriva de `CLAVE_ACCESO` con PBKDF2-SHA256
  (600.000 vueltas) y la descifra el navegador. La clave nunca viaja ni se guarda en texto.
- **Límite real**: como los archivos son públicos, cualquiera puede bajarlos e intentar adivinar la clave offline, sin que
  nada lo frene (un servidor sí podría bloquear intentos). Con una frase larga y aleatoria (5+ palabras o 16+ caracteres) es
  inviable; con una clave corta, no. Los datos de origen son públicos de BYMA, así que lo que se protege es tu selección y tus señales.

## Limitaciones
- **Los precios de BYMA vienen con ~20-25 min de atraso** (datos abiertos).
- **No hay botón "ejecutar" propio**: una página estática no puede correr Python. "Correr ahora" lanza el workflow en GitHub.
- **Feriados**: los que figuran en `feriados.json` (ver «Feriados y ruedas cortas»). Si falta uno, se avisa si el cierre previo del panel no coincide con el histórico en la mayoría de los papeles.
- **Fecha de la vela del panel**: el conector agrega la vela armada con el panel de BYMA con la fecha de la rueda que muestra: hoy en día hábil
  desde las 11:00; si no (fin de semana o madrugada), la última rueda hábil anterior. Si el histórico ya trae esa rueda, no se agrega (no se duplica).
  En un feriado entre semana el panel puede quedar fechado mal.
- **GitHub pausa los programados** si el repositorio está 60 días sin actividad (cada informe es un commit, lo que ayuda,
  pero no está garantizado). Si llega el aviso, se reactiva desde Actions.
- BYMA limita el ritmo (503 intermitentes, más desde la nube): 3 papeles en paralelo con reintentos.

## Backtest de la estrategia base (pestaña BACKTEST)
Se lanza a pedido: Actions → **Backtest** → *Run workflow*. Baja el histórico de ~680 papeles (acciones y CEDEARs en pesos), corre
`backtest.py`, lo compara contra el Merval y publica el resultado cifrado en la misma página, con la misma clave.
- **Reglas fijas** (sin optimizar): entrada al cierre de un día verde en un papel que venía en caída (las mismas ventanas 3,5/5/7%),
  cuyo mínimo tocó un soporte de 8 meses; salida por resistencia de 8 meses, ruptura del soporte (−1%) o 20 ruedas; máximo 2
  posiciones, cada una con la mitad del efectivo libre; liquidez ≥ 1.000 M medida con los datos de cada época. Detalle en `backtest.py`.
- **Costos** (supuestos en `PARAMS`, no los de tu broker): 0,50% de comisión + 0,08% de derechos de mercado + 21% de IVA por lado
  (≈ 0,70% por lado). Impuesto a las ganancias: 0 (verificá tu caso con un contador; acá no está modelado).
- **Salida**: ganancia total ($ y %), profit factor, payoff, max drawdown (% y $), % de ganadoras, cantidad de trades, duración media,
  ganancia media por trade, retorno anual promedio y CAGR; año por año; lista de operaciones; curva de capital contra el Merval.
  Además, dos variantes informativas: 50% del patrimonio por posición y la base sin costos.
- **Límites de los datos**: BYMA entrega 2 años como máximo (se probó pedir más) y los soportes necesitan 8 meses previos, así que el
  tramo operable es de unos 16 meses. BYMA no publica el histórico del S&P MERVAL: se toma de Yahoo Finance (^MERV), cuyo último valor
  coincidió con el de BYMA. El universo son los papeles que cotizan hoy (sesgo de supervivencia) y el piso de 1.000 M es nominal.
- **Variantes** (Actions → Backtest → *Run workflow* → `variante`): `base` es la estrategia original; `filtro_tendencia` agrega UNA
  regla a la entrada: el cierre tiene que estar por encima de su media móvil de 200 ruedas (150 si el papel no tiene 200 de histórico).
  Esa corrida también corre la base con los mismos datos y publica la comparación lado a lado. Con el filtro apagado el motor
  reproduce la base exactamente. Cada corrida queda en el historial de la pestaña con su etiqueta.
- **Estrategia de ruptura al alza** (`ruptura.py`, separada de la de caídas): variante `ruptura`. Entra al cierre cuando un papel líquido, en
  tendencia alcista (cierre sobre su media de 200 ruedas; 150 si no hay 200), cierra por encima de una resistencia de 8 meses que el cierre
  anterior no había superado. Sale si vuelve a **cerrar** por debajo de esa resistencia (sin stop intradiario) o a las 20 ruedas. Misma
  gestión y costos. La corrida también ejecuta la de caídas con los mismos datos y publica la comparación contra el Merval.
- **Ruptura con trailing stop** (variante `ruptura_trailing`): UN solo cambio en la salida. Se reemplazan las 20 ruedas por un trailing del 15%:
  arranca 15% bajo el cierre de entrada, se recalcula cada día como 15% bajo el máximo cierre desde la compra, nunca baja, y se vende cuando el
  cierre lo toca (a ese cierre). Sin límite de días. Dos versiones: con el stop de ruptura como salida adicional, y solo trailing. Publica dos
  informes con la misma comparación contra la ruptura con salida por tiempo, la concentración de la ganancia (¿depende de 3 operaciones?) y la
  sensibilidad a la fecha de inicio. Sin salida por tiempo, las posiciones pueden quedar abiertas meses ocupando los 2 lugares: las abiertas se
  informan aparte y no entran en las métricas de operaciones cerradas.
- **Grilla de la ruptura con solo trailing** (variante `grilla_ruptura`, `grilla.py`): 2/3/5 posiciones (cada una 1/N del patrimonio) cruzado con trailing
  15%/20%, en una sola pasada. Para cada celda mide la estabilidad: simula 17 días de arranque (uno por semana) y muestra la amplitud entre el mejor y el
  peor retorno, el peor arranque, cuántos dan ganancia y cuántos le ganan al Merval del mismo tramo. La más estable es la de menor amplitud (no la de más ganancia).
- **Ruptura con salida escalonada** (variante `ruptura_escalonada`, `escalonada.py`; estrategia NUEVA, no modifica las anteriores): MISMA entrada de la ruptura
  (el generador usa `ruptura.senales_ruptura`, y la corrida verifica que las entradas coincidan con las de la comparación). Salida por tramos sobre el precio de compra,
  evaluada con cierres: 40% de la posición al +10%, otro 40% al +15% y el 20% restante al +20% (un cierre que cruza varios escalones vende todos a ese cierre).
  Stop inicial: cierre a −8% o menos de la compra, antes de tocar el +10%, vende todo lo que quede. Desde el primer cierre en +10% el stop pasa a un trailing de 8%
  bajo el máximo cierre (nunca baja) y reemplaza al inicial. Sin límite de ruedas. Acciones enteras (el 40% se redondea hacia abajo; el último tramo vende el resto).
  Cartera de 3 posiciones de 1/3 del patrimonio; **cada venta parcial paga su costo** (≈0,70% de SU monto; no se modela un mínimo por orden del broker). El simulador
  de cartera por tramos es `escalonada.simular_escalonada` (el de siempre, `bt.simular`, no se tocó; `bt.correr` solo recibió un parámetro opcional `simulador`).
  El informe compara contra la ruptura con solo trailing 15% en 3 posiciones (misma cartera y costos) y contra la vara, y agrega una tabla de «Cuánto pesó la
  comisión» (costos pagados, órdenes, costo por operación completa y efecto sobre el retorno comparando con la misma corrida sin comisiones). Un cierre que cruza el stop
  se vende a ESE cierre, así que una pérdida puede superar el −8% (gaps). Pruebas: `python tests_escalonada.py` (19).
- **Índices de referencia y vara fija** (`indices.py`): el Merval y el S&P 500 se guardan solo como series de referencia, nunca como activos operables
  (no se convierten en papel ni generan señales). En TODO backtest, el índice del mercado correspondiente es la vara a superar: Merval para acciones,
  S&P 500 en pesos para CEDEARs y, en un universo mixto, el de mayor retorno. Si la estrategia no lo supera (empatar tampoco), el informe lo marca en rojo
  ("✗ no supera la vara") en el encabezado, en cada tabla comparativa y en una advertencia. BYMA no publica el histórico de ningún índice: el Merval y el
  S&P 500 en dólares salen de Yahoo Finance (^MERV, ^GSPC) y el **S&P 500 en pesos se aproxima con el CEDEAR SPY** (proxy: sigue al índice y al dólar, pero
  no es el índice). El S&P 500 en dólares se informa solo como dato, no forma la vara (moneda distinta).
- **Sectores** (`sectores.py`, `datos/sectores.json`): cada papel queda etiquetado con grupo (Merval / CEDEAR), sector y, para tecnológicas, subsector
  (IA, computadoras, satélites, otras). La clasificación es manual, está en un JSON editable y hay que revisarla; lo que no está queda 'sin_clasificar'.
  Las otras líneas de una misma empresa (AAPLB es AAPL) se cuentan como una. Filtro: `--grupo`, `--sector`, `--subsector` en `generar_backtest.py`
  (también como entradas del workflow); la vara se ajusta sola al grupo filtrado. `python sectores_resumen.py` cuenta cuántos papeles líquidos hay por sector.
- **Informe diario de candidatos** (`informe.py`, `generar_informe.py`, pestaña CANDIDATOS; workflow *Informe diario*, a demanda y automático): NO es un backtest ni una
  recomendación, es un filtro para decidir mirando el gráfico. Sobre la última rueda cerrada y el universo líquido (monto ≥ 1.000 M) muestra, como máximo 5 y
  ordenados por R/B, los papeles que cumplen TODO: cierre sobre la media de 200 ruedas (150 si no hay 200), señal RUPTURA (cierre sobre una resistencia de
  8 meses que el cierre anterior no había superado) o REBOTE (mínimo sobre un soporte de 8 meses y cierre en verde), recorrido ≥ 10% a la resistencia más
  cercana por encima y R/B ≥ 2 con stop = soporte − 1% (en una ruptura, el soporte es la resistencia recién rota). Arriba va la vara: cuánto rindió en 12 meses
  el índice correcto (S&P 500 en pesos para CEDEARs, Merval para acciones). Si nada cumple, dice «Hoy ningún activo cumple las condiciones»: no se baja
  ningún filtro para llenar la lista. Muestra cuántos pasan cada filtro y, aparte e informativamente, los que tienen señal pero no llegan.
- **Parámetros editables del informe** (`parametros.py`, `parametros.json`): cuatro valores se cambian sin tocar código, desde la pestaña CANDIDATOS (sección
  «Parámetros del informe»): piso de liquidez (monto promedio de 5 ruedas, hoy 1.000 M), largo de la media de tendencia (hoy 200 ruedas; 3/4 de ese largo si el
  papel no tiene tantas), recorrido mínimo a la resistencia (hoy 10%) y R/B mínimo (hoy 2). Cada uno tiene un rango permitido; fuera de rango o con texto
  inválido la corrida NO se hace y no se guarda nada (no se corrige en silencio). **No son editables** (estructura del cálculo de niveles): ventana de 8 meses
  (168 ruedas), 2+ toques, tolerancia 2%, stop = soporte − 1% y las 5 ruedas del monto. Si una corrida sale bien, los valores quedan guardados en
  `parametros.json` y las siguientes (incluida la automática) parten de ahí. Cada informe muestra arriba con qué parámetros se generó (y cuáles cambió).
  Un archivo `parametros.json` roto avisa y frena la corrida; borrándolo se vuelve a los valores de fábrica.
- **Ejecución del informe**: (1) **a demanda**: botón «▶ Correr ahora» en la pestaña CANDIDATOS. Una página estática no puede ejecutar nada, así que el
  botón le pide a GitHub que lance el workflow con los valores del formulario; eso necesita un permiso que se crea UNA vez (token *fine-grained* de ESTE
  repositorio, solo «Actions: Read and write») y se guarda sin cifrar en ese navegador («Cerrar sesión» lo borra). Sin permiso, la misma pantalla explica cómo
  crearlo, y también se puede lanzar a mano en Actions → *Informe diario* → *Run workflow* (ahí están los mismos cuatro valores). (2) **Automático**: lunes a
  viernes a las 18:00 de Argentina (`cron: '0 21 * * 1-5'`, UTC). Esa corrida usa `--programado`: si hoy no hubo rueda (feriado, sin operaciones, BYMA todavía no
  publicó), si BYMA no responde, si respondió menos de la mitad de las especies o si la rueda parece incompleta, **no falla ni publica un informe con datos
  viejos**: guarda un aviso cifrado (aparece en el historial de la pestaña como «SALTEADO», con el motivo y un botón al último informe válido) y deja una
  anotación en la corrida de GitHub. Los feriados de `feriados.json` no se esperan; uno que no figure se detecta porque no hay datos de la rueda del día. En una rueda corta del calendario el monto bajo no saltea (se avisa). Una corrida manual nunca se saltea.
  **Atraso de GitHub (desde el 18/11/2026):** GitHub lanza las corridas programadas con horas de atraso (la de las 18:00 llegó a las 23:42 y a las 00:00 del día siguiente). Antes, una
  corrida que llegaba pasada la medianoche se salteaba por «fuera de la hora de cierre» aunque los datos estuvieran bien (le pasó a la del lunes 16/11). Ahora, si arranca de madrugada
  (antes de las 11:00, cuando todavía no hay rueda en curso), informa la **última rueda hábil anterior** (el lunes o el fin de semana, la del viernes) y el informe lleva un aviso
  «llegó con atraso… el informe es de la rueda del DD/MM». **Desde el 15/12/2026** tampoco se saltea si arranca con la rueda en curso (11:00 a 17:29) o un fin de semana por la tarde: las
  corridas del lunes 14/12 GitHub las lanzó el martes 15/12 entre las 12:09 y las 12:36 y las tres salieron «SALTEADO». Ahora, en cualquier momento que no sea un día hábil con la rueda
  cerrada, informa la última rueda hábil anterior, con el mismo aviso; la vela de hoy, a medias, queda afuera (`corte_de_datos`). Los demás motivos de salteo (sin datos, feriado, BYMA
  incompleto) siguen igual. Está en `generar_informe.rueda_esperada` (la usa también San Marino) y probado en `tests_parametros.py` y `tests_macd.py`.
- **Estrategia de Bandas de Bollinger** (`bollinger.py`; variante `bollinger` del backtest y señal «Bollinger» del informe de CANDIDATOS; una sola detección para las dos).
  Bandas: central = media de `bb_periodo` cierres (20), ± `bb_desvios` desvíos (2). **Entrada** (al cierre; todo junto): (1) la central venía con pendiente negativa y gira a positiva
  `bb_dias` ruedas seguidas (3) subiendo al menos `bb_magnitud_pct` (1%) en esas ruedas; (2) durante la bajada los cierres estaban por debajo de la central; (3) dentro de las últimas
  `bb_ventana` ruedas (10) hay un cruce de abajo hacia arriba; (4) desde ese cruce los cierres quedan encima de la central. Una señal por giro. **Salida** por tramos con cierres (reparto
  1-1-1 editable): tramo 1 en el primer toque de la banda superior, tramo 2 en el segundo (un toque es un episodio: hay que volver a cerrar debajo de la banda para que cuente otro),
  tramo 3 cuando la central gira a pendiente negativa (se vende TODO lo que quede); **stop** (editable, `bb_stop`): cierre bajo la banda inferior vende todo. Misma cartera (3 posiciones de 1/3),
  mismos costos y mismo simulador por tramos que la ruptura escalonada. **Lecturas mías, porque el pedido no las fija**: (a) para que sea una U, la bajada tiene que haber durado al menos
  `bb_dias` ruedas (con un solo día de pendiente negativa casi cualquier subida cuenta como «giro»); por eso la ventana tiene que ser al menos el doble de `bb_dias`; (b) el cruce puede ocurrir con
  la central todavía bajando (la central es una media y gira después que el precio; exigir que los cierres de toda la bajada estén debajo hasta el giro no deja casi ninguna señal);
  (c) «toque» y stop se miden con cierres, no con máximos intradiarios. **Backtest**: recorre todo el historial (las bandas necesitan ~33 ruedas, no 8 meses), **sin filtro de tendencia**; compara
  contra la ruptura con solo trailing 15% (3 posiciones) y contra la vara, y como la ruptura arranca más tarde también muestra la misma Bollinger solo en el período de la ruptura; incluye
  cuánto pesó la comisión, cómo terminaron las operaciones, qué descarta cada condición y la sensibilidad al día de arranque. **CANDIDATOS**: es un tipo más (`BOLLINGER`) con los mismos filtros
  de liquidez, tendencia, recorrido y R/B; el recorrido va hasta la banda superior y el stop es la banda inferior (R/B = (banda sup. − precio) ÷ (precio − banda inf.)). Las señales de hoy que no pasan
  el filtro de tendencia se listan aparte como informativas. Los nueve parámetros (cinco de la entrada, tres pesos de los tramos y el stop) son editables y se guardan en `parametros.json`
  junto con los del informe: en CANDIDATOS desde el formulario, y en el backtest con las entradas `bb_*` del workflow (lo demás va junto: `bb_otros` = `peso1,peso2,peso3,stop,velas_caida,velas_giro`).
  Pruebas: `python tests_bollinger.py` (69).
- **Listados de Bollinger en CANDIDATOS** (`bollinger.estado_listas` / `bollinger.listas`, `informe.listas_bollinger`): dos listados de CEDEARs en pesos, **sin el filtro de liquidez** de
  1.000 M (en caída el volumen baja), con el monto de cada papel (promedio de 5 ruedas, monto y volumen de la última rueda) y la marca **OPERABLE** (monto promedio de 5 ruedas ≥ el piso de
  liquidez editable) o **SOLO SEÑAL**; operables primero. **Listado 1 (en caída)**: al menos `bb_velas_caida` (5) cierres seguidos, terminando en la última rueda, por debajo de la línea central
  (media de `bb_periodo` cierres, 20) y la central con pendiente negativa. **Listado 2 (giro confirmado)**: los últimos `bb_velas_giro` (2) cierres por encima de la central y la central con
  pendiente positiva esas ruedas, solo si antes el papel estuvo en el Listado 1; entre el cambio de pendiente se permiten velas atravesadas por la línea. **Lectura mía**: «antes» = en las
  últimas `bb_periodo` ruedas (sin un límite, un papel que cayó hace un año figuraría como giro para siempre). Una empresa figura una vez. Los papeles que no cotizaron en la última rueda
  (muchos CEDEARs de poco volumen no operan todos los días) no se pueden evaluar y se cuentan aparte. Las velas de los dos listados y el período son editables (formulario de CANDIDATOS; en el
  workflow viajan en `bb_otros` = `peso1,peso2,peso3,stop,velas_caida,velas_giro`; el período en `bb_periodo`). Los listados son filtros, no recomendaciones.
- **Backtest de la estrategia de los dos listados** (variante `bollinger_listas`, `bollinger.senales_listas`): entrada al cierre de la primera rueda en que un CEDEAR está en el Listado 2
  (giro confirmado tras el Listado 1; una señal por episodio de caída, identificado por la última rueda en que estuvo en el Listado 1), con liquidez (monto promedio de 5 ruedas ≥ 1.000 M:
  los listados sacan ese filtro para MOSTRAR las señales, pero para operar hace falta; si el papel gana liquidez más adelante en el mismo episodio entra ese día) y la salida escalonada de
  Bollinger. Usa el mismo estado por rueda que los listados de CANDIDATOS (una prueba verifica que no mira el futuro). Corre sobre **CEDEARs solamente**, y TODAS las comparaciones (Bollinger en U,
  ruptura escalonada, ruptura solo trailing 15%, ruptura a 20 ruedas, caídas base) se corren sobre ese mismo universo y el mismo período, con la vara = S&P 500 en pesos; por eso sus cifras
  difieren de los paneles originales (que mezclaban acciones y CEDEARs: con el universo mixto, las señales de papeles más líquidos —acciones argentinas— ocupaban los 3 lugares de la cartera). Muestra
  también, como informativo y NO operable, la misma estrategia sin filtro de liquidez, la sensibilidad al día de arranque y las señales una por una.
- **Ajuste de los listados (valores de fábrica nuevos)**: la media central de los listados pasó a ser **de 5 cierres** y tiene su propio parámetro editable, `bb_periodo_listas`, independiente del
  `bb_periodo` (20) de la estrategia de Bollinger y de su señal en la lista de candidatos (así cambiar uno no mueve al otro). El Listado 2 pasó a **1 vela** (`bb_velas_giro` = 1): la última vela cierra por
  encima de la central con la central de pendiente positiva (se mantiene la pendiente positiva porque el título del listado es «cambio de pendiente de negativa a positiva»), y solo si en las últimas
  `bb_periodo_listas` ruedas (5) el papel estuvo en el Listado 1. Listado 1 sigue en 5 o más velas seguidas bajo la central con pendiente negativa. En el workflow, el período viaja como séptimo campo de
  `bb_otros` (`peso1,peso2,peso3,stop,velas_caida,velas_giro,periodo_listados`). El backtest `bollinger_listas` publicado antes se corrió con media de 20 y 2 velas; con los valores nuevos habría que volver a correrlo.
- **Listados de Bollinger: media de 20 y regla de la ventana de 7 ruedas** (reemplaza el ajuste anterior de media 5 / 1 vela): la media de los listados vuelve a **20** (`bb_periodo_listas`, propia y
  editable). **Listado 1**: 5 o más velas seguidas con el cierre bajo la central y la central con pendiente negativa. **Listado 2**: «en las últimas `bb_ventana_listas` ruedas (7) mínimo 5 caídas y las últimas 2
  en levantada»: el papel estuvo en el Listado 1 (el episodio entero dentro de la ventana) y las últimas `bb_velas_giro` (2) velas cierran por encima de la central con la central de pendiente positiva esas
  ruedas. Con la ventana justa (7 = 5 + 2) son exactamente 5 caídas seguidas de 2 levantadas, sin velas atravesadas; una ventana más grande (por ejemplo 9) las permite. Validación: la ventana tiene que ser
  al menos caídas + levantadas. En el workflow, la ventana es el octavo campo de `bb_otros` (`peso1,peso2,peso3,stop,velas_caida,velas_giro,periodo_listados,ventana_listados`). Con media de 20 la central
  tarda en girar (su pendiente es (cierre de hoy − cierre de hace 20 ruedas) ÷ 20), por eso el Listado 2 queda con pocos papeles.
- **Listado 2 según el patrón pedido (reemplaza la versión anterior)**: todo dentro de las últimas `bb_ventana_listas` ruedas (7), en este orden: (1) fase de caída = las primeras ruedas de la ventana con el
  cierre bajo la central de 20 y la central con pendiente negativa, al menos `bb_velas_caida` (5); (2) giro confirmado = las ÚLTIMAS `bb_velas_giro` (2) ruedas con el cierre sobre la central. Ya NO se exige
  pendiente positiva (con media de 20 la central tarda en girar) ni un «haber estado en el Listado 1» aparte: la fase de caída es esa condición. Con la ventana justa (7 = 5 + 2) son exactamente 5 caídas
  seguidas de 2 levantadas; con una ventana mayor las caídas pueden estar separadas por velas atravesadas por la línea. **Validación con JD.com (CEDEAR)**, cierres reales hasta el 13/10: JD cumple el patrón
  de 7 ruedas el 08/10 (5 caídas del 30/09 al 06/10 + 07/10 y 08/10 por encima), pero el 13/10 ya llevaba 4 cierres por encima y solo 3 caídas dentro de las últimas 7 ruedas, por eso con ventana de 7 NO figura
  ese día; con ventana de 9 figura el 08/10, 09/10 y 13/10 (pendiente todavía negativa) y el 14/10 sale porque cierra bajo la central. Hay una prueba con esos cierres (`CasoJD` en `tests_bollinger.py`).
- **Listado 2: regla corregida tras el caso JD.com (reemplaza la de «todo dentro de 7 ruedas»)**: la versión de 7 ruedas exigía que las 5 caídas entraran DENTRO de las últimas 7 y dejaba afuera
  a JD.com (el 13/10 ya llevaba 4 cierres arriba; hoy 3 seguidos arriba con la pendiente ya subiendo y la caída terminada el 06/10, ocho ruedas atrás). Ahora: (1) el papel estuvo en el Listado 1 (5 o más
  velas seguidas bajo la central de 20 con la central bajando) y esa caída terminó hace `bb_ventana_listas` ruedas o menos (10, editable; ahora significa «ruedas desde la caída»), y (2) las últimas
  `bb_velas_giro` (2) ruedas cierran por encima de la central. Entre una cosa y otra puede haber velas atravesadas; no se exige pendiente positiva. Hay pruebas con los cierres reales de JD hasta el 19/10:
  figura el 08/10, 09/10 y 13/10, sale el 14/10 (cierra bajo la línea), y vuelve el 16/10 y 19/10; con 7 ruedas desde la caída ya no entra el 19/10. La validación del rango cambió: las ruedas desde la caída
  tienen que ser al menos las velas de levantada.
- **Listado 2: la línea central tiene que estar en alza (corrección)**: ahora exige, todo junto, (1) la central con pendiente POSITIVA hoy, (2) AL MENOS `bb_velas_giro` (2) cierres seguidos por encima de la central
  terminando hoy (no importa cuántos más: se muestra la cantidad real) y (3) el cambio de pendiente: el papel estuvo antes en el Listado 1 (5 o más velas seguidas bajo la central con la central bajando) hace
  `bb_ventana_listas` (10) ruedas o menos; entre la caída y los cierres por encima puede haber velas atravesadas. La versión anterior no exigía la pendiente positiva y dejaba entrar papeles con la central todavía
  bajando (por ejemplo JD el 13/10, que cerraba encima pero con la línea cayendo: ahora no figura ese día; sí el 08/10, 09/10, 16/10 y 19/10). Pruebas con los cierres reales de JD y casos de línea no en alza.
- **Indicadores por activo (medias móviles y Bollinger), solo información** (`indicadores.py`, `config_indicadores.json`): medias simples de **9, 50 y 200** ruedas y Bandas de Bollinger de **20 ruedas ±2 desvíos**
  sobre el **cierre ajustado** por splits (BYMA no publica dividendos). Los períodos, los desvíos, las 5 ruedas de la pendiente, la ventana de 10 ruedas de los cruces y el largo de la descarga están en
  `config_indicadores.json`; el período de Bollinger de la estrategia y de los listados (20) y la media de tendencia del backtest (200) toman su valor de ese archivo. **Con menos ruedas que el período el valor
  queda vacío (null)**: no se rellena ni se aproxima. Derivadas por activo: distancia % a cada media, pendiente de cada media (variación % en 5 ruedas), tendencia de fondo (precio > MM200 alcista, < bajista),
  y el cruce más reciente de las últimas 10 ruedas de MM9/MM50 y MM50/MM200 (alcista/bajista, con fecha y ruedas atrás). Van en el JSON del informe (tabla compacta `indicadores` con todos los activos evaluados y
  `indicadores` en cada candidato), en las tarjetas de candidatos y en las filas de los listados, y en un CSV descargable desde la pestaña CANDIDATOS (punto y coma, coma decimal). **No cambian ningún filtro**
  de la lista corta (el filtro de tendencia de los candidatos sigue siendo el de siempre, con MM150 de respaldo). **Histórico**: BYMA entrega como máximo ~2 años (485 ruedas) aunque se pidan 1.100 o 1.500 días
  (probado el 14/11/2026): no se puede llegar a 3 años; la MM200 existe desde la rueda 200. Pruebas: `python tests_indicadores.py` (21).
- **Williams %R y Ultimate Oscillator en la ficha de cada activo, solo información** (`osciladores.py`, `config_osciladores.json`, pedido del 15/12/2026): en **CANDIDATOS** (tarjeta de cada
  candidato y filas de los listados de Bollinger), **SAN MARINO** y **SAINT MARINO DÓLAR** (las tarjetas de los listados 1, 2 y 3) cada activo muestra el valor de los dos osciladores y su lectura:
  `Williams %R -12,4 · sobrecompra` y `Ultimate Osc. 68,1 · neutral`. Se calculan sobre los mismos precios que usa cada sistema: máximos, mínimos y cierres ajustados **en pesos** en Candidatos y San Marino,
  y el **gráfico de Nueva York en US$** en Saint Marino Dólar. **Williams %R** de 14 ruedas = (máximo de 14 ruedas − cierre) ÷ (máximo − mínimo) × −100 (de 0 a −100): **sobrecompra por encima de −20,
  sobreventa por debajo de −80**. **Ultimate Oscillator** 7/14/28 con pesos 4/2/1 (Σ presión compradora ÷ Σ rango verdadero de cada período, promedio ponderado × 100): **sobrecompra por encima de 70,
  sobreventa por debajo de 30**. En el medio, o justo en el límite, **neutral**. Son los valores de uso habitual (los de Larry Williams y los de TradingView/StockCharts), elegidos como punto de partida y no
  optimizados: períodos, pesos y umbrales están en `config_osciladores.json` y se cambian ahí. Si faltan ruedas (el UO necesita 29) o el rango es cero, la ficha dice **«sin datos»**. **No cambian ningún
  filtro ni la lista de activos que pasan.** También van en el JSON del informe (campos `williams_r`, `williams_r_lectura`, `ultimate_osc`, `ultimate_osc_lectura`; en Candidatos dentro de la tabla de
  indicadores y del CSV), en «Cómo se arma» de cada pestaña y en la copia por mail (columnas «williams %R» y «ultimate osc.»). Pruebas en `tests_indicadores.py` (cuentas hechas a mano, %R = estocástico − 100
  y el UO 7/14/28 contra una cuenta independiente) y `tests_correo.py`.
- **Backtest `ruptura_mm200`** (ruptura con solo trailing 15%, 3 posiciones de 1/3, mismos costos): versión SIN filtro de tendencia y versión CON filtro precio > MM200 (estricto: sin 200 ruedas la media está vacía y
  el papel no entra), contra la vara; informa cantidad de operaciones (cerradas y abiertas) y el resultado sin las 3 mejores operaciones. El backtest arranca en la rueda 200 para que las dos versiones corran
  el mismo período (con la MM200 recién disponible a partir de ahí). Parámetro nuevo de la ruptura: `tendencia` = `respaldo` (la de siempre, por defecto), `ninguna` o `mm_estricta`.
- **Guardado seguro de las corridas** (`publicar_cambios.sh`, `fusionar_indice.py`, `tests_publicar.py`): los tres workflows guardan sus informes con ese script. Si dos corridas guardan casi a la vez
  (por ejemplo un informe y un backtest lanzados juntos), el único conflicto posible es el del índice (`docs/data/indice.json`) y se resuelve uniendo las entradas de las dos; `parametros.json` se queda con el de
  la corrida que guarda. Si después de 5 intentos no se pudo publicar, el paso FALLA con un error visible (antes seguía en verde y el informe se perdía en silencio: pasó con un backtest el 14/11/2026).
- Pruebas: `python tests_parametros.py` (32: validación y guardado de parámetros, que cada uno cambie el resultado, salteo de la corrida programada y que
  la página y el workflow estén alineados), `python tests_backtest.py` (32: reglas de salida, costos, cartera, métricas, filtro de tendencia, que no mire el futuro) y
  `python tests_ruptura.py` (39: ruptura, tendencia, stops, trailing, cartera, grilla), `python tests_indices.py` (17: índices no operables, vara y su marca en rojo) `python tests_sectores.py` (11: clasificación y filtro) y `python tests_informe.py` (31: filtros del informe, lista, vara y frase de «ninguno»).

## Pestaña SAN MARINO (MACD a punto de cruzar)
Lista los **CEDEARs en pesos** cuya línea **MACD (negra) está por debajo de la señal (roja) y a punto de cruzarla hacia arriba**: ese cruce es la señal de compra del MACD. Funciona como CANDIDATOS: parámetros editables que se guardan (`parametros_macd.json`), botón «Correr ahora», corrida automática de lunes a viernes a las **18:20** (20 min después de CANDIDATOS, para no pisarse: comparten el grupo `caidas`), informe cifrado, historial propio y aviso si ese día no hubo rueda. Workflow: `sanmarino.yml`; código: `macd.py` (cálculo y listado), `parametros_macd.py`, `generar_sanmarino.py`; pruebas: `tests_macd.py`.
- **MACD** = EMA 12 − EMA 26 del cierre ajustado; **señal** = EMA 9 del MACD; **histograma** = MACD − señal. Es el cálculo estándar (el de Yahoo Finance y TradingView; la primera media es la simple de los primeros cierres). Los períodos de fábrica están en `config_macd.json`, no en el código. Con menos de 36 ruedas el papel no se evalúa (no se aproxima).
- **«A punto de cruzar»** (la última rueda cerrada, todo a la vez): (1) histograma < 0, o sea la negra debajo de la roja (si ya cruzó, no entra); (2) el histograma subió **2** ruedas seguidas hasta hoy (se están acercando); (3) la distancia entre las dos líneas es de **0,5%** del precio o menos (en % para que valga igual en papeles de precios distintos); (4) opcional, apagado de fábrica: el MACD también bajo cero. Los números 2 y 0,5 son valores iniciales elegidos por el programador, no optimizados: se cambian desde la página.
- **Informativo**: ruedas estimadas hasta el cruce (extrapolación lineal del histograma de hoy; no es una predicción) y el histograma de las últimas 4 ruedas.
- **Acercamiento promedio al cruce, solo información** (pedido del 15/12/2026, también en Saint Marino Dólar): las «ruedas estimadas al cruce» de arriba usan solo el salto de hoy, y un salto
  aislado las exagera (ejemplo real, NKE: el histograma estuvo casi quieto tres ruedas, -0,37% → -0,36%, y saltó a -0,25% hoy; el último salto da ~2 ruedas al cruce, el promedio ~19). Ahora la
  ficha del listado 1 muestra además el **acercamiento promedio** = (histograma de hoy − histograma de hace n ruedas) ÷ n, en % del precio (`vel_prom_pct`; positivo = se acerca desde abajo),
  y las **ruedas al cruce a ese ritmo** (`ruedas_al_cruce_prom`; vacío si en promedio no se acerca). n = `velocidad_ruedas` de `config_macd.json` (3). No cambia ningún filtro ni el orden del
  listado: la distancia (`hist_pct`) sigue siendo la condición. La copia por mail suma las dos columnas. Los informes anteriores no lo traen y la página no lo dibuja.
- **Sin filtro de liquidez**, como los listados de Bollinger: cada papel muestra su monto promedio de 5 ruedas y se marca «operable» (≥ 1.000 M, editable) o «solo señal». Una empresa figura una vez (la línea más líquida).
- **Todavía sin backtest**: la lista no tiene regla de salida ni comparación contra la vara (S&P 500 en pesos, que se muestra como contexto), así que no sabemos si esta señal funcionó en el pasado. Si se hace, se compara contra la vara y con los costos de siempre.
- El MACD se calcula sobre el precio en pesos: mezcla el movimiento del activo con el del dólar.


### SAN MARINO, listado 2: «despegó» (MACD ya cruzó hacia arriba) + indicador Vortex

El listado 1 avisa ANTES del cruce. El listado 2 es el punto de entrada «óptimo» que pidió el dueño: el MACD (línea negra) **ya cruzó hacia arriba la señal (roja) y despegó apenas, ~0,15%**.
Se evalúa la última rueda cerrada y tienen que cumplirse todas a la vez (cada paso se muestra en la tabla «Cuántos pasan cada condición (listado 2)»):

1. **El MACD está por encima de la señal** (histograma > 0).
2. **El cruce fue hace 3 ruedas o menos** (0 = cruzó hoy). Si el papel siempre estuvo arriba, sin cruce a la vista, no entra: «0,15% arriba» sin cruce reciente no es «despegó».
3. **Las líneas se siguen abriendo**: el histograma de hoy es mayor que el de ayer (si se vuelve a cerrar, ya no despegó).
4. **Separación de 0,15% del precio o menos** (|MACD − señal| en % del precio, la misma medida del listado 1). Es un tope, no un valor exacto: «aproximadamente 0,15%» se leyó como «hasta 0,15%».
5. **El Vortex confirma** (prendido de fábrica): VI+ por encima de VI−.

Los tres valores (0,15%, 3 ruedas, Vortex sí/no) son **editables** desde la página y quedan guardados en `parametros_macd.json`; los de fábrica están en `config_macd.json`. «3 ruedas» y
la condición 3 son interpretaciones mías de «despegó»: no vienen del dueño ni están optimizadas. Mismo criterio de liquidez («operable»/«solo señal») y de una empresa una vez que el listado 1.
Orden: operables primero, cruce más reciente primero.

**Indicador Vortex** (Botes y Siepman, 2010; `macd.vortex`, período 14 en `config_macd.json`) sobre máximos, mínimos y cierres ajustados: VM+ = |máx(t) − mín(t−1)|, VM− = |mín(t) − máx(t−1)|,
TR = rango verdadero, VI+ = ΣVM+/ΣTR y VI− = ΣVM−/ΣTR en las últimas 14 ruedas. VI+ > VI− = fuerza alcista, que es lo que «confirma» el cruce. En el listado 1 el Vortex es solo
informativo (cada tarjeta lo muestra); en el listado 2 es condición. Sin velas suficientes o sin movimiento (rango 0) no se aproxima y no cuenta como confirmado.

**Qué se vio con datos reales** (17/11 y 19/11/2026, con el respaldo de datos): el cruce reciente con ≤ 0,15% es raro — el 19/11 pasaban 6 papeles hasta la condición 4 y solo 2 con el Vortex (el 17/11, 4 y 3).
En una serie sintética suave el Vortex se da vuelta DESPUÉS de que el histograma pasa 0,15%, o sea que las dos condiciones pueden no coincidir nunca; con datos reales sí coinciden a veces.
No hay backtest de este listado: no sabemos si estas entradas funcionaron en el pasado.

Pruebas: `tests_macd.py` (Vortex calculado a mano, cruce reciente, cada condición del listado 2, parámetros, informe de punta a punta, página).

**Listado 3 «en curso» en San Marino (10/12/2026).** Mismo motivo y misma regla que en Saint Marino Dólar (ver esa sección): un papel que despegó salía del listado 2 aunque el MACD siguiera sobre la señal. El listado 3 lo mantiene a la vista
**hasta que el MACD vuelve a cruzar hacia abajo la señal**, sin tope de ruedas, de separación ni de Vortex. Es seguimiento, no una señal de entrada: la entrada sigue siendo el listado 2. Los listados 1 y 2 no cambiaron. Con datos del 10/12/2026
trae unos 160 papeles (más de la mitad de los CEDEARs evaluados, porque el mercado venía subiendo): es una lista larga por diseño; operables primero y el cruce más reciente primero. Si resulta demasiado larga, se puede agregar un tope de ruedas editable
(no se hizo: no se pidió).

#### Backtest del listado 2 (`sanmarino_listado2`, workflow *Backtest*)

`sanmarino_bt.py`; se lanza desde Actions → *Backtest* → variante `sanmarino_listado2` (por defecto solo CEDEARs, la vara es el S&P 500 en pesos). Reglas, **fijadas antes de ver ningún resultado**:

- **Entrada**: al cierre de la rueda en que un CEDEAR entra al listado 2 (la misma función `macd.etapas_listado2` que arma el listado, así la regla es una sola) y es **operable** (monto promedio de
  5 ruedas ≥ piso de liquidez). Una señal por cruce.
- **Salida**: al cierre de la primera rueda en que el MACD vuelve a quedar en la señal o por debajo (el cruce hacia abajo, el reverso de la entrada). **Sin stop ni límite de tiempo.** Es una regla que
  elegí yo (el dueño no definió ninguna) por ser la contraparte natural del MACD y no tener parámetros; **no se probó ninguna otra** y no se debe elegir otra mirando los resultados.
- **Cartera**: 3 posiciones de 1/3 del patrimonio (como Bollinger). **Costos** ≈0,70% por lado. Compra y venta al cierre de la rueda de la señal, sin deslizamiento (supuesto optimista de toda la herramienta).
- Usa los parámetros **guardados de San Marino** (los de la pestaña): el workflow de backtest ya tiene las 10 entradas que GitHub permite, no se pueden agregar.
- No se elimina la repetición de empresas con más de una línea (el listado sí las junta).
- El panel muestra: la vara, ganancia / profit factor / trades / drawdown, el detalle (sin las 3 mejores, ocupación), las señales una por una, la misma estrategia sin filtro de liquidez (informativo, no
  operable), cómo cambia si el backtest empieza después y el panel genérico (curva de capital, año por año, operaciones, reglas).
- El MACD se calcula una vez por papel y se lee rueda por rueda (`macd.estado_en`, `macd.vortex_en`); las pruebas verifican que da lo mismo que recalcular con los datos hasta cada rueda y que no mira el futuro.

**Resultado del 19/11/2026** (datos de la fuente de respaldo, 2024-01-08 → 2026-11-18, 2,9 años; 111 operaciones cerradas y 1 abierta): **−20,9%** contra **+119,9%** del S&P 500 en pesos: **no supera la vara**. Profit factor 0,80,
25% de ganadoras, drawdown −35,2%, 12 días de duración media. Sin costos habría dado +32,1%: los costos (≈1,4% por vuelta, 111 vueltas) se comen toda la ventaja. Una por una, las 172 señales dan −0,97% de media
y −2,83% de mediana neto de costos. Sin las 3 mejores: −48,3% del capital. Por año: 2024 +1,5% (10 operaciones, casi no había papeles líquidos), 2025 −10,8%, 2026 −12,7%.

## Desarrollo local
```
set CLAVE_ACCESO=una-clave-de-prueba-larga
python generar_informe.py         # genera docs/data/*.json cifrados
cd docs && python -m http.server 8766   # http://127.0.0.1:8766 (el descifrado necesita HTTPS o localhost)
python tests.py                   # pruebas de la lógica (sin red)
```

## Diagnóstico: ¿la clave abre los informes publicados?
El workflow **Verificar informes** (a demanda) descifra con la clave guardada en GitHub los últimos 14 informes y muestra solo fecha, hora, tamaño y si abre. Sirve para distinguir «la clave que escribí está mal» de «el informe se guardó mal». El 14/11 sirvió para encontrar un error propio: una variable de bucle pisaba la contraseña y dos informes quedaron cifrados con una palabra equivocada (se retiraron y se regeneraron; hay una prueba que lo impide).


## Fuente de respaldo de datos (si BYMA no responde)

El servidor de datos de BYMA (`open.bymadata.com.ar`) es una API pública y gratuita, sin garantía de servicio. El 14/11/2026 empezó a dar error 502 y desde el 16/11 no conecta
(otros sitios de BYMA sí responden): ese día ningún informe pudo generarse. Para que una caída así no deje la herramienta sin datos, existe `fuente_respaldo.py`.

**Cómo funciona.** Al pedir el universo de papeles, `conector.universo()` prueba BYMA. Solo si BYMA falla (sin conexión, error HTTP o respuesta que no es JSON) pasa TODA esa corrida
a la fuente de respaldo (`conector.FUENTE = "respaldo"`); si BYMA responde, no se toca nada. Dos niveles:
1. **data912.com**: universo (solo pesos; se descartan las líneas en dólares «XXXC»/«XXXD») e histórico diario.
2. **Yahoo Finance (`.BA`)**: para los papeles que data912 no tiene en su histórico (data912 cubre ~40% del universo y faltan varios líquidos).

**Qué se verificó** (a mano, el 17/11/2026): data912 contra Yahoo en 6 papeles y 2 años: cierre con diferencia mediana ~0,1% (máxima ~1,9%) y volumen idéntico. Con BYMA caído, una
corrida de San Marino completa dio 491 papeles con datos de 505 (216 de data912 y 275 de Yahoo). **Qué NO se sabe**: no se pudo comparar contra BYMA (estaba caído), así que las
diferencias de cierre contra BYMA 24hs son una estimación; son fuentes de terceros que pueden cambiar o cortarse sin aviso.

**Cómo se ve en el informe.** Todo informe armado con el respaldo lo dice: un aviso arriba («BYMA no respondió… data912.com: N papeles; Yahoo Finance: M papeles…») y `datos.fuente` en el
informe cifrado. Los precios son los de cierre de esas fuentes: la vela de hoy no se arma con el panel de BYMA (no hay panel), se usa el histórico tal cual; si todavía no trae la rueda de hoy,
el informe se refiere a la última rueda con datos (y la corrida programada lo avisa y saltea, como siempre).

**Alcance.** Candidatos y San Marino (y los backtests, que usan el mismo conector).
Si BYMA responde pero falla a mitad de la corrida (el universo sí, el histórico no), no hay cambio de fuente: esa corrida falla o saltea como antes.
`conector.USAR_RESPALDO = False` lo apaga. Pruebas: `tests_respaldo.py`.


## Pestaña SAINT MARINO DÓLAR (el mismo análisis, sobre el gráfico de Nueva York)

Lo mismo que SAN MARINO (listado 1 «a punto de cruzar», listado 2 «despegó» con el Vortex, parámetros editables, corrida a demanda y automática, informe cifrado) pero con otra base de datos:

- **Qué papeles**: los CEDEARs que Bull Market ofrece **en dólares** (USD MEP, símbolos terminados en D), tomados del PDF `cederas en dolares` del dueño (26/11/2026): 272 líneas, **269 tickers** (BBD, GLD y PBR tienen dos
  líneas y se evalúan una vez). Están en `cedears_dolar.json`: para agregar o sacar uno se edita ese archivo.
- **Qué gráfico**: el de la **bolsa de Nueva York, en dólares, de Yahoo Finance** (`fuente_ny.py`) del activo que respalda cada CEDEAR, no el precio del CEDEAR en BYMA. No usa BYMA para los precios: le da igual que BYMA esté caído.
  Las señales no incluyen el efecto del tipo de cambio ni del ratio del CEDEAR.
- **Cómo se armó la lista de tickers**: del símbolo D se sacó la D («AAPLD» → AAPL) y **cada ticker se verificó contra Yahoo** (existe, en US$, nombre coherente con el del CEDEAR). Diecisiete no coincidían y se corrigieron a mano:
  ADGO→AGRO, B.→B, BA.C→BAC, BB.→BB, BNG→BG, BRKB→BRK-B, C.→C, CAR.→CAR, DISN→DIS, GLDD→GLD, PETR→PBR, y cuatro que daban OTRA empresa: ALA→ALAB (era un ETF apalancado), BBDC→BBD (era Barings BDC), GOGL→GOOGL,
  TEN→TS (era Tsakos), TXR→TX (era Torex), WBO→WB. Si aparece un CEDEAR nuevo o cambia un ticker, hay que repetir esa verificación.
- **Liquidez («operable»)**: el gráfico de Nueva York no dice nada de la liquidez del CEDEAR. «Operable» = la línea D del CEDEAR **operó al menos el piso (US$ 20 mil) en la última rueda
  cerrada de BYMA** (precio × unidades, la línea de más monto si hay dos). **Desde el 24/12/2026 nunca se mide con una rueda en curso** (`fuente_ny.monto_rueda_cerrada`): el 23/12 a las 13:27 una
  corrida manual midió media rueda y varios papeles líquidos salieron «solo señal». Con la rueda de BYMA en curso (o antes de que abra, o un fin de semana) se usa la rueda anterior del histórico
  de BYMA de la línea D (el mismo datafeed del conector, «AAPLD 24HS»; si no responde, data912, que según lo visto no tiene histórico de las líneas D); si tampoco hay, lo que midió la corrida
  anterior (cada informe guarda cifrada la liquidez de todas las líneas, `liquidez_lineas_d`, y se usa solo si es de una rueda anterior a hoy). Después de las 17 (cierre de BYMA) se usa la rueda de hoy
  del histórico o, si BYMA todavía no la publicó, la foto del día de data912, que a esa hora ya está completa. Cada fila dice de qué rueda es su monto (`fecha_liquidez`) y el informe lo avisa.
  Williams usa la misma función, así que su columna en dólares también pasó a ser la última rueda cerrada. Es **un día, no un promedio**, y el piso (`config_macd_dolar.json`) no está optimizado: se cambia desde la página
  («Piso de liquidez del CEDEAR en dólares», en miles de US$). **US$ 20 mil, también de fábrica** (desde el 11/12/2026, a pedido del dueño: con 100 mil casi ningún papel salía operable). El 15/12/2026
  la fábrica pasó de 100 a 20 mil: las corridas manuales del 13/12 habían vuelto a guardar 100 y ORCL, IBM y NFLX salían «solo señal» con más de US$ 20 mil. Igual volvió a 100 el 16/12: la página mandaba al correr **todos** los valores del formulario, y el formulario se llena con los del último informe (que todavía decía 100), así que cada corrida desde la página volvía a guardar el valor viejo. Desde el 17/12/2026 la página **manda solo los valores que la persona cambió** en el formulario (o todos, si tocó «Restablecer»); los demás viajan vacíos y la corrida usa los guardados (`inputsSD`, `TOCADOS_SD`). Si data912 no responde, nada se marca operable y el informe lo dice. En las tarjetas también se ve el monto promedio de 5 ruedas del activo en Nueva York, como contexto.
- **Serie de Yahoo completada hasta la última rueda cerrada** (24/12/2026): la serie larga de Yahoo (5 años) a veces llega atrasada. El 22/12 a las 20:36 de Nueva York le faltaba la rueda del 22
  (la programada salió SALTEADO), el 23/12 a las 11:27 y a las 12:44 todavía le faltaba (la manual salió con los precios del 21 y la segunda pasada no publicó nada) y a las 20:44 le faltaba la del 23;
  el 02/12 y el 15/12 llegó cortada en octubre. Ahora `fuente_ny.get_daily_ohlc` pide además la serie corta (`RANGO_CORTO`, 1 mes) y le agrega a la larga las ruedas que le faltan al final, sin
  pisar ninguna; si todavía falta la última rueda cerrada, la arma con los datos del papel que da Yahoo (`meta`: precio, máximo, mínimo y volumen de la rueda, solo si es de las 16:00 o después;
  la apertura no viene ahí y se usa el cierre anterior: ningún cálculo usa la apertura). Si la serie larga termina antes de que empiece la corta (semanas de hueco), el papel cuenta como
  «sin respuesta» en vez de evaluarse con datos de octubre. El log dice cuántos papeles se completaron y cuántos quedaron con cada última fecha (solo cantidades). La corrida manual ahora avisa
  siempre que los datos no llegan a la última rueda cerrada (antes solo avisaba después del cierre de Nueva York). Esto no se pudo probar contra Yahoo desde el entorno de desarrollo:
  lo confirma el log de la próxima corrida («Serie de Yahoo completada…» y «Última vela por papel…»).
- **Valores de fábrica**: los mismos de San Marino (MACD 12/26/9, 2 ruedas, 0,5%, listado 2 de 0,15% / 3 ruedas / Vortex de 14), pero se guardan aparte (`parametros_macd_dolar.json`). **No se recalibraron** para gráficos en dólares, que son menos
  volátiles que los de CEDEARs en pesos: con el 0,5% el 25/11/2026 había 71 papeles «a punto de cruzar» de 267 evaluados. Se ajusta desde la página.
- **Calendario**: la rueda esperada se calcula con la hora de **Nueva York** (con su horario de verano, `fuente_ny.hora_ny`): día hábil desde las 16:30 → la de hoy; en cualquier otro momento (madrugada, rueda en curso, fin de semana) → la última rueda hábil anterior, con aviso de atraso (desde el 15/12/2026; antes, con la rueda en curso se salteaba). Los feriados
  de la NYSE salen de `feriados.json` (desde el 28/12/2026; antes se detectaban porque Yahoo no traía la rueda: el 26/11/2026, Acción de Gracias, el informe quedó en la rueda del 25). Cron: lunes a viernes 21:30 UTC (siempre después del cierre) y GitHub lo atrasa como al resto. **Segunda pasada** (17/12/2026; desde el 28/12/2026 la hace el «Repaso de madrugada», varias veces por noche, ver «Cómo funciona el horario») con `--programado --repaso`. Si la rueda del día hábil anterior todavía no tiene informe (mira la fecha de los datos dentro de los últimos informes, no la del archivo), la publica con un aviso; si ya lo tiene, o Yahoo sigue sin la rueda, no hace nada (ni informe, ni salteo, ni mail). Por qué: el 16/12/2026 la corrida de la noche (20:54 en Nueva York) salió SALTEADO porque Yahoo todavía no tenía la rueda del día para ninguno de los 268 papeles, y sí la tenía a las 05:07 del día siguiente (el 15/12 pasó algo parecido a la madrugada). No es el caso de la corrida atrasada con la rueda en curso que arregló el PR 8: acá la corrida llegó a tiempo y faltaba el dato.
- **Listado 3 «en curso» (seguimiento, 10/12/2026)**: el dueño notó que los papeles desaparecían de la pantalla apenas cumplían el objetivo: salen del listado 1 al cruzar y, si no pasan el listado 2 (cruce de hace 3 ruedas o
  menos, separación de 0,15% o menos, histograma abriéndose y Vortex), no figuran en ninguna lista aunque el MACD siga por encima de la señal. El listado 3 (`macd.listado3`) los mantiene a la vista: todo CEDEAR con el MACD **por encima
  de la señal y con el cruce hacia arriba a la vista** en el histórico, sin tope de ruedas, de separación ni de Vortex (se muestra, no filtra). **Sale cuando el MACD vuelve a cruzar hacia abajo** (histograma ≤ 0), la misma salida del backtest
  del listado 2. Cada tarjeta muestra hace cuántas ruedas cruzó, cuánto varió el cierre desde la rueda del cruce (`var_desde_cruce_pct`) y una marca si hoy también está en el listado 2 (`en_listado2`). **No es una señal de entrada**: un papel
  que lleva 30 ruedas arriba ya hizo gran parte del movimiento, y la lista no dice si conviene entrar. Los listados 1 y 2 no se tocaron (la regla de entrada es la misma). Se agregó el mismo día a **San Marino (pesos)**: es el mismo `macd.listado3`, sin la columna de liquidez propia de dólares.
  Los informes publicados antes de este cambio no traen `lista3` y la página no la dibuja. Pruebas: `tests_macd.py` (`Listado3EnCurso`: el papel está en la lista cada rueda entre el cruce hacia arriba y el cruce hacia abajo) y `tests_dolar.py`.
- **Vara**: el S&P 500 en dólares (^GSPC, Yahoo) de los últimos 12 meses.
- **Sin backtest**: no se armó el del listado 2 para esta pantalla (el de San Marino es el de CEDEARs en pesos y no vale para esto).
- Archivos: `fuente_ny.py`, `generar_sanmarino_dolar.py`, `parametros_macd_dolar.py`, `config_macd_dolar.json`, `cedears_dolar.json`, `.github/workflows/sanmarinodolar.yml`; reutiliza `macd.py` (con un parámetro `liquidez` opcional en `listado`/`listado2`/`listado3`). Pruebas: `tests_dolar.py`.
- Limitaciones: Yahoo no es una API oficial (puede cambiar o cortar sin aviso; hay un segundo servidor y reintentos); sus precios están ajustados por splits pero no por dividendos; y data912 es otra fuente gratuita de terceros.


#### Backtest de Saint Marino Dólar (`generar_backtest_dolar.py`, workflow *Backtest Saint Marino Dolar*)

El mismo backtest del listado 2 de San Marino (`sanmarino_bt.py`, mismas reglas: entra al cierre de la rueda en que el papel entra al listado 2, sale al cierre del primer cruce del MACD hacia abajo, sin stop ni límite de tiempo,
3 posiciones de 1/3, costos ≈0,70% por lado) sobre el **gráfico de Nueva York en dólares de Yahoo** de los 269 tickers, con capital de **US$ 100.000** y contra el **S&P 500 en dólares**. Se lanza desde Actions → *Backtest Saint Marino Dolar*
(sin entradas: usa los parámetros guardados de Saint Marino Dólar) y se ve en la pestaña BACKTEST. La regla de salida es la misma de San Marino y no se probó ninguna otra.

- **Sin filtro de liquidez**: no hay historial de lo operado en las líneas D de BYMA. Como dato informativo y **con sesgo** (mira el presente), el panel muestra la misma estrategia solo con los papeles que HOY operaron al menos el piso en su línea D.
- Los costos son los de un CEDEAR en BYMA aunque el precio sea el de Nueva York: no incluye tipo de cambio ni ratio del CEDEAR. Compra y venta al cierre de la rueda de la señal, sin deslizamiento.
- Cambios compartidos: `gb.resumen` toma el capital y los costos de la corrida (antes eran siempre los de pesos), el panel de San Marino pasó a `gb.comparacion_sanmarino`, y la «ocupación media» ya no cuenta el día de salida
  (daba hasta 4 de 3 posiciones). Los pesos y dólares de la página salen con «$» o «US$» según la corrida.
- Yahoo trae 2 saltos que `Papel` toma por splits y parecen errores de datos (BMNR 7.948:1, LAC 1.958:1); afectan a 2 de 269 papeles.

**Resultado del 26/11/2026** (2024-01-12 → 2026-11-25, 2,9 años; 228 operaciones cerradas y 3 abiertas): **−64,3%** contra **+19,3%** del S&P 500 en dólares: **no supera la vara**. Profit factor 0,55, 26% de ganadoras,
drawdown −68,5%, 13 días de duración media. **Sin costos habría dado +0,4%** (profit factor 0,98): la señal no tiene ventaja antes de costos y los costos (≈1,4% por vuelta, 228 vueltas) hacen el resto. Una por una, las 2.999 señales dan
−0,72% de media y −2,52% de mediana neto de costos. Por año: 2024 −2,6%, 2025 −52,0%, 2026 −23,8%. Con solo los 13 papeles que hoy operan en la línea D (informativo, con sesgo): −32,6%, profit factor 0,65.

## Pestaña WILLIAMS (Williams %R de todas las acciones y CEDEARs)

**Solo información, no es una señal de compra.** Muestra el Williams %R de la última rueda de cada papel, en **verde** los que están en **sobreventa** y en **rojo** los que están en **sobrecompra**.

- **Qué papeles**: todas las acciones (paneles líder y general) y todos los CEDEARs que cotizan **en pesos** en BYMA, que es lo que se opera en Bull Market. La lista sale de los paneles de BYMA en cada corrida
  (si BYMA no responde, de data912, y se avisa). Además, los **CEDEARs que Bull Market ofrece en dólares** (`cedears_dolar.json`, la lista del PDF, la misma de SAINT MARINO DÓLAR).
  No hay una lista oficial de Bull Market que se pueda leer de forma automática: se toma todo lo que cotiza en BYMA. Bonos, ONs y letras no entran.
- **Precios: Yahoo Finance.** Acciones y CEDEARs en pesos con la línea de BYMA en Yahoo (`<TICKER>.BA`): el %R del CEDEAR en pesos incluye el movimiento del dólar. CEDEARs en dólares con el gráfico de la empresa
  en Nueva York (US$). **Si a Yahoo le falta la última rueda en pesos, se completa con data912** (desde el 29/12/2026, ver abajo). Un papel con pocas operaciones puede tener máximos y mínimos pobres en Yahoo; por eso cada fila muestra lo operado (en pesos, la última rueda según Yahoo; en dólares, lo operado hoy en la línea D según data912).
- **Pesos atrasados en Yahoo: se completan con data912** (29/12/2026). Ese día Williams salió dos veces (la de la noche, 01:15, y el repaso de madrugada, 05:15) con acciones y CEDEARs en pesos
  en la rueda del 24/12: Yahoo `.BA` todavía no tenía la del 28/12 en **ningún** papel en pesos, mientras data912 y BYMA sí (Candidatos y San Marino, que leen BYMA, salieron al día). El repaso sí volvió a correr
  (Williams cuenta como publicada solo con los tres grupos al día), pero la fuente seguía sin la rueda. Ahora, a un papel en pesos cuya serie de Yahoo no llega a la rueda que corresponde se le agregan
  **al final** las ruedas que faltan del histórico de data912 (`generar_williams.completar_pesos` + `fuente_respaldo.completar_con_data912`). Reglas: nunca pisa una vela de Yahoo; solo completa si data912 también
  tiene la última rueda de Yahoo (para que no quede un hueco entre las dos fuentes); no agrega papeles que Yahoo no tiene (el universo no cambia); solo se le pide a data912 cuando a Yahoo le falta la rueda;
  si data912 no responde 20 veces en una corrida, se deja de pedirle y se avisa. El informe y el mail dicen cuántos papeles se completaron (`datos.completadas_data912` y un aviso); si ni Yahoo ni data912
  tienen la rueda, la sección sigue saliendo ATRASADA, como antes. data912 es otra fuente gratuita: sus cierres coinciden con los de Yahoo `.BA` con ~0,1% de diferencia mediana (ver «Fuente de respaldo»).
- **Papeles en pesos que Yahoo no tiene: data912 y, si no, BYMA** (30/12/2026). El mail del 29/12 traía 337 de 703 CEDEARs en pesos sin datos porque Yahoo no tiene su línea `.BA`. La mayoría
  (278) son símbolos que ya no cotizan (series «B», empresas que salieron de la bolsa), pero 59 cotizan, entre ellos META, VIST, AVGO y XLK. Ahora, a un papel en pesos
  que Yahoo no tiene (o tiene con menos de 2 ruedas) se le pide el histórico completo a data912 y, si data912 tampoco lo tiene o no llega a la rueda que corresponde, al histórico de BYMA (`conector.get_daily_ohlc`,
  el mismo que usan Candidatos y San Marino) (`generar_williams.serie_sin_yahoo`). El 30/12 data912 tenía 19 de esos 59 (META, AVGO, COIN, NIO, MA, GM, CAAP...); los otros 40 (VIST, XLK, ARM, UNH, SHOP...)
  salen de BYMA. Si BYMA no responde 20 veces en una corrida, se deja de pedirle y se avisa. Con la fuente de respaldo (BYMA caído) solo se prueba data912. Un papel que no tiene ninguna fuente sigue en
  «sin datos» (el mail ahora dice «Ni Yahoo, ni data912, ni BYMA los tienen»). El informe trae `datos.sin_yahoo` (cuántos por fuente y grupo) y un aviso. Vale también para las acciones argentinas.
- **Cálculo**: %R de N ruedas = (máximo de N ruedas − cierre) ÷ (máximo − mínimo) × −100, de 0 a −100. Es la misma cuenta de las fichas (`osciladores.williams_r`). Por encima del límite de sobrecompra = sobrecompra;
  por debajo del de sobreventa = sobreventa; en el límite o entre los dos = neutral. Muestra también el %R de la rueda anterior y si cruzó un límite entre ayer y hoy.
- **Parámetros editables en la página**: período (de fábrica **14**, de 2 a 25 ruedas), sobrecompra (de fábrica **−20**) y sobreventa (de fábrica **−80**). Se recalcula al instante, sin volver a correr,
  porque el informe trae los máximos y mínimos de las últimas 40 ruedas y los últimos 16 cierres de cada papel (`config_osciladores.json` → `pantalla_williams`). Lo que se elige queda guardado en ese dispositivo
  y no cambia la corrida automática, que usa los de fábrica (`config_osciladores.json` → `williams_r`, los mismos de las fichas). Filtros: grupo, zona y búsqueda por ticker o empresa.
- **Corridas**: a demanda con «Correr ahora», que corre **con el período y los límites que estén cargados en la página** (entradas `periodo`, `sobrecompra`, `sobreventa` del workflow;
  vacías = las de fábrica; no se guardan), y automática de lunes a viernes a las 22:15 UTC (19:15 en Argentina), con BYMA y Nueva York cerrados, más la segunda pasada del «Repaso de madrugada»
  (varias por noche, ver «Cómo funciona el horario») por si a la noche Yahoo no tenía la rueda. Si ningún grupo tiene la rueda que corresponde (feriado) o Yahoo no devuelve datos, **saltea y lo avisa**. Si un grupo está al día y otro no, publica con un aviso.
- Copia en claro por mail (asunto «Caídas BYMA | Williams | AAAA-MM-DD»): los papeles **operables** en sobreventa y sobrecompra de cada grupo, con los valores de la corrida, y el listado «Doble pico Williams» operable; los no operables van contados y nombrados al pie de cada lista, con el motivo. El adjunto va sin las series de precios.
- **Solo lo operable** (pedido del 27/12/2026): el 26/12 el mail traía 16 Doble pico en CEDEARs en pesos, casi todos con volumen mínimo, y 14 en dólares con lo operado en 0
  (esa corrida fue antes de que se fusionara el PR 13, que pasó a medir la última rueda cerrada). Desde ahora cada fila trae `operable` y, si no lo es, `no_operable`
  («debajo_del_piso», «sin_dato» o «dato_viejo»: no cotizó en la última rueda). **No hay pisos nuevos**: se usan los guardados en las otras pantallas (`generar_williams.pisos_liquidez`):
  - acciones en pesos: el piso de CANDIDATOS (`parametros.json` → `piso_millones`), sobre el **monto promedio de 5 ruedas** (`monto5_millones` en la fila);
  - CEDEARs en pesos: el de SAN MARINO (`parametros_macd.json` → `macd_piso_millones`), con la misma medida;
  - CEDEARs en dólares: el de SAINT MARINO DÓLAR (`parametros_macd_dolar.json` → `dolar_piso_miles`, US$ 20 mil), sobre lo operado en la **última rueda cerrada** de la línea D en BYMA (`fuente_ny.liquidez_cedears`, la misma función de esa pantalla; la fila trae `fecha_liquidez` y el informe avisa qué fecha usó).
  El informe guarda los pisos en `liquidez`, y cada grupo trae `operables`, `piso` y `doble_pico_operables`. Como en SAN MARINO, **se marca, no se baja el filtro**: la página muestra de fábrica
  **solo los operables** (selector «Liquidez»: «Solo operables» o «Todos (operables primero)», con «no operable · motivo» en cada fila) y dice cuántos quedaron ocultos. Si en una lista no queda ninguno operable, lo dice.
  Los informes anteriores no traen la marca: la página y el mail muestran todo, como antes, y lo avisan.
- **Segundo listado: «◆ Doble pico Williams»** (pedido del 22/12/2026; la figura 2 que propuso el socio). Es un **aviso para mirar el gráfico, no una señal de compra**. Sobre la serie del %R
  de las últimas 16 ruedas, con el período y la sobreventa de la pantalla, un papel entra si (`generar_williams.doble_pico`, la página repite la misma cuenta en `wrDoblePico` y una prueba compara las dos):
  - hay **dos mínimos debajo de la sobreventa** (−80 de fábrica) separados por **2 a 5 ruedas**;
  - entre los dos, un **rebote que no pasa de −70** y sube **al menos 5 puntos** sobre el más alto de los dos mínimos (sin este piso, un %R pegado en −100 varias ruedas contaba como dos mínimos);
  - el **segundo mínimo es igual o más alto que el primero, con 2 puntos de margen** (1º −96 y 2º −90 vale; 1º −96 y 2º −99 no);
  - y después del segundo mínimo el %R **cruza la sobreventa hacia arriba** en las **últimas 3 ruedas**.
  Cada fila muestra el %R y la fecha del primer mínimo, del rebote, del segundo mínimo y del cruce, y el %R de hoy. Los seis valores (`config_osciladores.json` → `doble_pico`) se cambian en la misma
  pantalla, se recalcula al instante y «Correr ahora» los manda (entrada `doble_pico` del workflow, «sep_min,sep_max,techo,rebote_min,tolerancia,vigencia»; vacía = los de fábrica). La corrida automática usa los de fábrica.
  Límite conocido: el %R no baja de −100, así que en caídas fuertes los dos mínimos quedan pegados abajo y la figura distingue poco. Para tener la serie, el informe pasó de 30 a 40 ruedas de máximos y mínimos y de 6 a 16 cierres
  (pesa más, ~1 MB cifrado); las fechas de las ruedas viajan una vez por grupo (`grupos.<g>.fechas`) salvo en los papeles que no cotizaron algún día (`fs` en la fila). Los informes anteriores no traen el listado y la página lo dice.
- **Con qué límites y cuántos papeles** (pedido del 19/12/2026): el 18/12 una corrida manual «con −77» salió con −80, porque «Correr ahora» no mandaba nada al workflow (el −77 solo cambiaba
  la pantalla), y los conteos de dos corridas no se podían comparar porque entre una y otra cambió cuántos papeles tenían datos. Desde ahora:
  - «Correr ahora» manda el período y los límites de la pantalla, el workflow los valida con las mismas reglas que la página (`generar_williams.con_limites`; si no valen, la corrida falla con el motivo)
    y el informe guarda con cuáles se corrió (`criterios.williams_r`), los de fábrica (`criterios.williams_r_fabrica`) y `criterios.limites` = «elegidos» o «fabrica». La primera línea del mail y la página lo dicen.
  - Cada grupo trae `pedidos`, `con_datos`, `sin_respuesta` (Yahoo no contestó) y `sin_datos` (Yahoo no lo tiene o tiene menos de 2 ruedas), con los tickers, y `con_dato_viejo` (no cotizaron en la última rueda).
    El mail lo pone debajo del título de cada sección; la página lo muestra arriba y lista los sin datos en un desplegable.
  - Si un grupo quedó en una rueda anterior a la que correspondía (`rueda_esperada`; pasó el 18/12 a las 22:22 con los CEDEARs en dólares, que salieron con la rueda del 17/12), el grupo trae `atrasada`
    y el mail lo marca «ATRASADA» con un «ATENCIÓN» en esa sección; la página lo pinta en ámbar.

## Pestaña BOLLINGER LATERAL (CEDEARs laterales en la banda inferior, con gatillo de compra) — 31/12/2026
Pedido del dueño: «activos con movimiento lateral … en la banda inferior de Bollinger; la de 50 cerca de las velas y por encima de éstas, con la 200 por arriba de la de 50 con pendiente
constante (casi 0), además con una separación entre las bandas de Bollinger cercana al 20%», con el gatillo de compra al volver adentro de la banda con el Williams %R, y **todos los rangos
editables** («así cualquier cosa lo cambiamos»). Es un filtro para mirar el gráfico, no una recomendación de compra.
- **Universo**: todos los CEDEARs en pesos de BYMA (la misma lista que SAN MARINO; no se bajan las acciones). Precios ajustados por splits. Todo sobre la última rueda, sin mirar el futuro.
- **Filtros, en orden** (`bollinger_lateral.py`; el embudo cuenta cuántos pasan cada uno, acumulado):
  1. **Lateral**: la media de 50 no cayó más de 2% ni subió más de 2% en 10 ruedas, y la de 200 está **por arriba** de la de 50 y tampoco se movió más de 2% en esas ruedas.
  2. **En la banda inferior**: algún mínimo de las últimas 3 ruedas tocó o perforó la banda inferior (Bollinger 20 / 2; margen 1%), y hoy la media de 50 está **por encima del cierre**, a no más de 12%.
     Con bandas de ~20% de ancho la banda inferior queda ~10% debajo de la media central, así que «apenas por arriba de las velas» no puede pedirse más ajustado que eso: por eso 12% de fábrica.
  3. **Separación de bandas** (superior − inferior) / media central entre 15% y 25% («cercana al 20%»).
  4. **Liquidez**: monto promedio de 5 ruedas ≥ 1.000 M$ (el mismo piso que SAN MARINO). No borra papeles: marca «operable» o «solo señal», y los operables van primero.
- **Gatillo de compra** (no al tocar la banda): en las últimas 2 ruedas el cierre **volvió adentro de la banda** (cerró ≥ su banda inferior después de una rueda que cerró debajo) **y** el
  **Williams %R (14)** cruzó **−80 hacia arriba**, y hoy siguen las dos cosas.
- **Niveles** (brutos, antes de comisiones): stop 2,5% debajo de la banda inferior; objetivo, la media central (20). R/B = recorrido al objetivo / distancia al stop.
- **Dos listados**: «Gatillo de compra» (ordenado por R/B) y «En zona, esperando el gatillo» (pasan los filtros, sin gatillo; ordenado por distancia a la banda). Una empresa una vez (la línea más líquida).
- **Parámetros editables**: los 18 valores (`config_bollinger_lateral.json` = fábrica, `parametros_bl.py` = rangos y reglas cruzadas: media corta < media larga, separación mínima ≤ máxima,
  ruedas para el toque > vigencia del gatillo). El nivel de sobreventa se escribe en positivo (80 = −80). Se cambian en la página (panel de la pestaña); «Correr ahora» manda **solo los que tocaste**
  en la única entrada del workflow, `valores` («clave=valor;clave=valor», coma decimal vale), y si la corrida sale bien quedan guardados en `parametros_bl.json` para las siguientes, incluida la automática.
- **Corridas**: `bollingerlateral.yml`, a demanda y L-V 18:40 (después de SAN MARINO); la segunda pasada la hace el Repaso de madrugada. Si no hubo rueda o faltan datos, saltea y avisa.
  Publica cifrado (`funcion` = `bollingerlateral`) y manda la copia en claro por mail con asunto «Caídas BYMA | Bollinger Lateral | AAAA-MM-DD» (embudo y las dos tablas). Pruebas: `tests_bollinger_lateral.py`.

