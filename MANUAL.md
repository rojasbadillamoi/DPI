# Manual de DPI

Esto es la receta, no la referencia. La lista completa de funciones está en el
[README](README.md); el detalle de cada decisión y sus mediciones, en el
[CHANGELOG](CHANGELOG.md). Acá está lo que necesitas para abrir una imagen y
terminar con una serie cofechada.

---

## El mapa

Cinco pestañas, y el trabajo pasa por ellas en este orden:

| Pestaña | Para qué |
|---|---|
| 📷 **Imágenes y Medición** | Marcar los límites de anillo sobre la imagen |
| 📊 **Co-Datación** | Comparar contra una referencia y encontrar el año del error |
| 🦴 **Skeleton** | Confirmar a ojo antes de aplicar una corrección |
| 📋 **COFECHA** | Diagnóstico de la colección completa |
| 🧭 **Cronología** | Armar la maestra y sus estadísticos |

No tienes que exportar ni cambiar de programa entre una y otra.

### Pantallas pequeñas

Arriba a la derecha, junto a las pestañas, hay dos controles que sirven en
todas:

- `🤏 Compacto` deja solo los íconos de los botones y de las pestañas. El
  nombre de cada uno aparece al dejar el mouse encima, y los que tienen atajo
  conservan su letra (`📍 a` es `Ctrl+A`). Las ventanas que se
  abren un momento —diálogos y los paneles que se despliegan, como el de
  `🔧 Herramientas`— conservan sus palabras. El programa recuerda el modo para
  la próxima vez.
- `🔍 100 %` agranda o achica todo el programa por igual, de 75 % a 200 %:
  letras, botones, íconos y gráficos. Se aplica al reiniciar: `Reiniciar
  ahora` cierra DPI y lo vuelve a abrir con las mismas imágenes y lo medido
  en ellas. Funciona con el modo compacto o sin él.

En una pantalla de 1366 × 768, el modo compacto basta para que todo quepa; en
una más chica, súmale la escala al 85 % o al 75 %.

---

## Instalar

Todo se descarga desde **<https://rojasbadillamoi.github.io/>**, en la
**[página de DPI](https://rojasbadillamoi.github.io/DPI/)**.

**Se instala como cualquier otro programa: doble clic y seguir los pasos.**

| Sistema | Archivo | Qué hacer |
|---|---|---|
| **Windows 10/11** | `.exe` | Doble clic en el instalador y siguiente, siguiente. DPI queda en el menú de inicio. |
| **Debian / Ubuntu** | `.deb` | Doble clic: lo abre el Centro de Software (o GDebi, o el gestor que tengas) y le das instalar. DPI queda en el menú de aplicaciones, con su ícono en el dock. |

No hay que instalar Python ni nada más: los dos paquetes traen todo adentro.

> **Si Windows te muestra un aviso azul** que dice que no reconoce el programa,
> es porque el instalador no está firmado digitalmente —firmarlo cuesta una
> licencia anual—. Clic en **Más información → Ejecutar de todas formas**.

Si prefieres la terminal, el `.deb` también se instala así, y `apt` resuelve
las dependencias solo:

```bash
sudo apt install ./dendro-pixel-interface-dpi_*.deb
```

### Actualizar a una versión nueva en Linux

Si ya tienes DPI instalado, el Centro de Aplicaciones de Ubuntu reconoce el
programa por su nombre y dice **«Instalado»** en vez de ofrecerte la versión
nueva. El paquete sí la trae; es el Centro el que no compara versiones. Hay dos
formas de actualizar:

- **Desde la terminal**, en la carpeta donde descargaste el archivo. `apt` ve
  que es más nuevo y reemplaza el anterior:

  ```bash
  sudo apt install ./dendro-pixel-interface-dpi_2.8.0_all.deb
  ```

- **Sin terminal**: desinstala DPI desde el Centro de Aplicaciones y vuelve a
  instalar el `.deb` nuevo con doble clic.

Desinstalar no toca tu carpeta personal: tus mediciones y tu configuración se
quedan donde están.

### Desde el código fuente

Para macOS, para otras distribuciones de Linux, o si quieres modificar el
programa. Necesitas Python 3.10 o superior. El `.zip` del código está en la
misma página, o clonas el repositorio:

```bash
git clone https://github.com/rojasbadillamoi/DPI.git
cd DPI
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python3 run_dpi.py
```

Por este camino DPI no queda en el menú de aplicaciones. Para que aparezca
—también en Wayland—, córrelo una sola vez:

```bash
python3 instalar_lanzador_linux.py
```

---

## 1. Tu primer radio

![Panel de medición con la imagen, los radios marcados y el gráfico en vivo](manual/01-medicion.png)

### Abrir y calibrar

`📁 Abrir Imagen(es)`. Puedes cargar varias; cada una va en su pestaña.

Lo primero, antes de marcar nada: **confirma los DPI**. El programa los lee de
los metadatos de la imagen, y si no están usa 2400 por defecto. Si ese valor
está mal, todos tus anchos están mal por el mismo factor y nada en el cofechado
te lo va a decir —las correlaciones salen idénticas—.

- `🔧 Herramientas → 📐 DPI` si sabes la resolución del escáner.
- `🔧 Herramientas → 📏 Regla` si no: clic en dos puntos de distancia conocida.

Si te das cuenta después de medir, corrígelo igual: DPI recalcula los anchos del
radio en curso y de todos los radios ya guardados de esa imagen. Los archivos
que ya hayas exportado no cambian; vuelve a exportarlos.

### Marcar

`📍 Medir` (`Ctrl+A`). El **primer clic fija el ancla**, el extremo del radio.
Los clics siguientes van agregando límites desde ahí. No importa si mides de
médula a corteza o al revés; el ancla deja que extiendas en las dos direcciones.

![Barra de modos, puntos marcados y menú de herramientas](manual/02-marcado.png)

Los modos que vas a usar de verdad. La letra entre paréntesis de cada botón,
como en `📍 Medir (a)`, es la que se aprieta junto con `Ctrl`:

| Modo | Atajo | Cuándo |
|---|---|---|
| 📍 Medir | `Ctrl+A` | Marcar límites |
| ➕ Insertar | `Ctrl+W` | Se te pasó un anillo entre dos puntos ya marcados |
| 🖐 Mover | `Ctrl+S` | Un punto quedó corrido. También hace pan de la imagen |
| ✕ Borrar | `Ctrl+X` | Marcaste de más |
| 🔀 Salto | `Ctrl+D` | Grieta o zona ilegible: la distancia no cuenta como anillo |
| ⊘ Quiebre | `Ctrl+E` | Hueco **dentro** de un anillo: suma la distancia, no cierra el anillo |

`Ctrl+Z` / `Ctrl+Y` deshacen y rehacen hasta 50 pasos.

### Los metadatos, en la barra de arriba

**Cód** (8 caracteres), **Dir** (médula→corteza o al revés), y **Médula** /
**Corteza**: cambias uno y el otro se recalcula solo. Los casilleros
🌱 **Médula** y 🪵 **Corteza** indican si la muestra llega *físicamente* al
centro o a la corteza — no es lo mismo que el año, y es el dato que después
necesitas para el pith offset y para el ITRDB. Cada radio guarda los suyos: con
un radio en progreso valen para ese; si no hay ninguno, DPI pregunta si son para
el último que terminaste, para todos o para el próximo.

### Mirar bien

- **Canales y contraste** (`1`–`5` para RGB, R, G, B, Gris). En latifoliadas
  difíciles el canal azul o el rojo separan el límite que en RGB no se ve. El
  ajuste queda guardado por especie y por canal.
- **Negativo** (`Ctrl+I`, en `🎨 Colores`): invierte los tonos. En algunas
  maderas el límite se distingue mejor claro sobre oscuro. Solo cambia lo que
  ves: la autodetección, EW/LW y la intensidad siguen leyendo la imagen
  original.

  ![La misma madera en RGB y en canal rojo](manual/04-canales.png)

- **Vista dividida** (`Ctrl+B`): un segundo panel con su propio zoom. Sirve
  para tener el centro a la vista mientras trabajas en la corteza, o para poner
  dos muestras lado a lado.
- **El gráfico en vivo**: haz clic en un año del gráfico y la imagen se centra
  en ese anillo. Es la forma más rápida de ir a ver un valor que se ve raro.
  Con varios radios, un clic en el nombre de una serie en la leyenda la oculta
  y se lleva también sus correlaciones; otro clic la devuelve. Así comparas un
  solo radio con la maestra. Si ocultas la que hace de maestra, no se muestra
  ninguna correlación.

### Leño temprano y tardío

Si necesitas separar earlywood de latewood, DPI guarda **un límite EW/LW por
anillo**, dentro del anillo ya medido.

- **A mano**: `🍂 EW/LW → 🍂 Marcar EW/LW` (`Ctrl+L`) y clic sobre la línea
  azul del anillo que quieres partir.
- **Automático**: `🍂 EW/LW → 🔍 Auto-detectar EW/LW` procesa todos los anillos
  del radio activo en segundo plano, con barra de progreso y botón de cancelar.
  Busca el punto de **máxima tasa de oscurecimiento** a lo largo del anillo, que
  es la transición EW → LW; si el perfil no muestra oscurecimiento, cae al
  primer cruce por debajo de su media.
- **Borrar todo**: `🍂 EW/LW → 🗑 Eliminar todos EW/LW`.

Cuál de las dos partes es el leño temprano depende del sentido del radio: revisa
que **Dir** esté bien antes de detectar o exportar EW/LW.

Al exportar un radio con límites EW/LW, los anchos de leño temprano y tardío
van además en dos archivos Tucson aparte, `<nombre>_ew.rwl` y
`<nombre>_lw.rwl`; en Excel y CSV, también como columnas `EW_mm` y `LW_mm`. Un
anillo sin límite EW/LW queda vacío, no como leño temprano entero.

Lo automático funciona bien en coníferas con transición marcada y mal en
latifoliadas de porosidad difusa. Revísalo con el mismo criterio que la
autodetección de anillos: te ahorra el grueso, no la revisión.

---

## 2. Autodetección

Para radios limpios ahorra la mayor parte del trabajo. Para los demás, ayuda y
no reemplaza el ojo — asume que vas a corregir.

1. Elige la especie en el combo `🌿` de la barra superior.
2. `🔍 Auto-detectar`. Arriba a la izquierda de la imagen aparece una guía con
   el paso en que vas.
3. Clic en un extremo del radio y clic en el otro: primero el de la médula si
   **Dir** dice médula→corteza, primero el de la corteza si dice al revés.
   Entre los dos clics, una línea y una **franja verde** siguen al mouse: la
   franja es lo que se va a leer, el ancho que se promedia a cada lado de la
   línea. Si ya hay anillos marcados, el primer clic sobre uno de ellos sigue
   desde ahí. `Esc` cancela.
4. Se abre la previsualización. Mueves la **prominencia mínima** hasta que el
   número de anillos detectados sea razonable, y confirmas.

![Previsualización del perfil de intensidad con los límites detectados](manual/03-autodeteccion.png)

Esa ventana es la parte importante: el perfil de intensidad a lo largo del
radio, con una línea roja por cada límite propuesto. Un valle profundo y
angosto es un límite real; una ondulación suave casi nunca lo es.

Si ya tenías puntos en ese tramo, el programa pregunta si reemplazarlos o
insertar sin borrar.

Los parámetros se guardan por especie en `species_profiles.json`. Vale la pena
afinar un perfil por especie la primera vez y reusarlo siempre; el que viene es
genérico para coníferas.

### Entrenarla con radios ya medidos

La búsqueda de siempre pone un límite en cada valle oscuro de un canal fijo.
En coníferas de límite marcado anda; en muchas especies se pierde la mitad de
los anillos o inventa más de los que hay, porque el límite que tú marcas no
está en el punto más oscuro (está en el salto de la madera tardía a la
temprana) y porque el canal que mejor lo muestra cambia con la especie.
`🎓 Entrenar`, al lado del combo de especie, le enseña ambas cosas con radios
que ya mediste.

1. Abre una imagen ya medida de la especie y pulsa `🎓 Entrenar`.
2. Elige la **especie que aprende** (o crea una con `＋`) y los radios que se
   usan. Con `＋ Agregar imágenes medidas…` sumas otras imágenes de la misma
   especie ya medidas, y con `＋ Las otras … medidas de esta carpeta`, de una
   vez todas las de la carpeta de la imagen abierta (úsalo solo si son de la
   misma especie). Sirven las medidas en DPI y las medidas en **CooRecorder**:
   los `.pos` que están al lado de la imagen y la nombran (o tienen su mismo
   nombre) se usan sin importarlos, uno por radio, como en una rodela con
   `BBL101a.pos` y `BBL101b.pos` (en la lista dice «· CooRecorder»); también
   puedes elegir un `.pos` directamente. Entrena con varias imágenes: con una sola, DPI no
   puede saber cómo andará en otras.
3. Ajusta el **ancho de la franja**. Sobre la imagen, la **franja verde** es lo
   que DPI va a leer en cada radio y las rayas blancas son tus límites. Los
   saltos y las grietas (en gris) no se leen, y los límites EW/LW no cuentan
   como límites de anillo. **Si marcaste los límites con lápiz**, mira que la
   franja no pase sobre las marcas: el grafito cambia el color justo en cada
   límite, y DPI puede aprender la raya de lápiz en vez del anillo y fallar
   después en madera sin marcar. Si las toca, angosta la franja o usa radios
   medidos al lado de las marcas. La ventana lo recuerda en naranjo.
4. `▶ Comenzar`. DPI lee la franja en nueve filtros: gris, rojo, verde, azul,
   L\* (luminosidad), a\* (verde–rojo), b\* (azul–amarillo), saturación y brillo
   máximo. En cada uno promedia cómo se ve la madera alrededor de tus límites
   (la **firma** del límite), la busca en el resto de la franja como lo haría
   en una imagen nueva, y cuenta cuántos de tus límites encuentra y cuántos
   inventa.
5. Revisa el resultado y `💾 Guardar`.

El resultado tiene tres partes. La **tabla** pone primero el filtro que
conviene guardar (el que mejor anduvo con todas las imágenes juntas):
*Acierto (F1)* junta lo encontrado y lo inventado (1 es perfecto),
*Encontrados* es la parte de tus límites que marcó, *Inventados* la parte de
lo que marcó que no era un límite tuyo, y *Error* la distancia media a tu
límite cuando acierta. El **gráfico** muestra la firma: cómo cambia el filtro
alrededor de un límite, de la médula (izquierda) a la corteza (derecha). Y
sobre la **imagen** queda lo que habría marcado: ● verde lo encontrado, ○ rojo
lo que se le pasó, ✕ naranjo lo que inventó. Si eliges otro renglón de la
tabla, se ve y se guarda ese filtro.

El puntaje es honesto: cada imagen se prueba con lo aprendido solo de las
*otras* (la firma, el ancho de la firma y el umbral), como si fuera una imagen
nueva; en las pruebas, lo que dijo la ventana y lo que se consiguió después en
imágenes nuevas difirió en 0,02 o menos. Con una sola imagen se deja fuera un
radio a la vez, y eso **no dice cómo andará en otras imágenes**: en una
araucaria, lo aprendido de una sola imagen marcó 0,65 en la ventana y acertó
0,45 en otra imagen, donde el método de siempre acertaba 0,89.

Arriba de la tabla dice también cuánto acierta el **método de siempre** (los
valles, con el perfil de la especie) en los mismos radios. Si lo aprendido no
lo mejora, la ventana avisa en naranjo que no conviene guardarlo; pasa, por
ejemplo, en imágenes donde los valles ya aciertan casi todo. También avisa si
las imágenes tienen resoluciones muy distintas.

**Entrena con muestras como las que vas a medir**: de la misma especie, del
mismo tipo (tarugos o rodelas), con la misma preparación, digitalizadas igual
y marcadas igual. En lenga, cada tarugo con lo aprendido de los otros tres
acertó 0,71 (los valles, 0,17), pero lo aprendido de los tarugos no encontró
casi nada (0,02) en una imagen de 14 cm de ancho, y en una foto de otra
resolución acertó menos que los valles. Si mides de las dos clases,
conviene una especie para cada una (por ejemplo «Lenga · tarugos» y «Lenga ·
rodelas»): en ciprés, lo aprendido de las rodelas acertó 0,68 en los tarugos,
y lo aprendido de los mismos tarugos, 0,89. **Lo aprendido de otra especie puede andar peor que el método de
siempre**: lo de lenga acertó 0,01 en *N. fernandeziana*, donde los valles
acertaban 0,26–0,44, y lo de sándalo, nada en lenga ni en araucaria.
Revisa que la especie elegida sea la de la muestra antes de autodetectar.
**¿Cuántas imágenes?** Con una sola, lo aprendido acertó en otras imágenes
menos y muy distinto según cuál fuera; con dos a cuatro de la especie ya se
acercó a lo que se logra con todas. En araucaria, con una imagen acertó 0,70
en las otras (entre 0,60 y 0,75), con dos 0,75 y con 32, 0,77.

Prueba también dos o tres anchos de franja: la más ancha promedia más madera
y ayuda en especies de límite tenue, pero en un tarugo torcido se sale de la
madera. En escaneos de 2400 dpi anduvieron mejor entre 41 y 61 px.

Desde ahí, `🔍 Auto-detectar` con esa especie usa lo aprendido. La vista
previa muestra el filtro a lo largo de la línea y, abajo, cuánto se parece la
madera a la firma en cada punto; en vez de la prominencia mueves el **umbral
de parecido**, que viene aprendido (moverlo solo cambia esa vez). Arriba
recuerda de qué especie es lo aprendido, y avisa si la imagen tiene una
resolución muy distinta de las del entrenamiento (con más del doble o menos
de la mitad de px/mm suele no servir).

**El sentido importa.** La firma de muchas especies no es simétrica: madera
tardía oscura que termina de golpe en la temprana clara. Leída al revés, cada
límite queda unos píxeles corrido. Por eso el primer clic va en el extremo que
dice **Dir**, y si sigues desde un anillo ya marcado el sentido sale de hacia
dónde va el segundo clic. Si en la vista previa todos los límites quedan
corridos hacia el mismo lado, `⇄ Invertir sentido`.

En `⚙` se ve lo aprendido por la especie, se puede dejar de usar (vuelve la
búsqueda de valles, con sus parámetros) o olvidar.

---

## 3. Médula faltante

Cuántos anillos hay entre el primer anillo que mediste y el centro real.

![Estimación de médula por arco, con el círculo ajustado y el centro estimado](manual/05-medula.png)

`🔧 Herramientas → 🎯 Anillos al centro` (`Ctrl+P`), y eliges método:

- **Arco**: marcas 3 o más puntos sobre la curvatura interna visible. Ajusta el
  círculo por mínimos cuadrados y te muestra el centro en vivo mientras marcas.
  En la captura se dejaron sin medir los 9 anillos de más adentro para poder
  comparar: el centro cae en la médula, pero estima 6 anillos y no 9, porque
  los del centro son más angostos que el promedio de los que se usan.
- **DAP manual**: para tarugos rectos sin curvatura. Ingresas el diámetro.

En la misma ventana eliges cómo pasar de milímetros a anillos: con el ancho de
los anillos medidos junto al arco (RG, BAI o el promedio de los dos) o con una
**serie de referencia**, que usa el crecimiento de los años que faltan en vez de
suponer un ancho constante. Es lo más realista cuando tienes una referencia
cofechada.

La referencia es la que está de **Maestra en el panel del gráfico**. Si quieres
otra, elígela en la lista: un radio ya medido en la imagen, la referencia
cargada —aparece con el nombre de su archivo— o un archivo nuevo con
`📂 Subir otra…`. Debajo de la lista dice qué
años cubre; si no tiene los anteriores a tu primer anillo, no sirve para estimar
y se usa el otro método.

> **El cálculo no se guarda solo.** Al terminar de marcar, aprieta `Enter`: se
> abre la ventana con todos los métodos, el rango de incertidumbre y el valor
> propuesto, que puedes cambiar. `Aceptar` lo guarda; `Esc` sobre la imagen lo
> cancela.

La estimación queda guardada con el radio y en el archivo auxiliar que acompaña
al `.rwl`. **Los anillos medidos conservan sus años y los estimados no entran al
`.rwl`**, y es a propósito: ese archivo lleva anchos medidos, y meter anillos
estimados contaminaría el cofechado de toda la colección. Para borrarla,
`🔧 Herramientas → ↩ Deshacer estimación`.

---

## 4. Varios radios y exportar

Para una sección con radios A, B, C:

1. Mides el primero.
2. `✅ Terminar Radio`, le das identificador.
3. El lienzo queda limpio para el siguiente. Los terminados quedan superpuestos
   en colores distintos, y los activas o apagas desde la lista de la derecha
   (el que apagas sigue apagado aunque hagas zoom).

El gráfico de abajo sigue al radio que estás midiendo. Si los otros radios están
en años muy distintos (por ejemplo, uno ya fechado y el nuevo desde el año 0),
muestra solo el que mides; `⟲ Ver todo` los muestra juntos. Si pones tu propio
zoom, se respeta, y la vista avanza solo cuando el anillo nuevo se sale por el
borde.

`💾 Exp` exporta un radio en Tucson (`.rwl`/`.txt`), CSV, Excel o `.pos`. El
`.pos` lleva los puntos de la corteza hacia la médula, como lo guarda
CooRecorder, aunque el radio se haya medido desde la médula: así lo leen
bien CooRecorder y dplR. Al revés, `📥 Cargar .pos` deja **Dir** en
Corteza→Médula (o según la médula, si el archivo la trae), y los años quedan
bien sin tocar nada; los `.pos` que exportaba DPI hasta la 2.7 se cargan como
antes. Las anomalías, los casilleros de médula/corteza y el pith offset se
guardan con la imagen, en cada radio, y vuelven al abrirla. Al exportar van
además a un archivo lateral oculto, `.<nombre>.anom.json`, que queda junto al
`.rwl`. Una anomalía sigue a su anillo si cambias los años del radio, o si
agregas, borras o mueves un límite.

Arriba, en **Especie**, anotas la de la muestra: eliges una de la lista o
escribes otra, que queda en la lista para la próxima vez. Vale para todos los
radios de la imagen, se guarda con ella y va en ese mismo archivo lateral, como
en DendroLen. Si la dejas vacía, el archivo dice «No registrada». No tiene que
ver con el perfil `🌿` de la autodetección, que puede llamarse «Lenga · tarugos».

En la misma ventana, `📦 Exportar todo…` guarda **todos los radios
terminados** de la imagen de una vez, de dos maneras:

- **Un archivo por radio**: eliges el formato y la carpeta, y cada radio va a
  su propio archivo con el identificador que le diste (`ACI01A.rwl`,
  `ACI01B.rwl`…). Si alguno ya existe, pregunta si reemplazarlos o dejarlos.
- **Todos en un archivo**: un `.rwl` con una serie por radio, o un Excel o CSV
  con los años en la primera columna y una columna por radio, como
  [`🔗 Unir .rwl`](#10-unir-archivos). Sugiere de nombre el comienzo común de
  los radios (`ACI01` para `ACI01A`, `ACI01B`…).

El radio en progreso no entra: termínalo antes. En Tucson el código de la serie
dentro del archivo tiene 8 caracteres; si dos radios comparten los primeros 8,
el aviso final te lo dice.

El progreso se guarda solo mientras mides, en un archivo lateral junto a la
imagen. Si se cierra el programa, al reabrir la imagen está todo.

### Revisar la serie antes de guardarla

`📤 Enviar ▾`, junto a `💾 Exp`, pasa la medición a
[Co-Datación](#5-co-datación) o a [COFECHA](#8-cofecha) sin guardarla en un
archivo y sin terminar el radio. El menú ofrece el que estás midiendo, el que
tengas elegido en la lista de radios y, si hay más de uno, todos los de la
imagen. La serie lleva el código de la barra de arriba, o el identificador del
radio si ya lo terminaste. Va el ancho total; EW/LW y anomalías solo salen con
`💾 Exp`.

En la pestaña de destino queda en *cursiva*, para distinguirla de las que
vienen de un archivo. Si después mueves una marca, envíala otra vez: se
actualiza la misma serie, aunque le hayas cambiado el nombre al terminar el
radio. No se actualiza sola.

Cuando esté lista, lo mejor es corregir las marcas sobre la imagen y guardar con
`💾 Exp`. También puedes guardarla desde Co-Datación, pero lo que corriges ahí no
cambia la imagen: DPI te avisa que en la medición no se ha guardado, te dice qué
cambiaste y con `Ir a la medición` te lleva al radio, en ese año.

### Excentricidad e inclinación de la rodela

`🔧 Herramientas → ⊙ Excentricidad de la rodela` abre la rodela con un panel
**Qué calcular**: cuatro análisis que se marcan por separado, porque responden
preguntas distintas y necesitan datos distintos. Lo que no se puede calcular
con lo medido aparece desactivado y dice qué falta; si solo se pudo medir un
radio, se aplica lo que se puede. «❓ Qué calcula cada análisis y cómo se lee»
lo explica dentro del programa.

| Análisis | Necesita | Entrega |
|---|---|---|
| Forma de la rodela | el borde | excentricidad de la elipse ajustada (0 = círculo), razón de ejes, diámetros mayor y menor |
| Posición de la médula | el borde y la médula | dónde está la médula: 0 centrada, 1 en el borde, y hacia qué lado |
| Forma y médula año a año | tres radios o más desde la médula | las mismas medidas con el borde de cada año |
| Año de inclinación | dos radios o más | el año en que un lado empezó a crecer más que el otro, y qué tan claro es |

**Borde y médula.** El **borde** (verde) y el **centro** (azul) los pone el
programa: en un escaneo el borde se ve solo. Si no calzan, arrastra los puntos;
si la rodela está sobre un fondo de color parecido y el borde no sale, usa
«Marcar el borde a mano»: clics alrededor del borde, en orden, y vuelves a
pulsar el botón para terminar. La **médula** (roja) sale del inicio de los
radios guardados; si no hay, pulsa «Marcar la médula» y haz clic sobre ella.
La posición de la médula se mide sobre el borde real, no sobre la elipse, para
que una rodela lobulada no la desvíe. Si solo marcas el año de inclinación, el
programa no busca el borde.

**Año de inclinación.** Un árbol inclinado forma madera de reacción y crece
más de un lado: en coníferas pendiente abajo, en latifoliadas pendiente arriba.
El índice (a − b)/(a + b) compara año por año el radio ancho (a, el más largo)
con otro (b): vale 0 si crecen igual y sube cuando a crece más. Un aumento
brusco marca el año de la inclinación (Braam et al., 1987). Puedes elegir el
par:

- **El ancho y uno perpendicular**, a unos 90°: el original de Braam. No
  necesita el lado estrecho, que en una rodela excéntrica casi nunca se puede
  medir (Tumajer y Treml, 2013).
- **El ancho y el opuesto**: usa el lado estrecho, si se pudo medir. El cambio
  se marca más, porque ese lado además crece menos. Equivale al índice de
  Alestalo (1971).
- **Todos los pares**: prueba cada par y muestra el de cambio más claro.
  Sirve cuando no sabes hacia dónde se inclinó el árbol o el cambio no se ve a
  simple vista.

El año es el de mayor diferencia entre la media del índice en los 10 años
desde ese año y en los 10 anteriores (la ventana se cambia). La **p** dice con
qué frecuencia una serie sin inclinación, con la misma variación y persistencia
de un año al siguiente, da un aumento así de grande en algún año; con varios
pares se corrige además por haber elegido el mejor. Menos de 0,05: cambio
claro; de 0,05 a 0,10: posible; más: no se distingue de la variación normal.
Sobre la imagen, el radio ancho del par se pinta naranjo y el otro celeste.

Qué tan preciso es: en pares simulados con el ruido de rodelas reales, con el
lado ancho creciendo un 80 % más desde un año conocido, el año quedó a ±3 del
verdadero en 33 de 40, tanto si la inclinación duraba como si se pasaba en 15
años; sin inclinación, p < 0,05 salió en 1 de 100. Con un aumento del 40 % el
año se pierde la mitad de las veces. Úsalo para saber dónde mirar, y confírmalo
con la madera de reacción.

Lo que corrijas queda guardado con la imagen. Se exportan un resumen con lo
marcado, la serie anual (`_anual.csv`: el índice del par y la forma y la médula
año a año) y, si se probaron varios pares, uno por par (`_pares.csv`).

---

## 5. Co-datación

![Pestaña de co-datación: series superpuestas arriba, correlación móvil abajo](manual/06-codatacion.png)

Cargas las series (`.rwl`, `.txt`, `.wid`), designas una como maestra, y el
panel de abajo muestra la **correlación móvil**: la r de cada ventana de 40
años a lo largo de la serie. La que estás midiendo puedes traerla
[sin guardarla](#revisar-la-serie-antes-de-guardarla).

Los colores de los segmentos:

- **Verde** — bien cofechado (`r ≥ 0.40`).
- **Rojo** — probable error de fechado (`r ≤ 0.25`).
- **Amarillo** — hay otra posición que mejoraría la correlación: huele a anillo
  faltante o sobrante.

Lo primero que hay que leer no es el color sino la **forma de la caída**:

> Una caída que **se recupera** sola más adelante es un error de datación —un
> anillo de más o de menos que después se compensa—. Una caída que **no se
> recupera** es otra cosa: supresión, daño, serie mal asignada. El localizador
> de quiebres sirve para la primera, no para la segunda.

**Máx corr** (3 por omisión) es cuántos anillos de más o de menos se buscan,
como máximo, en un mismo año. Lo respetan las dos búsquedas, la de
correcciones y el localizador de quiebres, así que ninguna sugerencia pide más.
Con 3 se cubre casi todo error real, y buscar más lejos empeora un poco los
errores pequeños: con ±10, una de cada siete series con un solo anillo ausente
recibía una zona que pedía más de tres. Si sospechas un error mayor, por
ejemplo una serie corrida varios años, súbelo (hasta 20). Si el informe
encuentra un error y sospecha que es mayor que el máximo, lo avisa sin
sugerirlo: cuando la corrección llega al máximo, o cuando buscando hasta ±10
la serie calza claramente mejor («Sube Máx corr a 5 y vuelve a co-datar»).

### Mover una serie año a año

Bajo el gráfico de arriba están los botones **−** y **+**. Mueven la serie
seleccionada —la fila azul de la lista— un año hacia el pasado o hacia el
presente, y si los dejas presionados recorren varios años seguidos. Así ves cómo
calza con la cronología sin volver a escribir el año de inicio. Con dos series
marcadas, la correlación móvil se recalcula sola al soltar el botón.

Al lado aparece cuántos años lleva movida la serie, y `↺ Volver` la deja donde
estaba. Las cronologías no se mueven: son la referencia.

Moverla cambia su datación de verdad: lo que exportes sale con los años nuevos,
y restaurar las correcciones de anillos no deshace el movimiento. Las sugerencias
pendientes de esa serie se borran, porque estaban calculadas para los años
anteriores.

### Series en mm junto a una cronología en índice

Si en el gráfico conviven índices y anchos en mm, los mm pasan a un eje a la
derecha, con su propia leyenda, y el izquierdo queda para el índice (RWI). Cada
curva usa todo el alto del gráfico, y el zoom las mueve juntas. Si todas están en
la misma unidad, hay un solo eje. La figura que descargues sale igual.

Las cronologías que crea DPI son siempre índice. Una cargada desde un archivo se
reconoce por su media: entre 0.9 y 1.1 cuenta como índice. Si tienes una
cronología cruda cuya media cae justo ahí, irá al eje izquierdo rotulada como
índice; los datos no cambian, solo el rótulo del eje.

### Buscar referencias en una carpeta

Cuando no sabes contra qué cronología datar una serie —una muestra de un sitio
nuevo, una pieza de madera sin fecha—, **🌎 Buscar referencias en una carpeta**
la compara con todas las cronologías de una carpeta y sus subcarpetas: `.crn`,
colecciones `.rwl`/`.txt` y cronologías exportadas por DPI. Todo pasa por la
misma estandarización de la pestaña COFECHA, y cada colección se vuelve una
maestra como la de COFECHA. Si la serie o su árbol están dentro de una
colección, esa maestra se arma sin ellos, para que la serie no se compare
consigo misma; la columna «Sin (fuga)» dice qué se sacó. La primera vez que se
lee una carpeta tarda (33 colecciones con unas 3600 series, nueve segundos);
después queda en caché y la búsqueda toma uno o dos.

- **Fechada**: prueba la serie en su datación y unos años a cada lado. El
  ranking va por la t en su datación; si las referencias juntas prefieren otra
  posición, lo dice arriba.
- **Flotante**: prueba todas las posiciones con el solape mínimo que no
  terminen después del año en curso. Una referencia sola, con cientos de
  posiciones probadas, puede dar una t de 3,5 por azar; por eso la posición la
  deciden **todas juntas**: en cada posición se combinan las t de todas las
  referencias, y se mide cuánto se separa la mejor de la siguiente, en
  desviaciones de las posiciones probadas. Con una separación de 3 o más la
  posición queda **respaldada**; entre 2 y 3, **probable**; bajo 2, no hay
  posición clara.

Medido dejando fuera el sitio de cada serie, con segmentos flotantes de 100 y
200 años de 39 series de 7 sitios, contra las otras 32 colecciones: las
respaldadas acertaron 39 de 39; las probables, 8 de 9; bajo 2, 9 de 30. Con 200
años acertó la posición en 33 de 39 series; con 100, en 23 de 39.

Con coordenadas del sitio aparece la distancia a cada referencia y se puede
limitar a un radio. Las coordenadas de las referencias salen del encabezado
ITRDB del archivo o de una **tabla de sitios**: un CSV con código, latitud y
longitud, por ejemplo la ficha que DPI exporta para DendroRed. El código se
busca en el nombre del archivo.

«📚 Cargar como cronología» agrega la referencia elegida a la lista, y
«📅 Aplicar esta posición» re-data la serie; queda en el historial con la
referencia, la t y la separación. Un candidato no es una datación: confírmalo
en el skeleton y en el cofechado serie a serie.

---

## 6. Cuando una serie no cofecha

Esta es la parte que distingue a DPI, y conviene seguirla en orden.

1. **Mira la correlación móvil** y decide de qué tipo es el problema (arriba).
2. **Buscar anillos faltantes o sobrantes**, con el máximo en 1 o 2 para
   empezar. Subirlo sin necesidad solo agrega hipótesis.
3. **Lee el informe antes que la tabla.** La tabla da años; el informe dice
   *cuántos* anillos, *en qué dirección* y *con cuánto respaldo*. Te va a decir
   «hay que insertar 1 anillo entre 1847 y 1863», no «+1». Y si la mejora no
   supera lo que la misma búsqueda gana en las otras series fechadas del sitio,
   te va a decir que la serie es **compatible con estar bien fechada**: en ese
   caso no corrijas sin otra evidencia.

   El umbral se mide sobre las otras series cargadas (en el panel, en la
   pestaña Cronología o con «📊 Series de referencia»), cada una comparada con
   la cronología **sin su árbol**, y mira dos cosas: cuánto mejora la
   corrección y si algún segmento calza mejor corrido unos años, que es la
   bandera B de COFECHA. El largo de esos segmentos es el de la pestaña
   COFECHA. Con nueve o más series de más de 30 anillos, el informe deja pasar
   alrededor de un 5 % de series bien fechadas. Si los segmentos muestran un
   error pero ninguna corrección única lo arregla, el informe lo dice y te
   señala el segmento: puede ser un desfase de toda la serie o dos errores que
   se compensan.
4. **Mira el perfil del quiebre.** Si es un pico angosto, el año está
   determinado. Si es una meseta, elegir un año sería falsa precisión — revisa
   el rango completo.
5. **Empieza por los años que te ordena**, no por el principio de la ventana.
   En `💡 Sugerencias`, «Ordenar candidatas» elige cómo:
   - **Por probabilidad**, el de omisión: combina la correlación de cada año
     con lo propio que es su ancho del tipo de error.
   - **Por correlación**: primero el año donde la corrección deja la mejor
     correlación con la referencia.
   - **Por ancho**: si falta un anillo, primero los años más estrechos de la
     cronología, porque un ausente aparece donde el árbol casi no formó leño;
     si sobra, los más anchos, porque un falso es una banda intra-anual.
   - **Por año**: de la corteza hacia la médula, para recorrer la muestra en
     orden.

   Medido con las seis cronologías de validación, con el error puesto en el
   tipo de año donde ocurre, el año verdadero quedó entre los cinco primeros en
   el 76 % de los ausentes **por probabilidad**, el 59 % por correlación y el
   51 % por ancho; el primer candidato quedó a 3 años del verdadero ordenando
   por correlación o probabilidad, y a 11 ordenando solo por ancho. Si el error
   puede estar en cualquier año, ordena **por correlación**.
6. **Confírmalo en el skeleton.** La decisión final es visual.
7. **Vuelve a COFECHA** y verifica que el segmento quedó limpio.

Las correcciones se aplican **en memoria**: puedes probar el efecto en la
correlación móvil sin tocar los archivos del disco.

### El historial de cambios

Todo lo que le pasa a una serie en Co-datación queda anotado: con qué archivo
entró, cada anillo insertado o eliminado, cada re-datación (desfase, − / +, año
base), lo hecho en el editor de anillos o en el skeleton, y las restauraciones.
De una corrección sugerida quedan también la referencia, el puesto de la
candidata en la tabla, el diagnóstico y el veredicto del informe, la r antes y
después, y los parámetros de la búsqueda (ventana, máximo, anclaje, orden de las
candidatas, largo de segmento y modo COFECHA). **📜 Historial**, al lado de
«Exportar Seleccionada», lo muestra; si hay una serie seleccionada, abre con esa.

Cada evento guarda una **huella** de los años y valores de la serie antes y
después. Si el «antes» de un cambio no calza con el «después» del anterior, la
serie cambió por un camino que el historial no vio, y aparece en rojo como
**cambio sin registrar**.

Se exporta de dos formas. El **CSV** es la tabla, para leer o adjuntar. El
**JSON completo** agrega las versiones de DPI, Python, numpy y pandas, y cada
serie tal como se cargó y como está ahora: con eso se puede rehacer o revisar
cualquier corrección sin el archivo original. Al exportar una cronología, sus
metadatos (el `.json` oculto que la acompaña) llevan los cambios hechos a sus
series en la sesión.

Además, DPI escribe el historial a medida que ocurre en un archivo por sesión
(`~/.local/share/moicedrus-dpi/historial` en Linux, `%APPDATA%\moicedrus-dpi\historial`
en Windows), así que no se pierde si el programa se cierra sin aviso. «📂
Carpeta de sesiones» la abre; esos archivos se pueden borrar cuando quieras.

### Qué tan confiable es

Con errores introducidos en años conocidos sobre cuatro especies:

| escenario | la zona contiene el año | signo correcto |
|---|---|---|
| 1 anillo ausente o falso | 92–100 % | 83–100 % |
| 2–3 anillos del mismo tipo | 92–100 % | 67–100 % |
| ausente + falso que se cancelan | 42–45 % | — |

El último caso es un límite real del método: si los dos errores se compensan,
el desplazamiento neto es cero y ninguna partición lo revela. **En esos casos
el programa se calla en vez de inventar**, y eso es justamente lo que quieres.

Y antes de pronunciarse, la búsqueda se contrasta contra el azar: DPI mide
cuánto gana la misma búsqueda aplicada a las otras series de la colección, que
ya están fechadas, y solo habla si lo supera. Eso deja 0–11 % de falsos
positivos con 78–100 % de detección.

---

## 7. Skeleton

![Diagrama de skeleton-plot comparando la serie flotante con la referencia](manual/08-skeleton.png)

El método clásico, digitalizado. Eliges referencia y serie flotante, el
programa prueba desfases y te muestra el mejor, con la r, el GLK y el t de
Baillie-Pilcher de cada tramo.

Dos usos:

- **Confirmar una corrección** antes de aplicarla: las marcas rojas de «falta 1
  anillo» aparecen sobre el año propuesto y ves si calza con los anillos
  angostos de la referencia.
- **Enseñar.** Es lo primero que se pasa en un curso de dendro y casi nadie lo
  tiene digitalizado.

---

## 8. COFECHA

![Pestaña COFECHA con la lista de series y el informe](manual/07-cofecha.png)

Cargas todas las series juntas y `▶ Analizar colección`. El maestro se
recalcula excluyendo cada serie —leave-one-out—, igual que COFECHA.

Las series se cargan con `📂 Cargar series…` o arrastrando los archivos desde el
administrador de archivos hasta cualquier parte de la pestaña. También puedes
arrastrar la carpeta: se toman los archivos de series que tiene directamente
dentro, no los de sus subcarpetas. Se suman a las que ya estaban, y una serie
con el mismo nombre se reemplaza por la del archivo. Si ya había un informe, se
vuelve a calcular solo al agregar o quitar series. Bajo la lista queda cuántas
eran nuevas, cuántas se actualizaron y cuáles. La que estás midiendo puedes
traerla [sin guardarla](#revisar-la-serie-antes-de-guardarla).

Lo que cargas junto queda en orden alfanumérico, y lo que agregas después va
arriba, en la lista y en el informe. El Nº de cada serie es su lugar en la lista,
así que cambia al agregar otras; si comparas con una corrida de COFECHA, guíate
por el código.

Las opciones por defecto (spline 32 años, segmentos de 50 con avance de 25,
logaritmos, modelo autorregresivo) son las de COFECHA. Cámbialas solo si sabes
por qué. El largo de segmento queda guardado, y el informe de Co-datación usa
el mismo para su alarma por segmentos.

El primer y el último segmento de cada serie se calculan como en COFECHA: desde
el primer año de la serie y hasta el último, con el largo completo, aunque en
la tabla aparezcan bajo la columna de la grilla.

**Cómo leer la salida.** La columna que importa es **Corr con Maestra**. Las
dos mitades de la tabla, «Sin filtrar» y «Filtrada», no son dos análisis: la
filtrada es la serie que se pone a prueba —índice del spline, con la varianza
estabilizada y el modelo AR—, antes del logaritmo. COFECHA informa en esas
columnas valores algo mayores; es diferencia de reporte y no afecta a ninguna
correlación ni al marcado de segmentos.

La columna **N° Marcas** es por dónde empezar: son los segmentos que cayeron
bajo el umbral. Ojo con la trampa de siempre —COFECHA marca segmentos también
en series bien fechadas—, y por eso el paso siguiente es el localizador de
quiebres y no corregir a ciegas.

**Seguir una serie por el informe.** Elígela en la lista de la izquierda y sus
líneas se marcan con un color tenue en todas las partes donde sale. Con `Ctrl`
puedes elegir varias, hasta ocho, cada una con su color. Con `▶` y `◀` (o `F3` y
`Mayús+F3`) vas de un lugar al otro: de sus segmentos en la Parte 5 a su bloque
de la Parte 6, por ejemplo. Las partes 3 y 4 son de la maestra y no llevan
marcas.

Para encontrarla está el buscador de arriba (`Ctrl+F`). Escribe el código, entero
o una parte, o un número. Con un número salen primero las que lo llevan en su
código —con `4`, `COS04A`— y después la que tiene ese Nº en el informe. `Enter`
va a la primera de la lista, y otra vez `Enter` a la que sigue.

`💾 Exportar informe (.OUT)` entrega el archivo de siete partes, el mismo que
ya sabes leer. Para agrandar o achicar la letra del informe: `A+` y `A−` bajo
el texto, `Ctrl` y la rueda del ratón, o `Ctrl++`, `Ctrl+−` y `Ctrl+0`. El
tamaño queda guardado.

**Fidelidad y velocidad.** Reimplementado desde el artículo de Holmes (1983) y
el manual de la DPL, no desde el código de COFECHA; un paso que el manual no
menciona, la estabilización de la varianza, se dedujo de la maestra que guarda
COFECHA 4.04P. Contra corridas reales de seis cronologías, «Corr con Maestra»
queda a 0,007 de la de COFECHA en promedio sobre 484 series (0,006 con
segmentos de 50 años), y de los 208 segmentos que marca COFECHA, DPI marca
196, más 14 que COFECHA no marca. La serie maestra de las Partes 3 y 4
coincide con la que guarda COFECHA. 1600 series en 8,8 segundos, en segundo plano y con
botón de cancelar.

---

## 9. Cronología

Seleccionas las series de la izquierda, eliges tipo, estandarización y
agregación, y `⚙ Generar cronología`. Salen las tres curvas —raw, standard,
residual— y la EPS móvil sobre el mismo gráfico.

El Rbar, la EPS y la SSS se calculan siempre sobre índices, nunca sobre los
anchos: con el tipo raw la cronología es de anchos, pero esos números salen de
los índices del método de estandarización que elijas, y el panel lo indica. Dos
series en milímetros covarían por sus tendencias de edad aunque no compartan
señal año a año.

![Pestaña Cronología con una cronología de 1239 años](manual/10-cronologia-qlh.png)

Arriba van **Cofechada por** y **Última revisión**. El nombre queda guardado
para la próxima vez; la fecha se toma sola del archivo de series modificado más
recientemente, y si la cambias a mano se respeta la tuya. Los dos viajan con la
cronología exportada.

`📤 Ficha para DendroRed` guarda los datos de la cronología en el formato que
importa [DendroRed](https://dendrored.github.io): período, primer año con EPS ≥
0,85, árboles, radios, intercorrelación y sensibilidad media calculadas como
COFECHA, Rbar, EPS, estandarización, quien cofechó (que en DendroRed es el
autor) y la última revisión. Te pide lo que DPI no sabe: código del sitio,
especie, responsable y, si el sitio todavía no está en DendroRed, sus
coordenadas. `🌐 Subir a DendroRed` abre la pestaña Importar de la página, donde
inicias sesión y cargas la ficha.

El panel de **Información / metadatos**, a la derecha, es la parte que hay que
aprender a leer. Ahí están las dos cosas que suelen darse por sabidas y casi
nunca se miran:

### El Rbar está separado por árbol

Dos radios del mismo árbol comparten el individuo, no solo el sitio. Contarlos
como réplica independiente infla el Rbar, la EPS y la SSS. Por eso DPI informa
tres números y no uno (las dos colecciones de las capturas, con «Todas» y
exponencial negativa; con «Todas» el panel muestra los de la residual):

| | QLH, 69 series de 46 árboles | COS, 43 series de 29 árboles |
|---|---|---|
| entre radios del mismo árbol | 0,691 | 0,543 |
| **entre árboles** | **0,325** | **0,226** |
| efectivo | 0,351 | 0,254 |

El del medio es el honesto. El primero mide cuánto se parece un árbol a sí
mismo, que siempre es mucho, y es el que infla todo lo demás si lo usas sin
pensar.

### La EPS y la SSS no dan la misma respuesta

![La misma pestaña con una colección más corta](manual/11-cronologia-cos.png)

La EPS compara tu cronología contra una población infinita de árboles; la SSS,
contra la colección que realmente tienes. Y no se ordenan igual:

| | EPS ≥ 0,85 desde | SSS ≥ 0,85 desde |
|---|---|---|
| **QLH** (773–2011) | 798 | **1202** |
| **COS** (1807–2024) | 1932 | **1903** |

En QLH son 404 años de diferencia, y en direcciones contrarias entre las dos
colecciones. No puedes sustituir una por la otra. **Para decidir desde qué año
usar tu cronología, la SSS es la pregunta correcta**, porque pregunta por la
colección que tienes en la mano.

La SSS se calcula sobre árboles, como `sss()` de dplR con los códigos de
árbol: cuenta cuántos árboles tienen algún radio medido en cada año y usa el
Rbar efectivo. Las cronologías guardadas con una versión anterior a la 2.6.0
no traen ese conteo; DPI lo aproxima hasta que las vuelvas a generar.

### Curvas de ajuste negativas

Si una curva de ajuste cruza cero o se le acerca, el índice se dispara. DPI
descarta la curva completa —como ARSTAN y dplR— y abre un diálogo con las cinco
curvas superpuestas para que elijas otra, por grupo o por serie.

**Alcance:** esto es para cofechar y para ver cómo va la colección. No pretende
reemplazar a ARSTAN para la cronología que vas a publicar.

---

## 10. Unir archivos

![Diálogo de unión de archivos Tucson](manual/09-unir.png)

Combina varios Tucson en uno. Si hay códigos repetidos entre archivos, tres
salidas: renombrar con sufijo (`_2`, `_3`, o pegado, `CLL402A2`, cuando el `_`
no cabe en los 8 caracteres del ID), quedarse con la primera aparición,
o promediar por año — esta última **solo** si de verdad son re-mediciones de la
misma serie.

El casillero de ordenar lee `QLH107A` como tres cosas —sitio, árbol, radio— y
no como una cadena. Alfabéticamente saldría `COS1, COS10, COS2`. Sirve también
para ordenar un archivo ya unido.

---

## 11. Sacar las figuras

El botón `💾 Descargar` está en la barra de zoom, bajo los gráficos. **No es una
captura de pantalla**: DPI vuelve a dibujar la figura con matplotlib, así que la
calidad no depende del tamaño que tenga la ventana en ese momento.

| Opción | Qué elegir |
|---|---|
| **Paleta** | Claro, Oscuro, Alto contraste o Sepia. Son las mismas de Veta, para que las figuras de las dos herramientas se vean como parte del mismo trabajo. |
| **Formato** | PNG para pegar en un documento; SVG o PDF si quieres una figura vectorial que se pueda editar después. |
| **Resolución** | 300 dpi es lo que piden casi todas las revistas. Solo afecta al PNG: SVG y PDF son vectoriales y el control se desactiva solo. |
| **Tamaño** | Ancho y alto en centímetros, 24 × 12 por omisión. En centímetros y no en píxeles porque así es como las revistas piden el ancho de columna. |

Dos detalles que ahorran trabajo:

- **Puedes trabajar en oscuro y exportar en Claro o Sepia.** La paleta de la
  figura es independiente del tema del programa.
- **Se exporta exactamente lo que estás viendo.** Si ocultaste una serie desde
  la leyenda, no sale en la figura. Si el gráfico tiene eje derecho, la figura
  también.

Las preferencias —paleta, formato, resolución, tamaño— y la carpeta de la última
figura quedan guardadas, así que la segunda figura sale con dos clics.

---

## Atajos

**Modos:** `Ctrl+A` medir · `Ctrl+R` seleccionar · `Ctrl+D` salto · `Ctrl+E` quiebre · `Ctrl+W`
insertar · `Ctrl+S` mover · `Ctrl+X` borrar · `Ctrl+L` EW/LW · `Ctrl+Q`
anomalías · `Ctrl+P` médula

**Edición:** `Ctrl+Z` deshacer · `Ctrl+Y` rehacer

**Vista:** `Ctrl+H` esconder la barra · `Ctrl+G` esconder el gráfico · `Ctrl+B`
vista dividida · `1`–`5` canal RGB/R/G/B/Gris · `Ctrl+I`
negativo · rueda del ratón zoom · botón central pan

**Informe de COFECHA:** `Ctrl++` y `Ctrl+−` letra más grande o más chica ·
`Ctrl+0` tamaño normal · `Ctrl` + rueda

**En modo médula:** `Enter` confirma · `Esc` cancela

---

## Problemas frecuentes

| Síntoma | Causa casi siempre |
|---|---|
| Los anchos salen con un factor raro | DPI de la imagen mal detectado. Calíbralo con la regla |
| La autodetección encuentra el doble de anillos | Prominencia muy baja, o canal equivocado para esa especie |
| La autodetección encuentra la mitad | Prominencia muy alta, o la banda de muestreo cruza una grieta |
| Con lo aprendido, todos los límites quedan corridos hacia el mismo lado | El sentido quedó al revés: `⇄ Invertir sentido`, o revisa **Dir** |
| Con lo aprendido acierta mucho menos que en el entrenamiento | La especie elegida no es la de la muestra; se entrenó con una sola imagen; la muestra es de otro tipo, resolución o forma de marcar; o la franja cruza grietas o nudos |
| Lo aprendido marca bien en la muestra con lápiz y mal en otra sin marcar | La franja pasaba sobre las marcas de lápiz de los límites y aprendió las marcas: angosta la franja o entrena con radios medidos al lado de las marcas |
| La ventana de entrenamiento dice «no conviene guardarlo» | Lo aprendido no mejora la búsqueda de valles en esas imágenes: sigue con el método de siempre, o prueba otro ancho de franja |
| Todas las correlaciones salen bajas | Casi siempre la maestra, no la serie: revisa que esté bien fechada y que solape de verdad |
| El pith offset no aparece en el `.rwl` | Es a propósito — va al Excel aparte |
| Las anomalías de una imagen medida antes de la 2.8.0 no aparecen al abrirla | Esas versiones no las guardaban con la imagen, solo en el `.anom.json` del radio exportado. Vuelve a exportar el radio sobre el mismo archivo: DPI las recupera de ahí y te dice cuáles |
| Una serie aparece dos veces en COFECHA | Código duplicado dentro del archivo; únelo con la opción de renombrar |
| «No se pudo abrir la imagen» en Windows, con la versión 2.4.1 o anterior | La ruta tiene tildes o eñes (por ejemplo, la carpeta `Imágenes` u `OneDrive - Universidad…`). Mueve la imagen a una carpeta sin esos caracteres, como `C:\DPI\muestras`, o actualiza a la 2.5.0, que ya las abre |

---

## Cómo citar

> Rojas-Badilla, M.E. (2026). *DPI — Dendro Pixel Interface*. Zenodo.
> https://doi.org/10.5281/zenodo.22780901

Si tu trabajo se apoya en los métodos, cita también las fuentes originales:
Holmes (1983) para el control de calidad, Cook y Peters (1981) para el spline,
Grissino-Mayer (2001) para el uso de COFECHA, y McCarroll et al. (2002) y
Rydval et al. (2014) si usas intensidad de madera.

---

*Manual de **DPI 2.8.0**. El texto y las capturas corresponden a esta
versión.
Software libre bajo GPL v3 · <https://rojasbadillamoi.github.io/DPI/>
Dudas y errores: moisese.rojasbadilla@gmail.com*
