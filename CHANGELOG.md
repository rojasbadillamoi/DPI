# DPI — Registro de cambios

**Dendro Pixel Interface 2.8.0 · Suite MoiCedrus**
Desde la versión 2.0.0 hasta la 2.8.0

Cada cambio dice qué se hizo y, cuando corresponde, con qué evidencia se
decidió. Los que corrigen un error real de DPI van marcados con **[error]**;
los que acercan el programa a COFECHA, con **[fidelidad]**; los que agregan
capacidad, con **[nuevo]**.

---

# 0. Versión 2.8.0 — la autodetección aprende de radios ya medidos

Un cambio pedido desde el uso: que la autodetección se pueda entrenar con
imágenes ya medidas, para que cada especie tenga el filtro y la forma de
límite que le sirven. Lo demás (medición, series, correlaciones, informes,
cronologías) sale igual que en la 2.7.0. Una especie sin entrenar se
autodetecta igual que antes.

## 0.0 🎓 Entrenar la autodetección **[nuevo]**

La autodetección de siempre pone un límite en cada valle oscuro de un canal
fijo (gris, rojo, verde o azul). En coníferas de límite marcado anda; en
otras se pierde la mitad de los anillos o inventa más de los que hay, por dos
razones medidas en las pruebas de abajo: el límite que uno marca no está en
el punto más oscuro sino en el salto de la madera tardía a la temprana, y el
canal que mejor lo muestra cambia con la especie (en sándalo y en
*N. fernandeziana*, el b\* de CIELAB, que la autodetección no podía usar).

`🎓 Entrenar`, junto al combo de especie, abre una ventana con los radios de
la imagen abierta; se pueden sumar otras imágenes medidas, una por una o, con
un botón, todas las ya medidas de la misma carpeta. Sirven las medidas en DPI
y las medidas en **CooRecorder**: los `.pos` que están al lado de la imagen y
la nombran en `#Imagefile` (o tienen su mismo nombre), sin importarlos antes;
una rodela con un `.pos` por radio entra con todos sus radios. Se leen de la
corteza hacia la médula, que es como CooRecorder los guarda (o según la
médula, si el archivo la trae), con sus saltos. Sobre la
imagen se ve la **franja** que se va a leer (verde en los radios elegidos,
gris en los otros) y una raya blanca en cada límite marcado. Los saltos y las
grietas no se leen, y los límites EW/LW no cuentan como límites de anillo.
El ancho de la franja se ajusta (1–201 px, en px y en mm).

`▶ Comenzar` lee la franja en nueve filtros: gris, rojo, verde, azul, L\*, a\*
y b\* (CIELAB), saturación y brillo máximo (HSV). En cada uno:

1. Promedia el filtro a lo ancho de la franja, cada 1 px a lo largo del radio
   (interpolación bilineal), y lleva todo a la escala de la imagen más fina.
2. Toma una ventana alrededor de cada límite marcado, la normaliza (media 0,
   desviación 1) y las promedia: la **firma** del límite en ese filtro. Prueba
   ocho anchos de firma, de 0,03 a 0,7 mm a cada lado.
3. Busca la firma a lo largo del radio con la correlación de Pearson, rebajada
   donde la madera casi no cambia (desviación local bajo la mitad o bajo la
   típica de un límite; se prueban las dos), y pone un límite en cada máximo
   sobre el umbral, separados al menos medio anillo de los más angostos.
4. Cuenta los límites marcados que encuentra y los que inventa. Encontrado
   es a menos de 0,05 mm (al menos 3 px) y de 45 % del anillo más angosto de
   los dos vecinos, para no acertar con el límite de al lado.

La prueba es honesta: cada imagen se busca con la firma aprendida sin ella, y
con el ancho de firma, la rebaja y el umbral que mejor anduvieron en las
otras, medidas ellas también con firmas aprendidas sin la imagen que se
prueba. Es lo que pasa con una imagen nueva: en las pruebas de abajo, el
acierto que da la ventana y el que se consiguió después en cada imagen con lo
aprendido de las otras difirieron en 0,02 o menos. Cada atajo se notó: elegir
mirando también la imagen probada daba hasta 0,11 de más, y elegir en las
otras con firmas que sí la habían visto, hasta 0,23 de más (cinco imágenes
de lenga: 0,61 en vez de 0,38). Con más de seis imágenes se prueban en
seis grupos de imágenes enteras, para que no tarde tanto. Con una sola imagen se deja fuera un radio a
la vez, y con un solo radio, un trozo; eso no dice cómo andará en otra imagen
(ver abajo).

El filtro que se propone guardar es el que mejor anduvo con todas las
imágenes juntas. Proponer el de mejor acierto honesto parecía lo mismo, pero
con dos o tres imágenes eligió peor: cada imagen con lo aprendido de las otras
acertó 0,21 en vez de 0,51 en sándalo, 0,90 en vez de 0,93 en alerce y 0,82 en
vez de 0,85 en tres rodelas de ciprés de Bardas Blancas.

El resultado es una tabla de los filtros, del que conviene guardar al que
menos (acierto F1, encontrados, inventados y error medio), el gráfico de la
firma con la banda del 10 al 90 % de las ventanas, y sobre la imagen lo que
habría marcado: ● encontrado, ○ no encontrado, ✕ inventado. Al lado dice
cuánto acierta el método de siempre (la búsqueda de valles, con el perfil de
la especie) en los mismos radios, y avisa en naranjo:

- si lo aprendido no lo mejora en al menos 0,03: no conviene guardarlo (pasó
  en las imágenes de lenga de 3,8 px/mm, donde los valles acertaban 0,62 y lo
  aprendido 0,59);
- si se entrenó con una sola imagen: en araucaria, lo aprendido de una sola
  imagen (PEH006A) acertó 0,65 en la ventana y 0,45 en otra imagen (PEH007A),
  donde el método de siempre acertaba 0,89;
- si el filtro propuesto quedó primero solo por andar mejor en esas imágenes:
  da lo que cabe esperar en una imagen nueva contando eso;
- si las imágenes tienen resoluciones muy distintas (más del doble).

`💾 Guardar` deja en el perfil de
la especie (`species_profiles.json`, clave `"entrenado"`) el filtro, la
firma en mm, el contraste típico, el umbral, la separación mínima, el ancho
de la franja y el resultado de la prueba. Si se elige otro renglón, se
guarda ese filtro.

Desde ahí, `🔍 Auto-detectar` con esa especie lee la franja aprendida con el
filtro aprendido y busca la firma, llevada a los px por mm de la imagen. La
vista previa muestra el filtro a lo largo de la línea y el parecido con la
firma, con el umbral aprendido en un deslizador (moverlo solo cambia esa
vez), recuerda que sirve para esa especie y avisa si la imagen tiene una
resolución muy distinta de las del entrenamiento. En `⚙` se ve lo aprendido y
se puede dejar de usar (vuelve la búsqueda de valles) u olvidar.

**El sentido importa.** La firma de muchas especies no es simétrica. Leída
al revés, la firma de lenga, araucaria, alerce y sándalo acertó cerca de 0;
deducir el sentido desde la imagen acertó entre 34 y 90 % de las veces según
la especie. Por eso sale de la geometría: sin anillo de partida, el primer
clic es el extremo que pide **Dir**; desde un anillo ya marcado, el sentido
depende de si el segundo clic sigue el orden del radio o va al revés. Si quedó
mal, la vista previa tiene `⇄ Invertir sentido`. Probado en los diez casos
(Dir en los dos sentidos, sin ancla, con ancla al medio, al principio y al
final, siguiendo y retrocediendo).

**Pruebas.** 133 imágenes medidas de seis especies, revisadas por el autor
(46 500 límites): lenga (cuatro tarugos de Conguillío escaneados a 2400 dpi;
una imagen más ancha de Conguillío, COD1; cortes de PUY a 11,8 y 3,8 px/mm, y
una foto de alta resolución, Skippy), araucaria (66 tarugos de Pehuenco
medidos en CooRecorder: siete traídos a DPI y 59 leídos de su `.pos`), alerce
(PNAC), *N. fernandeziana* de dos sitios (QLP y LPA), sándalo y ciprés
(24 rodelas y 7 tarugos de Bardas Blancas, BBL; 28 de ellos medidos en
CooRecorder, las rodelas con un `.pos` por radio). Quedaron fuera, por decisión del autor,
las imágenes de micrótomo, unas rodelas de muy baja resolución y dos
araucarias. Cada grupo se entrenó y se probó solo consigo mismo. Acierto F1
de cada imagen con lo aprendido de las otras de su grupo (las 66 araucarias,
en seis grupos: cada una con lo aprendido de los otros cinco), a lo largo de
los radios, contra la búsqueda de valles con el perfil por defecto:

| Grupo | Imágenes | Límites | Valles | 21 px | 41 px | 61 px | Filtro (41 px) |
|---|---|---|---|---|---|---|---|
| Lenga · tarugos de Conguillío | 4 | 683 | 0,17 | 0,61 | 0,71 | 0,70 | azul |
| Lenga · PUY (11,8 px/mm) | 10 | 413 | 0,15 | 0,41 | 0,55 | 0,60 | gris |
| Lenga · PUY (3,8 px/mm) | 6 | 127 | 0,66 | 0,58 | 0,60 | 0,50 | rojo |
| Araucaria | 66 | 21 161 | 0,66 | 0,74 | 0,77 | 0,76 | azul |
| Alerce | 2 | 226 | 0,84 | 0,87 | 0,92 | 0,91 | L\* |
| *N. fernandeziana* · QLP | 7 | 1049 | 0,26 | 0,46 | 0,50 | 0,52 | b\* |
| *N. fernandeziana* · LPA | 2 | 512 | 0,44 | 0,68 | 0,70 | 0,67 | b\* |
| *N. fernandeziana* · las dos | 9 | 1561 | 0,31 | 0,52 | 0,56 | 0,58 | b\* |
| Sándalo | 3 | 213 | 0,11 | 0,44 | 0,51 | 0,60 | b\* |
| Ciprés · rodelas (BBL) | 24 | 18 921 | 0,80 | 0,85 | 0,84 | 0,83 | gris |
| Ciprés · tarugos (BBL) | 7 | 1671 | 0,70 | 0,90 | 0,89 | 0,88 | gris |

En araucaria la mitad de las imágenes acertó 0,78 o más, y nueve de cada
diez, 0,64 o más (la peor, 0,55); encontró 72 % de los límites, sobró 18 % de
lo marcado y el límite quedó a 17 µm del marcado. Ninguna salió al revés:
leer los `.pos` de la corteza hacia la médula sirvió en los 59.

La misma prueba hecha como se usa DPI, con dos clics y una línea recta
(`🔍 Auto-detectar` con lo aprendido de las otras imágenes, en 5560 tramos
rectos de los radios medidos con 31 457 límites, franja de 41 px): lenga de
Conguillío 0,16 → 0,68, lenga PUY de 11,8 px/mm 0,14 → 0,54, araucaria
0,65 → 0,76, alerce 0,84 → 0,89, QLP 0,28 → 0,46, LPA 0,41 → 0,71, sándalo
0,17 → 0,53, ciprés en rodelas 0,78 → 0,86 y en tarugos 0,72 → 0,89. En el
ciprés los anillos se ven bien y en las rodelas los valles ya acertaban casi
lo mismo. En la lenga PUY de 3,8 px/mm, donde los
valles ya andaban, lo aprendido quedó un poco abajo (0,62 → 0,59) y la
ventana lo avisa. Cuando acierta, el límite queda a 14–23 µm del marcado en
los escaneos de 94,5 px/mm.

COD1, de lenga de Conguillío pero una imagen de 14 cm de ancho, no se parece
a los tarugos: con lo aprendido de ellos acertó 0,02 (valles: 0,16), y
probada sola consigo misma, 0,51. Al revés sí sirvió: lo aprendido de COD1
acertó 0,62 en los tarugos. Lo aprendido sirve en muestras preparadas,
digitalizadas y medidas como las del entrenamiento.

**Con otra especie, o con otras imágenes, peor que nada.** Lo aprendido con
todo un grupo se usó en los demás. Lo de lenga en *N. fernandeziana* acertó
0,01 (valles: 0,26–0,44), y en araucaria, 0,14 (valles: 0,66); lo de
sándalo, 0,00 a 0,02 en lenga, araucaria y ciprés. Tampoco entre tipos de
muestra: lo de las rodelas de ciprés acertó 0,68 en los tarugos de ciprés
(lo de los mismos tarugos, 0,89), y lo de los tarugos, 0,63 en las rodelas
(lo de las rodelas, 0,84). Dentro de la lenga tampoco pasa siempre: lo de los tarugos de Conguillío acertó 0,59 en Skippy, donde los
valles aciertan 0,83, y lo de las imágenes de PUY no encontró casi nada en
los tarugos (0,00 y 0,06). Entre las dos series de *N. fernandeziana*, en
cambio, sirve: lo de QLP acertó 0,67 en LPA, casi lo mismo que lo de LPA (0,72). Por eso la vista
previa recuerda de qué especie es lo aprendido y avisa si la resolución es
muy distinta.

**Cuántas imágenes.** Entrenando con k imágenes al azar y probando en las
demás (ocho repeticiones por cada k): en araucaria, con una imagen acertó
0,70 en las otras (entre 0,60 y 0,75 según cuál), con dos 0,75, y con 16 o
32, 0,77; en las rodelas de ciprés, con una 0,81 (0,76–0,84) y con 16, 0,85;
en los tarugos de ciprés, con una 0,85 (0,77–0,90) y con cuatro 0,91. En los
grupos chicos, una sola imagen anduvo mucho peor y muy distinto según cuál
fuera (lenga PUY de 3,8 px/mm: 0,11–0,45, media 0,30; *N. fernandeziana*:
0,35–0,53); con dos a cuatro ya se acercó a lo que se logra con todas (lenga
PUY de 3,8 px/mm 0,60 con dos y 0,65 con cuatro; *N. fernandeziana* 0,53 con
tres y 0,56 con seis).

La ronda de pruebas encontró dos errores del entrenamiento antes de
publicarlo. Con imágenes de 32 767 px o más por lado (tres araucarias de
33 000 px de alto) no se podía entrenar ni autodetectar, porque OpenCV no lee
imágenes así de grandes de una vez: ahora se leen por trozos, y en las demás
da exactamente lo mismo. Y los radios guardados antes de la 2.3.0, que no
traen el sentido, se leían de la médula a la corteza aunque estuvieran
medidos al revés: la firma quedaba invertida. Ahora el sentido sale de los
años medidos; en dos araucarias así, el acierto con lo aprendido de las
otras subió de 0,28 a 0,60 y de 0,10 a 0,65.

En la ventana completa, sin pantalla y con perfiles aislados: entrenar
sándalo con una imagen (116 límites, b\*) y autodetectar en la otra con dos
clics (4 de 4 límites, 2 inventados; al revés, 0 de 4; con valles, 0 de 4 y
11 inventados); entrenar y autodetectar en las araucarias de 33 000 px; el
botón de la carpeta, el método de siempre al lado y los avisos; el ⚙ de una
especie entrenada; abrir una araucaria medida solo en CooRecorder, sumar con
el botón de la carpeta las otras dos de su carpeta y entrenar (verde, 0,90;
valles, 0,71); una rodela de ciprés con un `.pos` por radio (BBL102a y
BBL102b) entra con sus dos radios, y el botón de la carpeta suma la otra
rodela con los suyos; y lo mismo con las 66 araucarias: el botón ofreció las otras
65, y leerlas y entrenar tardó 3 min 35 s con 1,1 GB de memoria como máximo
(azul, 0,77; valles, 0,68). Entrenar tarda de 1 s a unos 4 min, según
cuántas imágenes y límites, y se puede cancelar. El importador de `.pos` de DPI usa ahora el mismo
lector: en los 116 `.pos` de Pehuenco da exactamente los mismos puntos que
antes.

Elegidas y descartadas en las pruebas: combinar dos filtros ganó menos de
0,01; combinar una firma corta y una larga, a lo más 0,02 y en tres de cinco
conjuntos; medir el contraste respecto del de cada imagen quedó igual en dos
conjuntos y bajó el acierto en tres, hasta 0,1. La franja parte en 41 px: en
los escaneos de 94,5 px/mm fue la mejor, o quedó a 0,02 o menos de la mejor,
en todos los grupos menos sándalo (0,51; con 61 px, 0,60). En las imágenes
de baja resolución no hubo un ancho mejor para todas (en la lenga PUY,
41 px a 3,8 px/mm y 61 px a 11,8 px/mm).

## 0.1 El ⚙ de una especie borraba lo que no conocía **[error]**

`Aceptar` en `⚙` devolvía un perfil nuevo armado solo con sus siete campos, y
cualquier otra cosa guardada en el perfil se perdía. Hasta ahora no había
otra cosa; con lo aprendido, sí. Ahora parte del perfil original. Del mismo
modo, cada pestaña guardaba su copia entera de los perfiles, y una pestaña
abierta antes de entrenar en otra habría pisado lo aprendido: ahora relee los
perfiles del disco al guardar, al abrir `⚙` y al activar la autodetección, y
cambia solo la especie que se editó.

## 0.2 La autodetección de siempre ocupaba gigas de memoria **[error]**

Cada `🔍 Auto-detectar` con la búsqueda de valles convertía la imagen
**entera** a gris en números de 8 bytes para leer unos milímetros: en un
escaneo de 20 880 × 25 536 px eran 4,3 GB cada vez, lo que en un computador de
8 GB puede cerrar DPI. Ahora convierte solo el recorte que cubre la línea y su
banda (0,1 MB en ese escaneo). El perfil sale idéntico: comparado con el de
antes en 8000 líneas al azar, dentro y fuera de la imagen, en los cinco
canales y cuatro anchos de banda.

## 0.3 `.pos` de CooRecorder: el sentido al cargar y al exportar **[error]**

CooRecorder guarda los puntos de la corteza hacia la médula, y así los leen
CooRecorder y dplR (`read.pos`). DPI no lo tomaba en cuenta:

- `📥 Cargar .pos` dejaba siempre **Dir** en Médula→Corteza, así que los años
  quedaban al revés (el primer anillo, el de la corteza, con el año de la
  médula) hasta cambiar Dir a mano. Ahora deja Corteza→Médula, o lo que diga
  la médula si el archivo la trae (CooRecorder 7.8 o más nuevo).
- `💾 Exp` en `.pos` escribía los puntos en el orden en que se midieron: un
  radio medido desde la médula salía al revés para CooRecorder y dplR. Ahora
  se escribe de la corteza hacia la médula, dando vuelta el radio con sus
  saltos, y con una línea `#C DPI: puntos de la corteza a la medula`.

Los `.pos` que exportaba DPI hasta la 2.7 no traen esa línea y se siguen
cargando como antes. Probado: PEH006A.pos (CooRecorder) cargado en DPI queda
con Dir en Corteza→Médula y sus 370 anillos con el mismo año y el mismo ancho
que la medición del autor, que había corregido Dir a mano; exportar y volver
a cargar un radio medido desde la corteza y otro desde la médula da los
mismos 370 anchos y años; en 400 radios al azar con saltos, medidos desde la
médula, los tramos y los anchos vuelven iguales (diferencia máxima 0,11 µm,
por los cuatro decimales en mm del `.pos`).

## 0.4 Aviso de las marcas de lápiz al entrenar **[nuevo]**

Muchas muestras tienen los límites marcados con lápiz grafito, y el camino
medido suele pasar por esas marcas. El grafito es gris azulado, distinto de la
madera, y queda justo en cada límite: si la franja lo toca, lo aprendido puede
ser la raya de lápiz y no el anillo, y fallar después en madera sin marcar.
La ventana de entrenar lo recuerda en naranjo, bajo el ancho de la franja:
mirar que la franja no toque las marcas y, si las toca, angostarla o usar
radios medidos al lado de las marcas. También en el manual, con una fila
nueva en los problemas frecuentes.

## 0.5 Cambiar la escala dejaba los radios guardados con los anchos viejos **[error]**

Al corregir la escala de una imagen ya medida (`🔧 Herramientas → 📐 DPI`,
`📏 Regla`, o al cargar un `.pos` con otros DPI) se recalculaba solo el radio
activo. Los radios ya terminados seguían con los mm de la escala anterior, y
así se exportaban. No se notaba, porque el gráfico sí los dibujaba con la
escala nueva: una imagen de 2400 DPI etiquetada como de 300 y corregida
después de medir daba radios guardados 8 veces más anchos en el `.rwl`.

Ahora los tres caminos recalculan también los radios guardados, desde sus
puntos y sin tocar los años, y el mensaje de abajo lo dice. El radio activo,
los guardados y el gráfico usan la misma función.

Los radios que ya quedaron guardados con la escala vieja no se corrigen solos
al abrir la imagen. Para arreglarlos: `✏️` editar el radio y mover un punto, o
cambiar los DPI a otro valor y volver al correcto.

Probado con imágenes inventadas, por los tres caminos, con saltos, quiebres y
límites EW/LW, y con radios sin coordenadas; el `.rwl` exportado sale con la
escala nueva. En 184 radios de imágenes medidas, los anchos son idénticos a
los que calculaba el código anterior.

## 0.6 EW/LW: se perdía la madera antes de un quiebre **[error]**

En un anillo con límite EW/LW y además un quiebre (`Ctrl+E`), los anchos de
leño temprano y tardío exportados no sumaban el tramo entre el último punto y
el borde del quiebre: un anillo de 1,8 mm salía con EW + LW = 1,4 mm. Pasaba en
los `_ew.rwl` y `_lw.rwl` y en las columnas `EW_mm` y `LW_mm` de Excel y CSV. El
ancho total del anillo siempre se exportó bien.

Ahora ese tramo se suma, y el hueco del quiebre sigue sin contar. Probado en
4000 radios inventados al azar (34 551 anillos con saltos, quiebres y límites
EW/LW): EW + LW da el ancho total en todos los anillos con límite, y los radios
sin quiebres dan lo mismo que antes. **Conviene volver a exportar los EW/LW de
radios con quiebres.**

## 0.7 Intensidad (BI): quiebres y límites EW/LW corrían los años **[error]**

El cálculo de intensidad cerraba cada anillo mirando el punto siguiente y no
el actual. Con anillos simples daba igual; pero un anillo con un quiebre se
juntaba con el anterior (cinco anillos daban cuatro valores, y los siguientes
quedaban con el año corrido), y uno con límite EW/LW se partía ahí y le pasaba
su segunda parte al siguiente. Tampoco se leía la madera entre el último punto
y el borde del quiebre, aunque la banda dibujada sí la mostraba.

Ahora los anillos se cortan igual que al medir los anchos, así que siempre hay
un valor por ancho medido, también si un anillo cae fuera de la imagen (queda
en 0) o mide menos de 1 px (0,011 mm a 2400 DPI). Antes esos anillos se
saltaban y corrían los años siguientes. Probado en 400 radios inventados:
antes, 145 salían con otro número de anillos; ahora ninguno, y los 200 radios
sin quiebres ni EW/LW dan lo mismo que antes. **Conviene volver a calcular la
intensidad de radios con quiebres, con límites EW/LW o con anillos de menos de
1 px.**

## 0.8 EW/LW: el sentido del radio y los quiebres **[error]**

- **Temprano y tardío intercambiados.** Lo que venía antes del límite EW/LW se
  exportaba siempre como leño temprano. Eso vale midiendo de la médula a la
  corteza; al revés, lo primero que se cruza es el leño tardío. La 2.7.0 ya
  ponía cada par en su año, pero no miraba esto. Ahora el sentido sale de los
  años del radio. **Conviene volver a exportar los EW/LW de radios medidos de
  la corteza a la médula.**
- **`🔍 Auto-detectar EW/LW` en el mismo caso** buscaba el oscurecimiento en el
  orden de los puntos. Ahora lee cada anillo de la médula a la corteza, según
  **Dir**.
- **Con un quiebre en el anillo**, la detección no leía la madera anterior al
  quiebre, y si el límite estaba ahí lo ponía en otro lugar.

Probado con 24 087 anillos inventados, medidos en los dos sentidos: los anchos
de temprano y tardío son los mismos y los esperados. En la detección, con 2000
anillos por sentido y ruido, el límite queda a menos de 10 px del verdadero en
todos; antes fallaba en todos los medidos desde la corteza y en 44 % de los que
tenían un quiebre y se midieron desde la médula.

## 0.9 Intensidad: el `.rwl` desde la corteza y el «% anillo» **[error]**

- **`.rwl` de un radio medido de la corteza a la médula.** Los valores se
  escribían en el orden de los puntos a partir del año más reciente: la serie
  2000–2004 salía invertida y como 2004–2008. Ahora va por año creciente. Los
  `.txt`, `.csv` y `.xlsx` estaban bien, porque llevan el año en cada fila.
  **Conviene volver a exportar esos `.rwl`.**
- **`% anillo / alineación` no tenía efecto** en un anillo sin quiebre ni límite
  EW/LW: se medía el anillo completo aunque se pidiera el 50 %, y el área
  dibujada sí mostraba el recorte. Ahora se mide solo la parte elegida, la misma
  que se dibuja.
- **EW y LW en esa opción** eran el principio y el final del camino, al revés en
  un radio medido desde la corteza. Ahora siguen a **Dir**, también en el área
  dibujada.

Probado con 2780 anillos inventados, midiendo del 10 al 80 % y en los dos
sentidos: la diferencia con lo esperado bajó de 18 a 0,3 (mediana, en escala
0–255). Con 100 %, el valor de fábrica, los resultados no cambian. **Conviene
volver a calcular la intensidad que se haya hecho con menos de 100 %.**

## 0.10 La letra del atajo en los botones **[nuevo]**

Los botones de las funciones que se eligen con `Ctrl` muestran su letra:
`📍 Medir (a)`, `🎯 Seleccionar (r)`, `🔀 Salto (d)`… En modo compacto quedan
el ícono y la letra: `📍 a`. También la llevan los de los paneles de EW/LW y
Herramientas, y los que esconden la barra (`h`) y el gráfico (`g`).

## 0.11 Anillos al centro: la serie de referencia y las teclas **[nuevo]**

- **Serie de referencia.** La ventana parte con la que está de maestra en el
  panel del gráfico y deja elegir otra: un radio medido en la misma imagen, la
  referencia cargada o un archivo nuevo (`📂 Subir otra…`, que queda también en
  el gráfico). Debajo dice qué años cubre y avisa si no tiene los anteriores al
  primer anillo medido, que son los que hacen falta. Antes había una casilla que
  no decía qué serie era, y si no servía se usaba el promedio sin avisar.
- **Teclas a la vista.** El cuadro sobre la imagen muestra el resultado con
  «Enter: aceptar · Esc: cancelar · otro clic: agregar un punto al arco».
- **Un solo resultado.** El cuadro y la ventana de resultados hacen la misma
  cuenta. Antes la ventana proponía siempre el promedio simple, aunque se
  hubiera elegido BAI, RG+BAI o la referencia.

## 0.12 Anillos al centro: errores del cálculo **[error]**

- **Aceptar la estimación corría los años de los anillos medidos.** Con 10
  anillos faltantes, una serie de 1961–2000 pasaba a 1951–1990 (o a 1971–2010,
  si se midió desde la corteza). Ahora los años no se tocan: la estimación se
  guarda con su radio, sigue ahí al reabrir la imagen y va en el archivo
  auxiliar del `.rwl`. **Si aceptaste una estimación con una versión anterior,
  revisa los años de ese radio.**
- **El radio del arco** salía mal casi siempre (en 3644 de 3760 arcos
  inventados, y en otros 113 el arco se daba por imposible). El centro estaba
  bien, y con él la distancia a la médula; pero los anillos con que se calcula
  el ancho promedio podían no ser los que están junto al arco.
- **La referencia** se llevaba a la escala del radio con su promedio general;
  ahora, con los mismos años que se comparan.
- **La tendencia** se extrapolaba hacia la corteza en los radios medidos desde
  la médula.
- **Por DAP**, los tramos con límite EW/LW o quiebre no se descontaban de lo
  medido.
- **El archivo auxiliar** de un radio terminado se escribía con el código y la
  estimación del que estaba en progreso.
- **La explicación de los métodos** decía que RG sobreestima porque los anillos
  cercanos a la médula son más estrechos; es porque suelen ser más anchos.
  Revisada con el artículo de Altman et al. (2016): los errores que da son sobre
  la edad del árbol, son promedios y salen solo de *Quercus robur*. La ventana lo
  dice ahora. Los cálculos no cambian.

En una rodela inventada a la que le faltan 10 anillos, la referencia da ahora
10 en los dos sentidos, y el `.rwl` sale idéntico antes y después de aceptar.

## 0.13 La especie de la muestra **[nuevo]**

DendroLen anota la especie en el archivo `.anom.json` que acompaña al `.rwl`, y
DPI no lo hacía. Ahora la ventana de exportar tiene el campo **Especie**: se
elige de la misma lista que en DendroLen o se escribe otra, que queda en la
lista para la próxima vez. Vale para todos los radios de la imagen, se guarda
con ella y va en el archivo de cada radio exportado. Vacía, el archivo dice
«No registrada», como en DendroLen.

No se toma del perfil `🌿` de la autodetección, porque ese puede llamarse
«Conífera (defecto)» o «Lenga · tarugos». El `.rwl` no cambia.

## 0.14 Las anomalías y los casilleros se guardan con cada radio **[error]**

Las anomalías y los casilleros 🌱 Médula y 🪵 Corteza solo quedaban en el
archivo `.anom.json` del radio exportado, que DPI no volvía a leer, aunque el
manual decía que sí:

- **Al cerrar y reabrir la imagen** no aparecían, y volver a exportar el radio
  dejaba vacío el archivo que las tenía.
- **Al terminar un radio**, las anomalías pasaban al siguiente, y los
  casilleros que se escribían eran los de la barra, no los de ese radio.
- **`🔖 Anom`** no ofrecía los radios terminados.
- **Al cambiar los años, o agregar o borrar un límite**, la marca se quedaba en
  el año y pasaba a otro anillo.

Ahora se guardan con la imagen, en cada radio, y vuelven al abrirla o al editar
el radio. Cada marca va con su anillo, también si se mueve su límite o se
deshace el cambio. Un casillero que se cambia sin radio en progreso pregunta a
cuál corresponde. La 🌱 que pone la estimación de médula es del radio estimado y
no pasa al siguiente.

Las anomalías de imágenes medidas con versiones anteriores se recuperan al
volver a exportar el radio sobre su archivo: DPI avisa cuáles conservó y cuáles
no, porque el radio ya no cubre esos años o el archivo es de otra serie. Si dos
radios de la imagen tenían años en común, conviene revisarlas: el archivo pudo
quedar con las del otro. El `.rwl` no cambia.

## 0.15 Pantalla de inicio con el avance de la carga **[nuevo]**

La pantalla de inicio mostraba el ícono y un texto. Ahora es el logo, y el
avance se ve en su marco: cien marcas, como la escala de la mira, que se
encienden en el sentido del reloj, una por cada 1 %. Abajo van el porcentaje y
lo que se está cargando. El avance es el de la carga, no una animación aparte:
cuenta los módulos que Python va cargando y las pestañas que se van armando.

Además DPI abre un segundo antes (de 2,9 a 1,8 s en el equipo de prueba, con los
archivos ya en memoria). La ventana de Qt que se usaba para esto,
`QSplashScreen`, se queda esperando un segundo entero cada vez que se muestra;
la nueva es una ventana común.

## 0.16 El gráfico se quedaba pegado mientras se medía **[error]**

El gráfico de la muestra se encuadraba al aparecer la serie, con un solo
anillo, y no volvía a moverse. Con un radio nuevo quedaba mostrando los dos
primeros años; con otro radio ya guardado y fechado, quedaba en los años de ese
y el que se estaba midiendo desde el año 0 se dibujaba fuera de la vista.
Tampoco lo seguía al cambiar los años con **Médula** o **Corteza**. Pasaba
desde la 2.3. Las mediciones no se veían afectadas, solo el dibujo.

Ahora la vista sigue al radio que se mide y deja espacio para los anillos que
vienen. Si el radio está muy lejos en años de los demás, se muestra solo ese, y
«⟲ Ver todo» los muestra juntos. El zoom que ponga el usuario se respeta: la
vista solo avanza cuando el anillo nuevo se sale por el borde, y no se mueve si
se está mirando otra parte de la serie.

## 0.17 Paneles y ventanas que quedaban cortados al achicarlos **[error]**

Al angostar el panel izquierdo de Co-Datación, los botones, las listas y la
tabla de sugerencias seguían igual de anchos y quedaban cortados a la derecha,
sin forma de llegar a ellos. Lo mismo pasaba en la ventana de Excentricidad.
En otras partes, al achicar, los botones perdían parte de su texto: la barra de
arriba, «Terminar Radio», Cronología, COFECHA, Entrenar, Historial, la tabla de
desfases, Comparación múltiple, Curvas negativas, EPS, la configuración de la
intensidad y la información de la imagen.

Ahora ningún panel se deja angostar más de lo que ocupa su contenido, y el
contenido se acomoda: las filas que no caben pasan a dos líneas, el texto largo
de una lista termina en «…» y se lee entero al abrirla, y la tabla de
sugerencias se puede desplazar. En Co-Datación el panel llega a 230 puntos en
modo compacto y a 315 en el normal.

Los botones ⚙ y ＋ de la especie tienen el tamaño de su símbolo. Ocupaban lo
mismo que uno con texto, y sin ese espacio de más la ventana se puede angostar
algo más que antes en el modo normal.

## 0.18 Arrastrar las mediciones a COFECHA **[nuevo]**

Las series se pueden agregar arrastrando los archivos, o la carpeta que los
tiene, hasta cualquier parte de la pestaña COFECHA. Se suman a las que ya
estaban. Mientras se arrastran, la lista muestra dónde van a quedar, y al
soltarlos dice cuántas series eran nuevas y cuáles se actualizaron. Si un archivo
no sirve, o si dos archivos traen la misma serie con valores distintos, avisa.

Cuando ya hay un informe, agregar o quitar series lo vuelve a calcular. Antes
había que pulsar «Analizar colección» de nuevo.

## 0.19 COFECHA dejaba el informe con cifras viejas **[error]**

- Al volver a cargar una serie corregida, con el mismo nombre, «Analizar
  colección» no recalculaba: el informe seguía con las correlaciones de antes de
  la corrección. DPI solo miraba si habían cambiado los nombres de las series.
  Ahora mira también sus valores.
- Lo mismo pasaba con una serie cargada mientras corría un análisis: quedaba en
  la lista, pero fuera del informe, aunque se volviera a analizar.
- Al cargar en varias tandas, la portada del informe nombraba solo los archivos
  de la última. Ahora los nombra todos.

## 0.20 La referencia del gráfico se llama como su archivo **[error]**

En Imágenes y Medición, la referencia cargada en el gráfico aparecía con el
código de una de las muestras del archivo (la última), y se confundía con los
radios que se están midiendo. Ahora aparece con el nombre del archivo y su
extensión: en el letrero, en la lista «Maestra», en la leyenda y en la
estimación de anillos a la médula. Al pasar el mouse por el letrero se ve el
nombre entero y, si el archivo trae varias series, de cuántas es el promedio. El
cálculo es el mismo de antes.

- Si ese código era igual al del radio en medición, DPI trataba las dos curvas
  como una sola: al ocultar una se ocultaban ambas, y el valor bajo el cursor
  salía solo de la referencia.
- Los archivos en formato compacto no se podían cargar como referencia, aunque
  la ayuda del botón los nombraba.

## 0.21 La ventana crecía más que la pantalla con varios radios **[error]**

Con una referencia cargada, el resumen «r = …» de cada radio iba en una sola
línea y ensanchaba la ventana: con seis radios pedía 2087 puntos, incluso en
modo compacto. Ahora va al lado de los botones de zoom y pasa a una segunda línea
cuando hace falta.

- El botón 🗑 de la referencia quedaba aplastado, y a «Cargar referencia» se le
  cortaba el texto.
- En el tema claro, los textos «Médula» y «Corteza» de la barra de arriba salían
  blancos y no se leían.

## 0.22 Buscar una serie en COFECHA y seguirla por el informe **[nuevo]**

- **Color.** Al elegir una serie en la lista de la izquierda, sus líneas se
  marcan con un color tenue en todas las partes del informe donde sale: anillos
  ausentes, diagrama de extensión, segmentos, su bloque de problemas potenciales
  y estadísticos. Con `Ctrl` se eligen varias, hasta ocho, cada una con su color.
  Si estás leyendo una parte, el informe se queda en ella y muestra ahí la serie.
- **Buscador**, arriba del informe (`Ctrl+F`). Recibe el código, entero o una
  parte, o un número: el que lleva en su código o, después de esas, el Nº de la
  serie en el informe. Mientras escribes muestra las que calzan.
- **◀ y ▶** (`Mayús+F3` y `F3`) van al lugar anterior y al siguiente donde sale la
  serie, y al lado dice en qué parte estás.

El color es solo para la pantalla: el `.OUT` y lo que se copia no cambian.

## 0.23 Las series agregadas después van arriba en COFECHA **[nuevo]**

Las series de una carga quedan en orden alfanumérico, con `COS4` antes que
`COS10`. Las que se agregan después van arriba, también en ese orden entre ellas,
y las que solo se actualizan no cambian de lugar. La lista y el informe llevan
el mismo orden: antes la lista iba ordenada y el informe seguía el del archivo,
así que el Nº de una serie no correspondía a su lugar en la lista.

## 0.24 📤 Pasar la medición a Co-Datación o a COFECHA sin guardarla **[nuevo]**

`📤 Enviar ▾`, junto a `💾 Exp`, lleva la serie que se está midiendo a una de las
dos pestañas y va a ella. No escribe ningún archivo ni termina el radio. También
sirve para un radio terminado o para todos los de la imagen. Los anchos van a la
milésima de mm, como en un `.rwl`: el informe de COFECHA sale idéntico al de la
misma serie guardada y vuelta a abrir.

Si después se cambian las marcas, al enviarla otra vez se actualiza la misma
serie, en su lugar y con el informe recalculado, aunque el radio se haya
terminado con otro nombre. Así un radio no entra dos veces a la colección. DPI
pregunta antes de pisar una serie con el mismo nombre que vino de otra parte, o
una que se corrigió en Co-Datación mientras también cambiaba la medición.

Una serie enviada se puede guardar desde Medición o desde Co-Datación. Si se
guarda desde Co-Datación, un mensaje avisa que en la medición no se ha guardado,
dice qué se cambió y recomienda hacerlo sobre la imagen: un anillo insertado en
Co-Datación lleva el ancho promedio, no uno medido. `Ir a la medición` lleva a la
imagen, al año del cambio. Si la misma serie ya se guardó también desde Medición
en esa sesión, no avisa.

## 0.25 Las series enviadas desde Skeleton no aparecían en Co-Datación **[error]**

El botón de Skeleton que las envía decía «Se enviaron N series», pero no las
agregaba a la lista: quedaban en memoria, sin poder verlas, marcarlas ni
quitarlas. Ahora aparecen, y si una ya estaba, se actualiza.

## 0.26 En Windows, los nombres con tilde se dañaban al reabrir la imagen **[error]**

Al abrir una imagen ya medida, DPI lee su archivo de mediciones. Lo escribía
en UTF-8 pero lo leía con la codificación del sistema, que en Windows es otra:
un radio o una especie con tilde o eñe volvía mal escrito («Ciprés» como
«CiprÃ©s») y así se guardaba después. Con una «Á» o una «Í» en el nombre, la
lectura fallaba y la medición no se cargaba. Los años y los anchos no se
tocaban. Ahora se lee en UTF-8 en todos los sistemas. En Linux siempre fue así.

Los nombres que una versión anterior ya guardó mal escritos no se arreglan
solos: hay que volver a escribirlos.

## 0.27 Las casillas sin marcar y las flechas de los números no se veían **[error]**

Las casillas y las opciones sin marcar no mostraban su recuadro en ninguno de
los dos temas: parecían solo texto, sin señal de que se podían marcar («Maestra
biweight robusta» en COFECHA, las opciones de Unir archivos). En las listas el
recuadro casi no se notaba: 1,2:1 de contraste en el tema oscuro y 1,7:1 en el
claro, cuando el mínimo recomendado (WCAG 2.1, criterio 1.4.11) es 3:1. Los
campos numéricos tampoco mostraban sus flechas para subir y bajar, aunque el
clic en ese lugar funcionaba.

Ahora todas tienen borde gris y, al marcarlas, relleno naranja, que es como ya
se veían Médula, Corteza y algunas ventanas que lo resolvían cada una por su
cuenta. El contraste es de 3,2:1 o más en los dos temas. Las flechas se ven. Los
cálculos no cambian.

---

# 0. Versión 2.7.0 — pantallas pequeñas, exportar todo y autodetección

Siete cambios pedidos desde el uso y dos errores en los archivos de leño
temprano y tardío que salieron al probarlos. Las series de ancho total, las
correlaciones, los informes y las cronologías salen iguales que en la 2.6.0;
cambian los archivos y columnas de EW/LW (0.7).

## 0.0 Modo compacto **[nuevo]**

`🤏 Compacto`, arriba a la derecha junto a las pestañas, deja solo los íconos
de los botones y de las pestañas de la ventana principal. El nombre completo
pasa a la ayuda emergente, junto con la explicación que el botón ya tenía. El
programa recuerda el modo para la próxima vez.

El ícono es el símbolo con que ya empieza cada botón («💾 Exp» → «💾»), y
los botones que cambian de texto, como «🔽 Gráfico», cambian también de ícono.
El código del programa sigue leyendo el nombre completo, así que nada que
dependa del texto de un botón cambia de comportamiento. Ocho botones
quedaban con el mismo ícono que un vecino y llevan una forma propia solo en
este modo: los cuatro de intensidad del azul llevan «BI» (`🎨BI`, `📊BI`,
`💾BI`, `👁BI`), la autodetección `🔍Auto`, y en el panel de Co-Datación
`📊Ref`, `📊vs` y `🦴` para el skeleton plot. Quedan fuera, con sus palabras,
los diálogos y los paneles que se despliegan (como `🔧 Herramientas`), que se
abren un momento, los títulos de las secciones plegables y los botones sin
ícono.

Los botones compactos pierden también el ancho mínimo de 80 px pensado para
palabras. Con eso la ventana necesita 1130 × 635 px en vez de 1572 × 639: cabe
en una pantalla de 1366 × 768.

El orden de las pestañas, que se guarda por nombre, se sigue guardando con el
nombre completo aunque la pestaña muestre solo el ícono.

## 0.1 Escala de toda la interfaz **[nuevo]**

`🔍 100 %`, al lado del anterior, agranda o achica todo el programa por igual,
de 75 % a 200 %: letras, botones, íconos, gráficos y márgenes. Funciona con el
modo compacto o sin él.

Se aplica al reiniciar, porque Qt solo puede escalar la interfaz completa al
arrancar (`QT_SCALE_FACTOR`). Agrandar solo las letras en vivo dejaba cortados
los campos y botones de ancho fijo, que son muchos. `Reiniciar ahora` cierra
DPI y lo vuelve a abrir con las mismas imágenes; lo medido ya se guardaba solo
con cada cambio. Si `QT_SCALE_FACTOR` ya viene puesto desde la terminal, manda
ese valor y el menú lo avisa.

## 0.2 Exportar todos los radios de una vez **[nuevo]**

La ventana de `💾 Exp` pasó de una lista desplegable a dos partes: `💾 Exportar
seleccionado…`, que hace lo de siempre, y `📦 Exportar todo…`, con dos
maneras:

**Un archivo por radio.** Cada radio terminado va a su propio archivo, con el
identificador que se le dio al terminarlo, en la carpeta que se elija.
Formatos: Tucson, Excel, CSV o `.pos`.

- Los caracteres que un nombre de archivo no admite (`/`, `:`…) se cambian por
  `_`; si dos radios quedan con el mismo nombre, el segundo lleva `_2`.
- Si alguno de los archivos ya existe, pregunta una vez si reemplazarlos o
  dejarlos.
- Cada radio lleva sus archivos de EW/LW si los tiene, y su archivo lateral de
  anomalías con su propio código y solo las anomalías de sus años.
- En Tucson el código de la serie se corta a 8 caracteres: si dos radios
  comparten los primeros 8, el aviso final lo dice.
- El radio en progreso no entra: no tiene identificador hasta terminarlo.

La escritura de un radio quedó en una sola función que usan las dos
exportaciones, así que el archivo de un radio sale igual por cualquiera de los
dos caminos.

**Todos en un archivo.** Un `.rwl` con una serie por radio, o un Excel o CSV
con los años en la primera columna y una columna por radio, el formato de
`🔗 Unir .rwl`, cuyos escritores usa. Un código de más de 8 caracteres que
choca con otro se renombra y el aviso final lo dice. Los radios con EW/LW
llevan además `_ew.rwl` y `_lw.rwl` combinados, o las columnas
`<radio>_EW` y `<radio>_LW`. El `.pos` no está: guarda un solo radio. Como
nombre sugiere el comienzo común de los radios (`ACI01` para `ACI01A`,
`ACI01B`…).

## 0.3 La leyenda del gráfico se lleva también las correlaciones **[nuevo]**

En el gráfico de la pestaña de medición, un clic en una serie de la leyenda la
ocultaba, pero sus correlaciones con la maestra seguían arriba y abajo del
gráfico. Ahora se van con ella: para comparar un solo radio con la maestra
basta con ocultar los demás. Si se oculta la serie que hace de maestra, no se
muestra ninguna correlación.

La leyenda de una serie oculta ahora sí queda en gris. Antes el cambio de color
no se dibujaba.

## 0.4 Un radio apagado volvía a aparecer al hacer zoom **[error]**

Al desmarcar un radio terminado en la lista de la derecha desaparecía de la
imagen, pero volvía con el primer zoom. Cada zoom redibuja los radios
terminados desde cero, y el redibujo no sabía cuáles estaban apagados. Ahora
la vista los recuerda. Al terminar, editar o eliminar un radio, el apagado se
olvida.

## 0.5 Autodetección: línea, franja y guía **[nuevo]**

Entre el primer y el segundo clic no se veía por dónde iba a pasar la
autodetección, y el punto del primer clic era un círculo de 16 px de imagen,
que con zoom crecía hasta tapar los anillos. Ahora:

- El punto mide lo mismo en pantalla con cualquier zoom (8 px); el anillo
  amarillo del punto anclado, 14 px.
- Una línea discontinua va del primer punto al mouse, y alrededor una franja
  verde translúcida del ancho que se promedia (`banda_px` a cada lado, del
  perfil de la especie): es exactamente lo que se va a leer. Quedan a la
  vista mientras se muestra el perfil.
- Una guía en la esquina de la imagen dice el paso (1 de 2, 2 de 2), qué
  extremo marcar según **Dir** (el orden de los clics fija el sentido de la
  serie), el largo de la línea en mm, y cómo decide: canal, ancho de la
  franja, si busca bandas oscuras o claras, y el perfil de especie.
- `Esc` cancela, y cambiar de herramienta entre los dos clics ya no deja el
  punto huérfano en la imagen. Al terminar, el botón `🔍 Auto-detectar`
  se desmarca; antes quedaba marcado aunque se volviera a Medir.

## 0.6 Zoom con touchpad en la ventana dividida, la excentricidad y el informe de COFECHA **[error]**

La vista principal ya escalaba el zoom según el giro: un touchpad manda
decenas de eventos chicos por gesto, y con un factor fijo por evento el zoom se
disparaba. Tres lugares seguían con el factor fijo: `◫ Ventana` (25 % por
evento), la imagen de la excentricidad (15 %) y `Ctrl` + rueda en el informe de
COFECHA (un punto de letra por evento). Ahora los tres usan la misma cuenta que
la vista principal: con el touchpad, 30 eventos de 4 px agrandan 1,8 veces en
vez de 808; con la rueda, cada clic sigue siendo 1,25 (1,15 en la
excentricidad, un punto de letra en el informe). Los gráficos de pyqtgraph ya
escalaban según el giro.

## 0.7 Los anchos de leño temprano y tardío exportados **[error]**

Dos errores en la exportación de EW/LW, los dos ya presentes en la 2.3.0, la
primera versión en el repositorio:

- **Los `_ew.rwl` y `_lw.rwl`** los armaba un recorrido propio del camino que
  no cerraba los anillos con límite EW/LW: daba por terminado un anillo solo
  si el punto siguiente también era un límite de anillo. Un radio con EW/LW
  en todos los anillos salía con **un solo valor**; uno con EW/LW en algunos,
  con varios anillos sumados en uno y los años corridos. Además no sumaba al
  leño temprano el tramo hasta el límite EW/LW.
- **Las columnas `EW_mm` y `LW_mm`** de Excel y CSV usaban la cuenta correcta,
  pero emparejaban los anillos por posición con los años ya ordenados. Medido
  de la corteza a la médula, cada anillo recibía el EW/LW del anillo opuesto.

Ahora los tres formatos usan una sola cuenta, la de las columnas, emparejada
por año. Probado con dos radios de 60 anillos, uno en cada sentido, con EW al
30 % del anillo en un extremo, al 70 % en el otro y 8 anillos sin límite: en
Tucson y en las tablas EW + LW da el ancho total en todos los anillos, cada
proporción cae en su año, y los anillos sin límite quedan vacíos (en Tucson,
como hueco) en vez de contarse como leño temprano entero. **Conviene volver a
exportar los EW/LW de radios exportados antes.**

---

# 0. Versión 2.6.0 — orden de las candidatas, excentricidad y DendroRed

Cinco agregados pedidos desde el uso, el historial auditable de la
co-datación y la búsqueda de referencias en una carpeta, tres correcciones del panel de
Co-datación (el informe del localizador, las series que «Buscar errores»
pisaba y el localizador, que no respetaba «Máx corr»), dos de los estadísticos de señal común (la SSS, y el Rbar y la EPS
que se calculaban sobre anchos) y cuatro cambios que salieron de compararlo con
COFECHA 4.04P y xDateR. Cambian cuatro cosas por omisión: las candidatas se ordenan por
probabilidad, el veredicto del informe usa un umbral sin fuga que además
mira los segmentos como COFECHA (0.2), la pestaña COFECHA estandariza las
series como COFECHA 4.04P, con un paso que faltaba (0.4), y el localizador
busca hasta ±3 anillos en vez de ±10 (0.15). Por lo demás la búsqueda no
cambió: con «Máx corr» en 10 y el orden «por ancho», los de la 2.5.0, la zona
y las candidatas son las de entonces en 72 de 72 casos.

## 0.0 Elegir cómo se ordenan las candidatas a anillo ausente o falso **[nuevo]**

En `💡 Sugerencias`, «Ordenar candidatas»: por probabilidad, que es el de
omisión, por ancho, por correlación o por año. La probabilidad multiplica la
verosimilitud de la correlación de cada año, en escala z de Fisher, por un
prior según su ancho en la cronología. El criterio llega al informe, a las
candidatas de la zona que se prueban y al orden final de la tabla, que en el
caso sin quiebre confiable volvía a ordenar por ancho aunque se hubiera pedido
otra cosa.

Medido con las seis cronologías de validación, 1380 casos entre ausentes y
falsos, con el error en el tipo de año donde ocurre o al azar
(`Validacion/orden_candidatas*.py`). Con el error donde ocurre en la madera, el
año verdadero queda entre los cinco primeros en el 76 % de los ausentes por
probabilidad, el 59 % por correlación y el 51 % por ancho; en los falsos, 69,
64 y 40 %. Entre las ocho primeras, con los escenarios de la tabla del
artículo, sube del 72 % de la 2.5.0 al 81 %. Ordenar solo por ancho deja el
primer candidato a 11 años del verdadero (mediana); por correlación o
probabilidad, a 3 o 4. Con el error al azar
gana la correlación sola. El peso del ancho (0,10 para ausentes, 0,05 para
falsos) se eligió dejando una cronología fuera cada vez. No se muestran
porcentajes: calibradas, las probabilidades cuadran en promedio pero no
discriminan, así que sirven para ordenar y no para afirmar.

## 0.1 El informe ya no propone corregir series bien fechadas **[error]**

La búsqueda encuentra siempre alguna partición, también en una serie bien
fechada, y el informe la presentaba como un error: «hay que INSERTAR 10
anillos», aunque la misma frase anterior dijera que la mejora no superaba el
umbral del sitio, o «r = 0,37 sin corregir, sube a r = 0,24», con la
correlación bajando. El recuadro de Co-datación repetía la orden. Ahora el
informe da un veredicto —sin quiebre, compatible con estar bien fechada, o
quiebre— y el texto, el recuadro y la tabla lo siguen: sin evidencia de error,
el recuadro dice «Serie bien fechada» y las correcciones quedan como
marginales. En 48 series bien fechadas de las seis cronologías, 38 quedan así
y 10 siguen marcando un quiebre, la tasa de falsos positivos ya conocida del
umbral; con un anillo ausente puesto a propósito, 43 de 48 dan quiebre. Solo
cambia lo que se dice: la zona, las candidatas y el umbral son los mismos.

## 0.2 El veredicto del localizador: umbral sin fuga y alarma por segmentos **[error]** **[nuevo]**

El umbral de colección medía cuánto gana la búsqueda en las otras series del
sitio contra la MISMA cronología de referencia. En el uso normal esas series
son las que forman la cronología: cada una se comparaba con un promedio que la
contenía, su ganancia salía achicada y el umbral quedaba bajo. Ahora cada
serie se compara con la cronología armada sin su árbol, que es la situación de
la serie que se evalúa. Las series se alinean una vez y para cada una solo se
recalcula la media biponderada de las demás; da el mismo umbral que
reconstruir la cronología completa (diferencias de 1e-14).

El veredicto mira además los segmentos, como COFECHA: si algún segmento de la
serie calza mejor corrido unos años (la bandera B). Cada señal se convierte en
un p-valor contra la colección y la alarma salta si el menor de los dos es más
chico que lo que se ve en las propias series fechadas en el percentil 95. No
hay constantes ajustadas a mano. Si salta por los segmentos pero ninguna
partición mejora la serie, el veredicto nuevo «segmentos» lo dice y señala el
segmento, en vez de proponer una corrección. El largo de segmento es el de la
pestaña COFECHA, que ahora se recuerda.

El nulo entra con las series de más de 30 anillos (antes, más de 40): con 40,
en un sitio de series cortas como Persea lingue quedaban 5 a 7 y no había
nulo. Las cronologías sin cada árbol se arman con las series estandarizadas
como la referencia, también en el modo crudo del panel.

Medido en el benchmark de `Validacion/benchmark/` (2454 casos de las seis
cronologías, el árbol completo fuera de la referencia, COFECHA 4.04P bajo Wine
y xDateR como comparación):

|                     | detecta | falsas alarmas |
|---------------------|---------|----------------|
| COFECHA 4.04P (B)   | 94 %    | 15 %           |
| xDateR              | 82 %    | 11 %           |
| DPI 2.6.0 anterior  | 87 %    | 22 %           |
| DPI 2.6.0           | 90 %    | 6 %            |

Con la misma tasa de falsas alarmas COFECHA detecta el 89 % (al 5 %) y el
92 % (al 10 %); DPI, el 90 y el 92 %, y además señala el tramo del error en el
89 % de los casos, contra el 82 % de COFECHA leyendo sus segmentos. En el modo
crudo del panel, 91 % y 5 %. El nulo se calcula una vez por colección y
co-datar de nuevo no lo repite: 0,3 s (mediana de las seis cronologías;
1,1 s con las 168 series de ACI10), menos que el anterior.

En las 48 series bien fechadas de 0.1, 42 quedan ahora sin error y 6 marcan
uno; con un anillo ausente puesto a propósito, 41 de 48 dan quiebre. Ahí las
evaluadas son las series más largas de cada sitio, comparadas con una
cronología armada sin ellas, que en sus primeros años queda con muy pocas
series: casi todas las marcas caen en esos años.

## 0.3 Los segmentos de borde de la pestaña COFECHA, como COFECHA **[fidelidad]**

COFECHA calcula el primer segmento de cada serie desde su primer año y el
último hasta su último año, con el largo completo: una serie de 1551 a 2018
con segmentos de 50 años se evalúa en 1551-1600 y en 1969-2018, así aparece
en la Parte 6 de COFECHA 4.04P en los 2454 casos del benchmark. DPI los
calculaba solo con los años de la serie dentro de la columna de la grilla, a
veces 26 de 50, y con tan pocos años algún desfase ganaba por azar: la
pestaña marcaba B en el 38 % de las series intactas del benchmark, contra el
13 % de COFECHA. Con este cambio, 27 %; la diferencia que quedaba estaba en
los sitios de segmentos de 20 y 30 años y venía de la estandarización, y la
cerró 0.4 (18 %). La Parte 6 muestra los
años con que se calculó cada segmento.

Con eso salieron dos detalles más de cómo cuenta COFECHA sus segmentos. Una
serie que cabe en un solo segmento tiene uno, no dos iguales. Y el solape de
cada columna se cuenta en los años que se pueden contrastar con la maestra,
no en los años medidos: una serie que empieza antes que todas las demás no se
evalúa en esos años. El número de segmentos de cada serie coincide ahora con
el de COFECHA en las 484 series de las seis cronologías de validación (antes,
478).

## 0.4 La pestaña COFECHA estandariza como COFECHA **[fidelidad]**

La transformación de una serie individual correlacionaba 0,90 (mediana) con la
de COFECHA 4.04P, y la sección 9 daba la brecha por imposible de cerrar sin su
Fortran. Faltaba un paso. Guardando la maestra (opción 6) de un archivo con dos
copias de la misma serie, la maestra es la serie transformada antes del AR;
repetido con las 484 series de las seis cronologías de validación
(`Validacion/cofecha_transformacion.py`), aparece una estabilización de la
varianza que el manual de la DPL describe para ARSTAN y no para COFECHA: los
desvíos respecto de la media se dividen por un spline de 32 años de sus
valores absolutos y se reescalan. Con ese paso, la maestra de COFECHA se
reproduce con r > 0,99999 en el 96 % de las series.

Cambian seis cosas, y tres revierten decisiones de la sección 1 que se
habían tomado sobre 36 series con la transformación incompleta:

- **Estabilización de la varianza**, después del índice y antes del AR. La
  amplitud no está documentada; ajustada serie por serie es 0,878 veces la
  desviación típica de los desvíos, sin dejar el año más bajo en cero.
- **Sin piso en el spline** (revierte 1.7). Con la estabilización, un índice
  alto en un año ya no descompone la serie, y el piso del 10 % alejaba de
  COFECHA las 14 series cuyo spline baja de ahí (r hasta 0,52; sin piso,
  ≥ 0,9995). Queda solo para un spline que cruza cero: 3 de 484 series, todas
  de menos de 60 años, donde no se encontró la regla de COFECHA.
- **Orden del AR por el primer mínimo local del AIC**, hasta 10, con Burg y
  sobre la serie estabilizada (revierte 1.3): coincide con el que informa
  COFECHA en 483 de 484 series. El BIC hasta 3 sobre el índice, en 375.
- **«Corr con Maestra» es la correlación de la serie entera** con su maestra
  (revierte 1.6). Lo confirma COFECHA mismo: su Parte 7 difiere en 0,019, en
  promedio, de la media de sus propios segmentos de la Parte 5. La media de
  los segmentos sigue en el resultado como `r_segmentos`.
- **Los residuos negativos del AR se llevan a cero** antes del logaritmo.
  Un anillo angosto después de uno ancho puede dejar el residuo bajo cero; DPI
  lo dejaba en log(10⁻¹⁰) = −23, un año aberrante que hundía la correlación.
  Era la mayor diferencia con COFECHA: PRL017B daba 0,15 contra 0,490, y ahora
  da 0,489, con los mismos años en su lista de efectos. Pasa en 11 de las 484
  series y en el 0,9 % de otras 40 719 series de 496 sitios con corridas reales
  de COFECHA (`Validacion/fuera_de_muestra/`), donde el error baja de 0,0091 a
  0,0077 y las series que se apartan más de 0,10, de 95 a 37.
- **La maestra promedia series normalizadas**, cada una a media 0 y
  desviación 1 antes de promediar, para que una serie más variable no pese
  más. Lo muestra la maestra que guarda COFECHA de una colección entera: en
  CCI11 la media de las series normalizadas la reproduce con r = 0,99998, y la
  media sin normalizar, con 0,998. La maestra que DPI muestra en las Partes 3
  y 4 queda además en media 0 y desviación 1, y su Parte 3 coincide con la de
  COFECHA al milésimo. En los 496 sitios el error baja de 0,0077 a 0,0067 y
  mejoran 439; las series que se apartan más de 0,10 pasan de 37 a 28.

Contra las corridas reales de las seis cronologías
(`Validacion/cofecha_receta.py`):

| | antes | ahora |
|---|---|---|
| error de «Corr con Maestra», 484 series | 0,037 | 0,0070 |
| correlación con los valores de COFECHA | 0,845 | 0,993 |
| con segmentos de 20 / 30 / 50 años | 0,095 / 0,059 / 0,026 | 0,019 / 0,008 / 0,006 |
| series de 50 años o menos | 0,060 | 0,014 |
| diferencia mayor | — | 0,078 (CCI025A) |
| discrepancias en 0,30 / 0,40 | 4 / 16 | 0 / 2 |
| error por segmento, 3847 de la Parte 5 | 0,044 | 0,009 |
| segmentos marcados (COFECHA: 208) | 357, 176 en común | 210, 196 en común |
| intercorrelación de la colección, error | 0,021 | 0,004 |

En 600 pares de series de árboles distintos, cada par corrido en COFECHA, el
error baja de 0,051 a 0,009. En el benchmark de errores simulados (2454 casos),
la pestaña toma la misma decisión que COFECHA en el 99,2 % de los casos (antes
95,5 %) y en el 97,6 % de las series intactas (antes 85,8 %): sus falsos
positivos bajan de 27 a 16 %, contra el 15 % de COFECHA, con la misma
sensibilidad, 94 %.

Lo que se nota: cambian «Corr con Maestra» y las banderas de las series cortas
y de los sitios corridos con segmentos de 20 o 30 años; en colecciones de
series largas, poco. El método COFECHA de Co-datación usa la misma
estandarización. El localizador de quiebres no la usa y no cambia. La
velocidad tampoco: 1600 series en 7,0 s, antes 7,4 s.

## 0.5 El localizador de quiebres, siete veces más rápido

La búsqueda de la partición recorría años y desfases con dos bucles de Python.
Ahora los evalúa todos a la vez con las mismas cuentas en el mismo orden: el
resultado es idéntico bit a bit en 3873 series comparadas, y pasa de 9,8 a
1,4 ms por serie.

## 0.6 Excentricidad e inclinación de la rodela **[nuevo]**

`🔧 Herramientas → ⊙ Excentricidad de la rodela`. El programa detecta el borde
de la rodela en la imagen —en un escaneo el fondo es uniforme y el borde se ve
solo— y su centro, el centroide del contorno; los dos se corrigen arrastrando
los puntos. La médula sale del inicio de los radios guardados o se marca con un
clic. No hacen falta radios: en especies como la queñoa no se puede medir más
de uno o dos. Se informa la forma —elipse ajustada (Fitzgibbon et al., 1999),
con su excentricidad y razón de ejes, y los diámetros extremos por el centro—
y la posición de la médula, medida respecto del contorno real: 0 en el centro,
1 en el borde, y en qué dirección. Lo corregido queda guardado con la imagen.

Un panel «Qué calcular» deja elegir cuatro análisis por separado —forma,
médula, forma y médula año a año (tres radios o más) y año de inclinación (dos
radios o más)—; lo que no se puede calcular con lo medido queda desactivado,
con el motivo, y un botón explica cada análisis dentro del programa. Si solo
se pide el año de inclinación, no se busca el borde.

El año de inclinación usa el índice (a − b)/(a + b) entre el radio ancho (el
más largo) y otro. Tres formas de elegir el par: el ancho y uno perpendicular,
el original de Braam et al. (1987), que no necesita el lado estrecho, casi
nunca medible en una rodela excéntrica (Tumajer y Treml, 2013); el ancho y el
opuesto, equivalente al índice de Alestalo (1971); y todos los pares, con el de
cambio más claro. Hasta ahora DPI aplicaba la fórmula de Braam a dos radios
opuestos, que exige justo el lado que no se puede medir. El año es el del mayor
aumento entre ventanas de 10 años, y su p sale de series AR(1) sin inclinación
con la variación y la persistencia de la serie, medidas sin el salto; con
varios pares, corregida por Bonferroni. En pares simulados con el ruido de 23
rodelas de Bardas Blancas (variación del índice de un año al siguiente 0,17;
0,20 en las simuladas) y el lado ancho creciendo un 80 % más desde un año
conocido, el año quedó a ±3 en 33 de 40, sostenida o de 15 años; sin
inclinación, p < 0,05 en 1 de 100. Con segmentos completos en vez de ventanas
se pierde el año de las inclinaciones pasajeras (±3 en 8 de 40); medidas la
variación y la persistencia con el salto dentro, la prueba no detectaba casi
nada (p mediana 0,91 con un aumento del 80 %). Se exportan un resumen con lo
marcado, la serie anual y, con varios pares, una fila por par.

El borde se detecta con la distancia al color del fondo y se afina con
GrabCut, que modela el color de la madera y del fondo. En cuatro rodelas de
ciprés sobre fondo negro siguió los lóbulos y dejó fuera etiquetas y escala; en
25 rodelas de Bardas Blancas escaneadas sobre tablero salió bien en unas 17, y
las que fallan son casi todas cuñas cortadas por el borde de la imagen. Para
esos casos, «Marcar el borde a mano» lo dibuja con clics. En rodelas sintéticas
queda a 2 o 3 píxeles del real. La médula NO se detecta sola: se probó con el tensor de estructura y
falló en las cuatro rodelas reales, por las grietas que nacen en ella y los
límites del duramen, así que se pide en vez de adivinarla.

## 0.7 Quién cofechó, última revisión y ficha para DendroRed **[nuevo]**

En la pestaña Cronología, «Cofechada por» y «Última revisión», que se toma de
la fecha del archivo de series modificado más recientemente y respeta la que se
ponga a mano. Viajan en los metadatos de la cronología exportada.
`📤 Ficha para DendroRed` guarda el CSV que importa DendroRed, con sus mismas
columnas; la intercorrelación y la sensibilidad media salen del motor COFECHA
(en RRL, 0,653, la misma de la validación). Quien cofechó va como autor, que es
lo que DendroRed entiende por autor. `🌐 Subir a DendroRed` abre su pestaña
Importar: se sube desde la página y no desde DPI para que valide, avise de
duplicados y deje deshacer. Necesita la migración 0.5 de DendroRed.

## 0.8 Negativo en los filtros de color **[nuevo]**

`Ctrl+I` o en `🎨 Colores`. Invierte solo lo que se ve, y se recuerda por
especie y canal como el brillo y el contraste.

## 0.9 Zoom en el informe de COFECHA **[nuevo]**

`A−`, `A+`, `100 %`, `Ctrl++`, `Ctrl+−`, `Ctrl+0` y `Ctrl` + rueda. Cambia el
tamaño de la letra, así que las columnas siguen alineadas, y queda guardado.

## 0.10 La SSS cuenta los árboles de cada año **[error]**

La SSS sobre árboles necesita saber cuántos árboles hay cada año. DPI lo
estimaba dividiendo los radios del año por c_eff, el número efectivo de radios
por árbol, que es un promedio de toda la colección. En los siglos que cubre un
solo radio por árbol eso cuenta menos árboles de los que hay, y más donde un
árbol aporta más radios que el promedio. Ahora los cuenta, como `sss()` de
dplR con los códigos de árbol.

| cronología | SSS ≥ 0,85 desde, antes | ahora |
|---|---|---|
| ACI10 | 1500 | 1496 |
| CCI11 | 1682 | **1718** |
| CMZ6 | 1826 | 1831 |
| RRL | 1818 | 1814 |
| PRL | 1952 | 1952 |
| LRL | 1984 | 1984 |

Sobre índices de spline de 32 años, como en el artículo. En CCI11 el año se
corría 36 años hacia el pasado: la SSS daba por utilizable un tramo que no lo
es. El conteo se guarda con la cronología (`arboles_por_anio`); las guardadas
con una versión anterior no lo traen, y para ellas DPI sigue usando la
aproximación hasta que se vuelvan a generar.

## 0.11 El Rbar, la EPS y la SSS, siempre sobre índices **[error]**

Con el tipo «raw» el Rbar, el Rbar por árbol, la EPS y la SSS se calculaban
sobre los anchos en milímetros. Y la EPS y el Rbar móviles —los del gráfico, el
«EPS ≥ 0,85 desde» del panel y el de la ficha de DendroRed— salían de los
anchos en todos los tipos de cronología. Dos series en milímetros covarían por
sus tendencias de edad aunque no compartan señal año a año, y según cómo se
crucen esas tendencias el Rbar sube o baja. Ahora todo sale de índices: los de
la propia cronología con «standard» y «residual» (con «Todas», los de la
residual, que es la que muestra el panel); con «raw», los índices standard del
método elegido, que por eso ya no se desactiva. El panel dice sobre qué índices
se calcularon (`indices_para_estadisticos`).

| cronología | EPS móvil ≥ 0,85 desde, antes | ahora | Rbar efectivo con «raw», antes | ahora |
|---|---|---|---|---|
| ACI10 | 1533 | 1508 | 0,280 | 0,336 |
| CCI11 | 1495 | 1495 | 0,353 | 0,472 |
| CMZ6 | 1878 | 1853 (residual 1828) | 0,247 | 0,234 |
| RRL | 1850 | 1825 | 0,420 | 0,483 |
| PRL | 1970 | 1970 | 0,489 | 0,469 |
| LRL | 1988 | 1988 | 0,486 | 0,461 |

Spline de 32 años, ventana de 50 y paso de 25, los valores por omisión. En QLH,
la colección del manual, el Rbar entre árboles con «raw» y exponencial negativa
pasa de 0,430 a 0,276 y la SSS ≥ 0,85, de 1100 a 1220; la tabla del manual y
sus dos capturas se rehicieron con «Todas», como estaban. Las cronologías
guardadas antes conservan sus valores hasta que se vuelven a generar; si son
«raw», el panel lo avisa.

## 0.12 «Buscar errores» pisaba las demás series de la lista **[error]**

Desde la 2.3.0, al buscar errores con una colección cargada, cada serie de la
lista con más de 30 anillos —salvo la que se evalúa y la referencia— quedaba
reemplazada por su nombre en el archivo, o por nada si no venía de uno. La
función que junta las series para el nulo de colección tenía un parámetro con
el mismo nombre que el diccionario donde anota de qué archivo viene cada serie,
y escribía ese dato sobre las series. La primera búsqueda salía bien, porque las
series ya se habían copiado; después el gráfico de series fallaba, exportarlas
no funcionaba y la búsqueda siguiente se quedaba sin nulo de colección y caía
al sintético, que deja pasar más falsas alarmas. «Restaurar original» las
devolvía una por una. Ahora no se tocan, y el nulo sin fuga agrupa por el
árbol de cada serie (con ACI10: 168 series en 99 árboles).

Las cifras del artículo y de la validación no cambian: esos scripts llaman a
las funciones de búsqueda con su propia colección y no pasan por el panel.

## 0.13 Historial auditable de la co-datación **[nuevo]**

Hasta ahora, de una serie corregida quedaba solo el resultado: no se sabía qué
anillo se había insertado, contra qué referencia, a partir de qué sugerencia ni
con qué parámetros. Ahora cada carga y cada cambio a una serie queda registrado
(`modulo_historial.py`), con:

- qué se hizo y en qué años, y desde qué herramienta: sugerencias del
  cofechado, editor de anillos (cada inserción o eliminación, con el ancho y el
  vecino), simulador, tabla de desfases, comparación múltiple, − / +, año base,
  skeleton, restaurar;
- los parámetros de la decisión. De una corrección sugerida: referencia, puesto
  de la candidata, origen (quiebre, zona o búsqueda), diagnóstico, veredicto, r
  antes y después, ventana, máximo, anclaje, orden de candidatas, largo de
  segmento y modo COFECHA. De un desfase: r, t de Baillie-Pilcher, GLK, solape y
  puntaje en esa posición;
- rango, número de anillos y una huella (SHA-256 abreviado de años y valores)
  antes y después. Las huellas encadenan los eventos de cada serie: si la
  cadena se corta, aparece un «cambio sin registrar».

Al cargar se guarda la serie completa, con la ruta y el SHA-256 del archivo.
Los eventos se escriben a medida que ocurren en un archivo JSON Lines por
sesión, en la carpeta de datos del usuario, y se exportan desde
**📜 Historial** a CSV o a JSON completo (versiones de DPI y librerías, eventos,
y cada serie como se cargó y como está). La cronología exportada lleva en sus
metadatos los cambios hechos a sus series. Es el registro de valores
originales, operaciones, parámetros y decisiones que pedía la hoja de ruta.

## 0.14 Buscar referencias en una carpeta **[nuevo]**

**🌎 Buscar referencias en una carpeta**, en Co-datación, compara una serie con
todas las cronologías de una carpeta (`.crn`, colecciones `.rwl`/`.txt` y
cronologías exportadas por DPI) y las ordena por t, como CROS25 (una serie
contra muchas referencias). Hasta ahora había que adivinar contra qué
cronología datar y cargarlas de a una. `modulo_referencias.py` y
`dialogo_referencias.py`.

- Todo pasa por la estandarización de la pestaña COFECHA (0.4), y cada
  colección se vuelve una maestra como la de COFECHA: series a media 0 y
  desviación 1, media robusta.
- Sin fuga: la serie y su árbol salen de la maestra de su colección. También
  cuando la serie es flotante y no calza por año con su copia: en la mejor
  posición se busca madera idéntica (r ≥ 0,95 en 30 años o más; entre árboles
  distintos de ACI la r máxima es 0,78).
- Con la serie fechada se prueban unos años a cada lado y el ranking va por la
  t en su datación. Flotante, todas las posiciones que no terminen en el futuro.
- La posición de una serie flotante la deciden las referencias juntas: en cada
  posición se combinan sus t (Stouffer) y se mide la separación entre la mejor y
  la siguiente en desviaciones de las posiciones probadas. La t combinada sola
  no sirve de umbral, porque las referencias de una región comparten señal y en
  una posición falsa se equivocan juntas: con 32 colecciones llegó a 9–12 en
  posiciones equivocadas.
- Dejando fuera el sitio de cada serie (7 sitios, 39 series, segmentos
  flotantes de 100 y 200 años, contra las otras 32 colecciones de «Cronos para
  Jona»): con separación ≥ 3 acertó 39 de 39 («respaldada»); entre 2 y 3, 8 de
  9 («probable»); bajo 2, 9 de 30. Con 200 años encontró la posición de 33
  series de 39, y con 100, de 23. La posición verdadera quedó entre las tres
  primeras en 62 de 78. Ver `Validacion/busqueda_regional/`.
- Con coordenadas del sitio, distancia a cada referencia y radio. Las
  coordenadas salen del encabezado ITRDB o de una tabla de sitios (sirve la
  ficha de DendroRed).
- Las referencias leídas quedan en caché en disco (`~/.cache/moicedrus-dpi`):
  33 colecciones con unas 3600 series se leen en 9 s la primera vez y en 0,4 s
  después. La búsqueda toma uno o dos segundos.
- La referencia elegida se carga como cronología; la posición se aplica a la
  serie y queda en el historial (0.13) con la t, la separación y la carpeta.

## 0.15 El localizador respeta «Máx corr» **[error]**

«Máx corr» (3 por omisión) limitaba solo al buscador por correlación. El
localizador de quiebres buscaba siempre hasta ±10 anillos, y el informe podía
pedir más anillos que el máximo del panel: en las seis cronologías del
artículo, con un árbol fuera, lo hacía en 887 de 3004 casos, entre ellos 78 de
las 550 series con un solo anillo ausente. Ahora el localizador, su nulo y los
segmentos del veredicto buscan hasta «Máx corr», que se puede subir hasta 20.

Con ±3 en vez de ±10, en esos mismos casos las falsas alarmas en series sanas
bajan de 14 a 12 de 254 (5,5 a 4,7 %), la detección de un anillo ausente queda
igual (89 %), y el signo acierta 4 a 7 puntos más (92 a 96 % con un ausente,
90 a 97 % con un falso).

Lo que se pierde es el error mayor que el máximo. Con 4 a 6 anillos ausentes o
falsos, el veredicto lo sigue señalando (92 a 95 %), pero el signo acierta en
75 a 80 % en vez de 88 %, porque el localizador no puede pedir más de 3. Por
eso, cuando el veredicto señala un error, el informe avisa sin sugerirlo si
puede ser mayor: si la corrección llega al máximo, o si el localizador solo,
buscando hasta ±10, pide más anillos y gana más de 0,06 de r. El aviso sale en
el 2 % de las series sanas, el 4 a 6 % de las que tienen un error, el 38 a
40 % de las que tienen 2 o 3 (casi siempre porque son 3) y el 67 a 70 % de las
que tienen 4 a 6.

## 0.16 La referencia de la intensidad del azul **[error]**

El módulo de intensidad, el README y el manual citaban «Maxwell et al. (2017),
Blue intensity: a pilot study…, Dendrochronologia 44, 1–7». Ese artículo no
existe: el DOI que lo acompañaba es de otro trabajo (Chun et al., 2017, sobre
precipitación diaria). Ahora se citan McCarroll et al. (2002), que propuso la
intensidad del azul como sustituto de la densidad de la madera tardía, y
Rydval et al. (2014), que la midió con CooRecorder y comparó sus variantes. El
cálculo no cambia.

---

# 0. Versión 2.5.0 — lectura y unión de archivos, y localizador de quiebres

Correcciones en tres frentes: archivos Tucson que se leían mal sin avisar, la
unión de archivos, y lo que el localizador de quiebres propone y califica. Y
tres agregados en Co-datación: mover la serie año a año, un eje a la derecha
para los mm y guardar la correlación móvil. Sobre archivos bien formados
y sin IDs repetidos la lectura no cambia: las seis cronologías de validación del
artículo se leen idénticas, serie por serie.

## 0.0 El lector Tucson procesaba mal tres defectos reales **[error]**

Los tres pasaban en silencio, que es lo peligroso:

- **El ID pegado al año.** `AM21FAH1818` se leía como la serie `AM21FAH1` en el
  año 818: una serie fantasma mil años antes, y la real perdiendo su primer
  registro.
- **Dos registros en una línea**, por un salto de línea que falta. El segundo
  se descartaba: en `CLL.TXT` desaparecían los años 1960–1969 de `CLL500A`.
- **Un espacio de más que corre los campos.** El tercer campo quedaba como
  `"0    0"`, la lectura cortaba ahí e inventaba una serie en el año 120.

Ahora la línea se lee por ancho fijo y, cuando eso delata un defecto —un ID que
no encabeza ninguna otra línea, un segundo registro—, se relee de la forma que
corresponde.

## 0.1 Un mismo ID para dos cores fundía las dos series **[error]**

El segundo bloque sobrescribía al primero año por año. En `ELA.txt` eso fundía
dos cores de `ELA531A` en una sola serie de 650 años y hacía desaparecer 190
años de uno de ellos. Ahora cada core queda como serie propia, renombrada para
que quepa en el ID Tucson (§ 0.6), y se avisa.

## 0.2 El agrupamiento por árbol cortaba en el primer número **[error]**

`agrupar_por_arbol` decide qué radios son del mismo árbol, y de eso depende el
Rbar entre árboles, la EPS y la SSS. Cortaba en el primer número del código, así
que donde el sitio lleva número el corte caía antes de tiempo. Ahora el árbol es
todo lo que viene hasta el último dígito, y el radio las letras finales; los
renombres por duplicado (`…C_2`) se reconocen como el mismo árbol. En CCI11 el
recuento pasa de 44 a 45 árboles, que es lo publicado; el Rbar dentro del árbol
sube de 0,762 a 0,790 y el efectivo baja de 0,478 a 0,472. La EPS y la SSS no
cambian.

## 0.3 La cascada de quiebres usaba el nulo equivocado **[error]**

`mapa_de_quiebres`, que busca varios errores en cascada, calificaba cada quiebre
con el nulo de la cronología rotada, distinto del que usa `informe_quiebre`.
Medidos los tres nulos sobre las seis cronologías, con un anillo ausente en un
año estrecho:

| nulo | detecta | falsos positivos |
|---|---|---|
| cronología rotada | 1 / 59 | 0 / 59 |
| sustitutas sintéticas | 44 / 59 | 23 / 59 |
| las otras series del sitio | 48 / 59 | 14 / 59 |

La cascada ahora usa el de colección, con los mismos argumentos que el informe y
el umbral del sitio medido una sola vez. Encuentra exactamente los mismos
quiebres que antes (72 de 72 casos); con dos anillos ausentes, las series con
algún quiebre confiable pasan de 0 a 32 de 36.

## 0.4 Las candidatas se ordenaban siempre por estrechez **[error]**

Un anillo ausente aparece en un año estrecho, pero uno falso es una banda
intra-anual dentro de un año ancho (Rojas-Badilla et al. 2017). El programa ya
lo sabía en `_plausibilidad_anillo_estrecho`, pero `informe_quiebre` y el
diagnóstico por ventanas ordenaban siempre por estrechez, así que para un anillo
falso ponían primero los años menos probables. Ahora se ordena según el tipo de
error: con anillos falsos, el año verdadero queda entre las ocho primeras
candidatas el 70 % de las veces, frente al 36 %. Para los ausentes no cambia
nada. El texto de la interfaz dice «anchos» cuando corresponde.

## 0.5 La precisión de los archivos Tucson estaba mal documentada

El README decía que Tucson va en décimas de milímetro. DPI escribe en milésimas
y, al leer, deduce la escala de cada serie por su marcador de fin.

## 0.6 Unir archivos se colgaba al renombrar un ID de 8 caracteres **[error]**

Con la estrategia «renombrar», el nombre libre se buscaba agregando `_2` y
recortando a 8: con un ID de 8 volvía siempre al mismo ID y el bucle no
terminaba, y con uno de 7 repetido en tres archivos tampoco, porque `CLL402A_2`
y `CLL402A_3` se recortan los dos a `CLL402A_`. Y los cores repetidos que separa
el lector (§ 0.1) salían del archivo unido recortados: `CLL402A_2` como
`CLL402A_`.

Ahora un solo criterio, `nombre_repetido`, da nombres que caben en el ID y no
chocan con ningún otro: `ELA14b_2` cuando hay lugar, `CLL402A2` cuando el `_` no
cabe y `ELA020B2` para un ID de 8. Lo usan el lector, «renombrar» y el escritor,
que si recibe un nombre largo ya no deja dos series con el mismo ID: lo renombra
y lo dice en el mensaje final.

`agrupar_por_arbol` reconoce esos nombres como el mismo árbol, y también un
dígito pegado al radio (`AM10A1`, `AM10A2`, segmentos de un radio) y el renombre
de un código sin radio cuando el original está en la lista (`COS300_2`). Sobre
los 5.529 archivos Tucson de `Cronos`, 956 series de 137 archivos cambian de
árbol, y los renombres agrupados con su original pasan de 2.969 a 3.113 de
3.217. En las seis cronologías de validación el agrupamiento no cambia.

Un ID de 8 que termina en dígito no deja lugar para el número sin comerse parte
del número de árbol (`ELA02001` pasa a `ELA020_2`). Ese caso lo resuelve el ID
con que la serie está en el archivo, que el lector anota en
`df.attrs["id_archivo"]` y el Rbar por árbol le pasa a `agrupar_por_arbol`. En
un archivo ya unido, `ELA020_2` va con `ELA02001` si es el único ID de 8 de la
lista que empieza igual; si hay dos, no se adivina.

## 0.7 Unir archivos corría de año las series con huecos y rompía las que no traían terminador **[error]**

- **Huecos.** El escritor ponía los valores seguidos desde el primer año: todo lo
  que venía después de un hueco quedaba corrido de año. En `ELA/ELA.txt`,
  `ELA181`, `ELA231`, `ELA291` y `ELA321`. Ahora cada tramo empieza su línea en
  el año en que sigue, que es como el lector reconoce un hueco. Un año sin dato
  se escribe como hueco y no como un anillo de ancho cero.
- **Series sin terminador.** Sin terminador no hay de dónde deducir la precisión
  y la serie se lee sin escalar, como en dplR. El escritor la multiplicaba por
  1000 igual que a las demás: `2072` salía `2072000`, que no cabe en las 6
  columnas del campo, y la línea quedaba ilegible. Pasaba con `CLL431B` de
  `CLL/CLL.TXT`. Ahora el lector anota el divisor en `df.attrs["divisor"]` y
  esas series se escriben con sus valores tal como venían. Un valor que aun así
  no quepa no se escribe: la unión se detiene con un error que nombra la serie.

Sin huecos, el archivo unido sale idéntico byte a byte al de antes: comprobado
con las seis cronologías de validación.

## 0.8 En Windows no aparecía el splash, y en Linux los diálogos salían en inglés **[error]**

DPI tiene dos puntos de entrada: `run_dpi.py`, que muestra el splash mientras
carga los módulos, y `main_anillos.py`. Desde la 2.3.0 el `.exe` de Windows se
compilaba desde `main_anillos.py`, así que en Windows el splash no se mostraba
nunca. Y cada uno configuraba la aplicación por su cuenta, y habían divergido:
arrancando por `run_dpi.py` —que es como arranca el `.deb`— no se instalaba la
traducción de Qt al español, de modo que los diálogos de abrir y guardar y los
botones estándar salían en inglés, y el programa se presentaba como
`run_dpi.py` y sin versión.

Ahora la configuración vive en un solo lugar, `configurar_aplicacion`, que usan
los dos, y el `.exe` se compila desde `run_dpi.py`. El registro de un error al
arrancar se escribe en la carpeta personal, como `DPI_crash_log.txt`, porque la
del programa no es escribible una vez instalado; después el error se relanza,
para que Windows muestre su aviso en vez de cerrar el programa sin decir nada.
`build_DPI.bat` declara además los backends de matplotlib que usa la
exportación de figuras a SVG y PDF, que `DPI.spec` tenía y el `.bat` no.

## 0.9 Mover la serie con − y + en Co-datación **[nuevo]**

Probar una serie en otra posición obligaba a pasar cada vez por el diálogo del
año base. Bajo el gráfico de arriba, **−** y **+** mueven ahora la serie
seleccionada un año hacia el pasado o hacia el presente, y al dejarlos
presionados recorren varios años. Con dos series marcadas, la correlación móvil
se recalcula sola al soltar el botón. Si la serie queda sin solape suficiente, el
gráfico de abajo se limpia y lo dice en el título: la curva anterior ya no
describiría la posición en que quedó.

Es un cambio de datación, no una vista: se exporta con los años nuevos y
restaurar las correcciones de anillos no lo deshace. Para eso, `↺ Volver`
devuelve la serie a donde estaba. Una prueba de corrección en curso se descarta
y las sugerencias pendientes se borran, porque guardan la serie con los años de
antes y aplicarlas la devolvería a esa datación. Las cronologías no se mueven:
son la referencia.

## 0.10 Eje derecho para los anchos en mm **[nuevo]**

Una cronología en índice y una serie en mm compartían un solo eje, rotulado
según el modo y no según lo que hubiera dibujado: con el Modo COFECHA apagado
decía «mm» aunque hubiera un índice, y la curva de menor rango quedaba aplastada.

Ahora, si conviven las dos unidades, las series en mm pasan a un eje a la derecha
con su propia leyenda, y el izquierdo queda para el índice. Con una sola unidad
hay un solo eje, rotulado con lo que muestra. Cada eje llena el alto del gráfico,
el zoom y el arrastre mueven las curvas juntas, una serie en mm más larga que la
cronología no queda cortada, y funciona igual en el modo de barras. La descarga
respeta los dos ejes y deja cada leyenda a su lado.

Lo transformado se considera índice, y una serie sin transformar, anchos. Una
cronología es índice si su tipo es residual o estándar, como las que crea DPI, y
si no se conoce, si su media cae entre 0.9 y 1.1. La ventana es más estrecha que
el 0.5–1.5 usado para estandarizar porque la media cruda de una especie de
crecimiento lento también ronda 1 mm: de 1968 archivos Tucson en mm, el 83 % cae
en 0.5–1.5 y el 12 % en 0.9–1.1. Las 36 cronologías en índice de ARSTAN medidas
van de 0.915 a 1.003, así que ninguna queda afuera.

## 0.11 Guardar el gráfico de correlación móvil **[nuevo]**

La barra de ese gráfico trae ahora el botón `💾 Descargar`, con las mismas
opciones que el de arriba. La figura incluye las líneas de r = 0 y r = 0.40, y
los puntos de las sugerencias.

## 0.12 La leyenda del gráfico no seguía la paleta **[error]**

Los rótulos de la leyenda quedaban en gris aunque cambiara el tema: el color se
anotaba, pero no se aplicaba a los rótulos que ya estaban en ella. Y en las
figuras descargadas el 📚 de las cronologías salía como un cuadrado vacío, porque
matplotlib no tiene ese emoji; ahora se omite.

## 0.13 En Windows no abría imágenes guardadas en carpetas con tildes o eñes **[error]**

Una imagen guardada en una ruta con caracteres fuera del ASCII —la carpeta
«Imágenes», un usuario con tilde, una carpeta «OneDrive - Universidad…»— no se
abría, y DPI solo decía «no se pudo abrir la imagen». Lo informó un usuario
desde Perú: en los equipos de su universidad funcionaba y en su laptop no. La
causa es que `cv2.imread` abre el archivo en Windows con la API de caracteres
estrechos, que no encuentra esas rutas, y devuelve `None` sin decir por qué.

Ahora los bytes se leen con numpy y se decodifican en memoria, en los cinco
lugares donde DPI lee una imagen: al abrirla, en la autodetección, en EW/LW y en
la intensidad de los canales. La imagen que resulta es la misma: en 55 archivos
reales JPG, PNG, TIFF y BMP, y en un JPG con orientación EXIF, coincide píxel
por píxel con la de `cv2.imread`, así que las mediciones ya guardadas siguen
cayendo en el mismo lugar. Cuando la imagen igual no se puede abrir, el aviso
distingue entre un archivo que no existe y uno con un formato que no se reconoce
o dañado.

---

# 0. Versión 2.4.1 — el orden del AR agrupado

Una sola corrección, pero cambia las cronologías residuales de las colecciones
grandes. **Si generaste cronologías residuales con 2.4.0 o anterior desde una
colección de más de ~50 series, conviene regenerarlas.**

## 0.0 El orden del AR agrupado lo decidía el tamaño de la colección **[error]**

`orden_ar_agrupado` elegía el orden por el **primer mínimo local del AIC** con
`n` igual a la **suma** de los largos de todas las series. Los dos detalles
están mal, y se refuerzan.

El criterio ya estaba medido y descartado en esta misma lista: el primer mínimo
local del AIC es el de `chron.ars` de dplR y acierta 81 % contra los órdenes
que informa COFECHA, frente al 92 % del BIC (§1.3, y la tabla de ideas
descartadas de la sección 8). La función agrupada se quedó sin ese arreglo.

Y la suma de los largos no es el tamaño de muestra. El modelo se aplica a
series individuales, así que el orden tiene que ser el que se justifica para
una serie del largo típico. Con `ntot` la penalización del AIC queda en torno a
1×10⁻⁴ de `log(var)` —es decir, nula—, la traza sale monótona decreciente, el
primer mínimo nunca se dispara y el respaldo `argmin` devuelve el techo
`pmax = 10`. Medido sobre seis colecciones con ρ₁ entre 0,31 y 0,36:

| colección | series | ntot | orden antes | orden ahora |
|---|---|---|---|---|
| COS9 | 19 | 2.186 | 1 | 1 |
| COD9 | 24 | 2.541 | 1 | 1 |
| cos9 (Lenga Congui) | 43 | 4.727 | 1 | 1 |
| ACH | 40 | 7.785 | 10 | 1 |
| CCI11 | 82 | 14.285 | 10 | 1 |
| SGB | 70 | 20.193 | 10 | 1 |

El orden dependía de cuántas series tenía la colección, no de la persistencia
de los datos. Y lo que se modelaba pasado el retardo 1 era un artefacto: las
autocorrelaciones parciales agrupadas salen negativas y sin decaer del retardo
3 al 10 en las seis colecciones, que es la firma de un filtro pasa-altos —el
spline— y no de un proceso autorregresivo. Contra el piso de ruido de una serie
individual quedan por debajo del ruido; agrupar las hacía parecer
significativas.

Ahora el orden se elige por **BIC sobre el largo mediano de las series**, el
mismo criterio de `_seleccionar_orden_ar`, con techo en `ORDEN_AR_MAXIMO`.
Sale AR(1) en las seis colecciones, que es la moda de los órdenes por serie en
todas. Sobre datos sintéticos AR(2) elige 2, y de 5 a 200 series del mismo
conjunto no se mueve.

Lo que gana la cronología, en las tres colecciones que cambian:

| colección | r con la anterior | sd residual | Rbar entre series |
|---|---|---|---|
| SGB | 0,959 | 0,1705 → 0,1849 | 0,358 → 0,376 |
| ACH | 0,969 | 0,1606 → 0,1730 | 0,332 → 0,345 |
| CCI11 | 0,963 | 0,1906 → 0,2081 | 0,407 → 0,448 |

El Rbar **sube**, y ese es el argumento decisivo: el Rbar mide la señal común.
Si quitar el blanqueo de más la aumenta, entonces el AR(10) estaba removiendo
señal compartida —climática— y no persistencia individual, que es lo único que
una cronología residual quiere sacar.

Lo que **no** cambia, y conviene decirlo para no prometer de más: el período
útil de la cronología. Medida la EPS en ventanas móviles de 50 años, el primer
año que cruza 0,85 es el mismo antes y después en las tres colecciones —1156 en
SGB, 1495 en CCI11, 1830 en ACH—, porque a esas profundidades la EPS está
saturada y un Rbar algo mayor no alcanza a correr el umbral. El número de
ventanas sobre el umbral sube apenas, de 149 a 151 y de 96 a 97 sobre 164 y 100.

Tampoco cambia nada del control de calidad del fechado: `orden_ar_agrupado`
solo se usa al construir cronologías, y los módulos de COFECHA eligen el orden
por serie. Las correlaciones de co-datación y el informe de siete partes son
idénticos.

Una nota sobre cómo se detectó, porque explica por qué sobrevivió tanto: con
series AR sintéticas la regla anterior **acierta**, porque ahí las parciales
pasado el orden verdadero son ruido blanco y la traza del AIC sí da la vuelta.
Degenera solo con la cola de parciales que deja el detrending, de modo que
hacen falta colecciones reales para verlo. Apareció al verificar que DendroLen
y DPI entregaran la misma cronología.

---

# 0. Versión 2.4.0 — interfaz, figuras y durabilidad

## 0.1 El tema oscuro era ilegible en Windows **[error]**

En Windows, con el tema oscuro puesto, el informe de la pestaña COFECHA salía
en blanco sobre blanco. En Linux se veía bien, y por eso había pasado
inadvertido.

La causa: un tema en Qt tiene dos mitades y DPI solo aplicaba una. La hoja de
estilos pintaba la LETRA de blanco, pero el FONDO lo seguía decidiendo la
paleta del sistema, y para los editores de texto no había ninguna regla. Con
el tema oscuro de GNOME esa paleta ya era oscura y todo funcionaba por
casualidad; la paleta de Windows es clara.

Reproducido midiendo los píxeles renderizados con una paleta clara de sistema:
antes el widget quedaba con fondo `#ffffff`, dos colores distintos en toda su
superficie y 0,55 % de tinta —el borde—; después, fondo `#1e1e1e` y 12,3 % de
tinta. Ahora `estilos.aplicar_tema` fija paleta y hoja de estilos juntas, y
fuerza el estilo «Fusion», que respeta la paleta en las tres plataformas.

## 0.2 Texto secundario con poco contraste **[error]**

Las etiquetas de apoyo usaban grises fijos (`#888`, `#aaa`, `#ccc`) que en modo
claro quedaban entre 1,19:1 y 3,54:1, por debajo del 4,5:1 que pide la WCAG.
Se comprobó que no existe un gris único que sirva para los dos temas, así que
ahora salen del rol `PlaceholderText` de la paleta: 4,7:1 en claro y 5,0:1 en
oscuro. Se respetaron los grises que van sobre paneles de fondo fijo, donde
cambiarlos los habría roto.

## 0.3 Los gráficos no cambiaban de color con el tema **[error]**

pyqtgraph pinta con sus propios colores y no mira la paleta de Qt: el fondo por
omisión es negro, también con el tema claro. Ahora los gráficos se pintan con
la paleta del tema y se repintan al alternarlo. Verificado por píxeles en los
cinco gráficos principales (series, cronología, correlación móvil, perfil de
quiebre y skeleton).

## 0.4 Descarga de figuras para publicar **[nuevo]**

Botón «Descargar» en los gráficos de cronología y de series. No es una captura:
la figura se vuelve a dibujar con matplotlib, así que la calidad no depende del
tamaño de la ventana. Permite elegir paleta (Claro, Oscuro, Alto contraste,
Sepia —las mismas de Veta—), formato (PNG, SVG, PDF), resolución y tamaño en
centímetros. Se exporta lo que está visible: una serie oculta desde la leyenda
no aparece. La figura sale sin la cuadrícula de fondo, que ayuda a leer en
pantalla pero estorba en una figura publicada. La carpeta y los ajustes se
recuerdan entre sesiones.

matplotlib se importa solo al exportar; si falta, el resto del programa
funciona igual.

## 0.5 Los metadatos de cronología se guardaban truncados **[error]**

El `.json` de metadatos quedaba cortado a la mitad e ilegible, y al reabrir la
cronología se perdía **todo** el metadato, no solo el campo culpable.

La causa: `json.dump` no sabe escribir objetos de numpy ni de pandas
—`sample_depth` es una `pd.Series`, y `EPS_movil` trae claves `np.int64`— y
aborta a mitad de camino, pero como escribe directo sobre el archivo, lo ya
volcado queda en disco. Medido: 376 bytes de JSON inválido donde debían ir 808.

Ahora hay un sanitizador compartido (`json_seguro.py`) y la escritura es
atómica: se escribe en un temporal y recién al final reemplaza al definitivo,
de modo que un fallo no puede dejar un archivo a medias pisando al bueno. Se
aplicó también al sidecar de anomalías, al autoguardado de la medición y a los
perfiles de especie, que corrían el mismo riesgo.

Conviene saber cuál es el riesgo real, porque no es evidente: `np.float64` sí
se serializa —es subclase de `float`—, pero `np.int64`, `np.float32`,
`np.bool_`, `ndarray`, `Series` y `Timestamp` no.

## 0.6 Los perfiles de especie se perdían en la versión instalada **[error]**

Al guardar un perfil de especie, DPI lo escribía junto al programa. Corriendo
desde el código fuente eso funciona, pero una vez instalado esa carpeta es de
solo lectura, así que el guardado fallaba y el programa no avisaba: el perfil
desaparecía al cerrar y había que calibrar la especie otra vez.

Ahora hay dos archivos. Los perfiles que vienen con el programa quedan donde
estaban, de solo lectura; los que crea cada usuario van a su carpeta de
configuración —`%APPDATA%\moicedrus-dpi` en Windows,
`~/.config/moicedrus-dpi` en Linux—, y al abrir se combinan, con los del
usuario por encima. Si aun así el guardado falla, ahora avisa en pantalla en
vez de callarse.

## 0.7 Paquete `.deb` para Debian y Ubuntu **[nuevo]**

Hasta ahora en Linux había que clonar el repositorio e instalar las
dependencias a mano. El `.deb` se instala con doble clic, deja DPI en el menú
de aplicaciones con su ícono y se desinstala como cualquier otro programa.

Incluye metadatos AppStream, que son los que lee el Centro de Software de
Ubuntu para mostrar licencia, sitio web y fecha de la última versión; sin ese
archivo la ficha sale casi vacía, porque el Centro de Software no lee los
datos del paquete Debian.

---

# 1. Motor COFECHA — fidelidad

## 1.1 Las dos maestras **[fidelidad]**

COFECHA mantiene dos versiones de la serie maestra: la que **guarda** con su
opción 6 y muestra en las Partes 3 y 4 está construida **sin** el modelo
autorregresivo; la que usa para **correlacionar** sí lo lleva. Su
documentación no lo distingue.

Establecido con tres líneas de evidencia: dos corridas que solo difieren en la
opción 3 dan archivos de maestra idénticos byte a byte; sobre 274 series de
tres colecciones, correlacionar contra una maestra con AR baja el error de
0,041 a 0,018 y elimina un sesgo de −0,035; y una corrida con una serie
duplicada, donde la maestra *es* la serie, da autocorrelación +0,284 en el
archivo guardado y −0,030 en la serie filtrada.

**Es el cambio de mayor efecto de todo el trabajo.**

## 1.2 El orden de la cadena: AR antes del logaritmo **[fidelidad]**

El manual de la Dendrochronology Program Library describe spline → índice →
AR → logaritmo. DPI aplicaba el logaritmo antes del AR.

La prueba que lo zanja es el orden del modelo, que es un entero: sobre 36
series, el AR aplicado al índice acierta 25 órdenes y aplicado al logaritmo,
19.

## 1.3 Criterio BIC para el orden del AR **[fidelidad]**

> Revertido en 2.6.0 (0.4): con la estabilización de varianza, el primer
> mínimo del AIC acierta 483 de 484 órdenes; el BIC, 375.

Medido contra los órdenes que informa COFECHA:

| criterio | aciertos |
|---|---|
| **BIC** | **33/36 (92 %)** |
| PACF | 32/36 |
| AICc | 25/36 |
| AIC | 24/36 |
| FPE | 24/36 |

Se probó también el primer mínimo local del AIC, que usa dplR en `chron.ars`:
mejora el AIC de 67 % a 81 %, pero no alcanza al BIC.

## 1.4 Orden mínimo del AR en 1 **[fidelidad]**

COFECHA nunca informa orden 0 cuando el AR está activado. Afecta también al
panel de co-datación, donde es la práctica estándar para blanquear.

## 1.5 El AR devuelve la media de la serie, no 1,0 **[error]**

`ar.func` de dplR hace `y <- ar1$resid + ar1$x.mean`. DPI sumaba 1,0 fijo.
Para una correlación da igual —es un desplazamiento— pero **no** para el
logaritmo que viene después, que no es lineal.

Contra las 136 correlaciones por segmento de la Parte 5: el sesgo baja de
−0,0206 a −0,0176 y la desviación media de 0,0750 a 0,0734.

## 1.6 «Corr with Master» es la media de los segmentos **[fidelidad]**

> Revertido en 2.6.0 (0.4): con la estandarización completa la correlación
> global queda a 0,0070 de COFECHA y la media de segmentos a 0,022.

DPI informaba una correlación global sobre todo el solape; COFECHA promedia
las correlaciones por segmento.

| forma | error medio | sesgo |
|---|---|---|
| r global | 0,0519 | +0,0136 |
| **media de segmentos** | **0,0386** | **+0,0009** |

Lo que confirma la hipótesis no es solo el error menor: es que **el sesgo
desaparece**, señal de que se está calculando la misma cantidad.

## 1.7 Spline en escala lineal con piso **[fidelidad]**

> El piso se quitó en 2.6.0 (0.4), salvo cuando el spline cruza cero: con la
> estabilización de varianza ya no hace falta, y alejaba a las series que lo
> tocaban de la maestra de COFECHA.

El spline de Cook se ajusta a la serie cruda. DPI lo ajustaba al logaritmo
para garantizar positividad, y eso ganaba **mientras el AR estaba mal
puesto**; corregido el AR, la escala lineal pasa a ser mejor en todo.

El piso del 10 % de la media evita que el índice se dispare cuando el spline
sobrepasa hacia abajo en los extremos. Barrido contra la corrida real:

| piso | maestra | error | DBC200B |
|---|---|---|---|
| 0,05 | 0,9549 | 0,0518 | 0,360 |
| **0,10** | **0,9709** | **0,0359** | **0,425** |
| 0,15 | 0,9690 | 0,0381 | 0,421 |

## 1.8 La rigidez del spline no llegaba al cálculo **[error]**

`estandarizar_serie` recibía el parámetro pero `_detrend_serie_indice` usaba
siempre la constante del módulo. **La opción 1 de la corrida no hacía nada.**

## 1.9 Media aritmética y leave-one-out cerrado **[fidelidad]**

El manual de COFECHA dice que promedia aritméticamente. Con media aritmética
el leave-one-out es exacto en tiempo constante; con biweight no lo es —el
umbral duro cambia qué observaciones pesan cero, con errores de hasta 1,09—,
así que la biweight quedó como opción con recálculo real.

## 1.10 La rejilla de segmentos **[fidelidad]**

COFECHA no ancla los segmentos al último año: los empieza en años divisibles
por el avance. Verificado en dos archivos independientes.

## 1.11 El solape mínimo es *avance + 1* **[fidelidad]**

Cruzando cada celda de la Parte 5 con su solape en dos archivos, la separación
es exacta y sin excepciones: **todo solape ≥ 26 aparece con valor y todo ≤ 25
queda en blanco**, con segmentos de 50 y avance 25. DPI usaba 0,6 del largo, o
sea 30, y descartaba los segmentos de 26 a 29 años —justamente los extremos de
las series cortas.

## 1.12 La codificación de la Parte 4 **[fidelidad]**

Extrayendo los valores de la Parte 3 y las barras de la Parte 4 del mismo
archivo: **cada letra vale 0,25 desviaciones típicas**, no 0,2. La disposición
también era otra: ocho columnas de 50 años, 400 años por página.

## 1.13 Ancho de página, formato numérico y recuentos **[fidelidad]**

El ancho es 132, no 131. Los valores menores que uno se escriben sin cero
inicial (`.751`). Y los anillos **comprobados** no son los totales: un anillo
solo puede comprobarse si otra serie cubre ese año.

## 1.14 Parte 2: el bloque derecho pegado al gráfico **[error]**

COFECHA usa un eje fijo que llena la línea; la escala de DPI se adapta al
período y el bloque quedaba en una columna fija, dejando un hueco enorme.

## 1.15 Parte 6: todas las series, numeración correlativa **[error]**

Verificado en un archivo real: COFECHA imprime las 40 series numeradas de 1 a
40 sin saltos. DPI se saltaba las que no tenían problemas y la numeración
quedaba con huecos.

## 1.16 Nota sobre las columnas filtradas **[nuevo]**

Tres líneas sobre el encabezado de la Parte 7 declaran cómo se calculan y que
COFECHA informa cerca del doble en esas dos columnas. Es la única discrepancia
que quedó sin explicar; no entra en ninguna correlación ni en el marcado de
segmentos.

## 1.17 Estado final

| conjunto | series | DPI | COFECHA |
|---|---|---|---|
| Ciprés QLH | 69 | 0,5795 | 0,5793 |
| Araucaria ACI10 | 169 | 0,5722 | 0,5674 |
| Lenga cos8 | 36 | 0,4565 | 0,4466 |

Error medio por serie: **0,018**, desde 0,065 al comienzo. Baja a 0,014 en
series de más de 250 años. Con umbrales de decisión de 0,30 y 0,40 **no hay
ninguna discrepancia** con COFECHA en las 238 series de las dos colecciones
grandes.

---

# 2. Rendimiento

## 2.1 Motor vectorizado **[nuevo]**

Con 96 series el programa se colgaba; extrapolando, 1600 habrían tardado unas
ocho horas.

El diagnóstico fue por perfilado, no por intuición: **el 83 % del tiempo se
iba en una sola función** que convertía cada serie con `to_numeric().dropna()`
dentro de un doble bucle.

Tres ideas: una matriz alineada de años por series; leave-one-out en forma
cerrada, restando el aporte de la serie en vez de recalcular; y sumas
acumuladas para que la correlación de cualquier ventana salga en tiempo
constante.

| series | antes | ahora |
|---|---|---|
| 48 | 41 s | 0,23 s |
| 96 | ~2,5 min | 0,46 s |
| 1600 | ~8 h | 8,8 s |

**Verificado que no cambian los números:** con el mismo maestro, el motor
nuevo reproduce el viejo con error máximo de 1×10⁻¹⁴.

## 2.2 Hilo de fondo y caché **[nuevo]**

El análisis corre fuera del hilo de la interfaz, con barra de progreso y botón
de cancelar. El resultado se cachea por firma: cambiar qué partes imprimir solo
reformatea; cambiar un parámetro real dispara el recálculo automáticamente.

---

# 3. Localizador de quiebres

Es la parte original de DPI: responde *en qué año* está el error, con
resolución de un año, donde COFECHA trabaja con segmentos de 50.

## 3.1 El módulo **[nuevo]**

`modulo_quiebres.py`. Formula el año del quiebre como el parámetro a estimar:
para cada año candidato y cada desfase, evalúa la partición completa y elige
la que maximiza la correlación conjunta. Con sumas acumuladas cada partición
se evalúa en tiempo constante, así que probar miles de hipótesis toma
milisegundos.

## 3.2 La partición tiene que ser global **[error]**

Evaluar solo una ventana alrededor del quiebre daba error de 40 años, contra
2 de la versión global: con pocos datos aparecen óptimos espurios en cualquier
parte de la serie.

## 3.3 Corrección de un sesgo de +1 año **[error]**

El óptimo cae en el primer año del tramo bien fechado y el anillo faltante
está un año antes.

## 3.4 La zona compatible **[nuevo]**

Un año entra si su correlación no se distingue de la del óptimo, comparando en
escala z de Fisher a menos de un error estándar. No es un umbral inventado: es
la precisión con que se puede medir una correlación con esos datos.

## 3.5 Orden por estrechez del anillo **[nuevo]**

Dentro de la zona, los años se ordenan por lo estrecho que es cada uno en la
cronología: un anillo ausente aparece donde el árbol casi no formó leño.

## 3.6 Tramo mínimo adaptativo **[error]**

Un valor fijo de 15 años dejaba sin material a las series cortas, y era la
causa de que el roble rindiera mal. Pero las series largas prefieren tramos
grandes, que estabilizan la correlación.

La regla es una décima parte de la serie, entre 10 y 30 años, y iguala o supera
al mejor valor fijo en las cuatro especies. El roble pasó de 91 % a **100 %**
de cobertura de la zona.

## 3.7 El nulo de colección **[nuevo]**

La búsqueda prueba miles de configuraciones, así que siempre encuentra algo.
Decidir si el hallazgo es real exige un contraste, y costó tres intentos.

**Rotar la cronología** eliminaba los falsos positivos pero rechazaba los casos
verdaderos: rotar destruye la señal, la base cae a cero y cualquier partición
gana mucho.

**Series sustitutas sintéticas** con la misma correlación y el mismo espectro
detectaban todo, pero dejaban pasar hasta un 39 % de falsos positivos: ninguna
sustituta reproduce la complejidad de una serie real, y la búsqueda explota
justamente eso.

**La salida fue no inventar el nulo sino medirlo:** correr la misma búsqueda
sobre las otras series de la colección, que están fechadas, y quedarse con el
percentil 95 de sus ganancias.

| especie | falsos positivos | detección |
|---|---|---|
| Roble | 6 % | 100 % |
| Ciprés | 6 % | 100 % |
| Araucaria | 0 % | 100 % |
| Lenga | 11 % | 78 % |

## 3.8 Tres fuentes de series para el nulo **[nuevo]**

Se acumulan: las cargadas en el panel, **las que se usaron para construir la
cronología en su pestaña** —el caso más común y el que antes se perdía— y las
cargadas expresamente con el botón «📊 Referencia», para cuando solo se tiene
una cronología ya hecha y una serie por cofechar. Estas últimas no entran a la
lista ni se cofechan.

## 3.9 El informe en prosa **[nuevo]**

Dice qué tramo correlaciona bien y con qué r, dónde baja, cuántos anillos
sobran o faltan y entre qué años, y qué años conviene revisar primero.

**La acción va con todas las letras** —"hay que INSERTAR 1 anillo"— porque
COFECHA escribe "+1" y esa deducción se equivoca seguido.

Los tramos se califican al 90, 95 o 99 %, no solo al 99 % de COFECHA: aquel
sirve para sospechar de series ya fechadas, este orienta una revisión que
todavía no ocurrió.

## 3.10 El perfil del quiebre **[nuevo]**

Cada punto es un experimento: se supone que el error está en ese año, se aplica
la corrección y se mide cómo queda la serie **completa**. Un pico angosto
significa que el año está determinado; una meseta, que elegir uno sería falsa
precisión.

Al lado va un panel explicativo con divisor movible.

## 3.11 Filtro de sugerencias **[nuevo]**

Las candidatas que bajan la correlación ya no se muestran.

## 3.12 Validación completa

Sobre las cuatro especies, con cinco escenarios de error:

| escenario | zona | top 8 | signo |
|---|---|---|---|
| 1 anillo ausente | 100 % | 42–94 % | 83–100 % |
| 1 anillo falso | 92–100 % | 42–100 % | 83–100 % |
| 2–3 ausentes | 100 % | 50–79 % | 67–100 % |
| 2–3 falsos | 92–100 % | 25–79 % | 75–100 % |
| **ausente + falso** | **42–45 %** | **27–33 %** | — |

**El caso difícil está identificado y es del método, no de la
implementación.** Cuando un ausente y un falso se cancelan, el desplazamiento
neto es cero y ninguna partición revela el problema por correlación.

Pero el programa **se calla** en esos casos: se pronuncia solo el 14–45 % de
las veces, y cuando lo hace acierta el 80–100 %. Ahí la herramienta que
corresponde sigue siendo el skeleton sobre la madera.

---

# 4. Lectura de datos

## 4.1 La precisión del formato Tucson es POR SERIE **[error]**

El formato no declara su precisión: se deduce del marcador de fin de cada
serie, como hace dplR en `readloop.c`.

| terminador | precisión | divisor |
|---|---|---|
| `999` | 0,01 mm | 100 |
| `-9999` | 0,001 mm | 1000 |
| sin terminador | sin escalar | 1 |

**DPI dividía siempre por 1000.** Con un archivo en centésimas —habitual en
material antiguo y en buena parte de la ITRDB— dejaba todos los anchos **diez
veces más chicos**. No afecta el cofechado, porque es un factor constante,
pero arruina cualquier cifra en milímetros: crecimiento medio, incremento en
área basal, comparación entre sitios.

## 4.2 El 999 no siempre es fin de serie **[error]**

Solo lo es en archivos de centésimas. En milésimas es un ancho válido de
0,999 mm, y tomarlo como terminador **truncaba la serie ahí**.

---

# 5. Estandarización y cronología

## 5.1 Curvas de ajuste negativas **[error]**

Con series de caída fuerte, la exponencial negativa o la recta pueden cruzar
cero y el índice se dispara: sobre 69 series de ciprés con ajuste lineal, una
producía un índice de **13.509**.

Tres cambios:

**El umbral no es cero sino el 10 % de la media.** dplR solo comprueba ≤ 0, y
eso deja pasar el caso peor: una tendencia positiva pero diminuta hace el
mismo daño. En una serie el ajuste nunca cruzaba cero y aun así daba 43,5.

**Se descarta la curva entera**, no solo los años malos, como ARSTAN y dplR.
Parchar por año deja una serie cuyo índice significa una cosa en un tramo y
otra en el resto.

**Se avisa y se deja elegir.** Un diálogo muestra la serie cruda con las cinco
curvas superpuestas y una tabla comparativa; se puede aplicar un método a todo
el grupo o uno por serie, y el informe registra cuáles fueron y con qué método
se resolvieron.

El criterio automático es en dos etapas: se descarta todo método que cruce
cero y, entre los que sobreviven, se elige el de mayor correlación mediana con
la maestra de las series sanas. **No** se usa el índice máximo, porque un
máximo cercano a 1 se consigue de dos maneras opuestas —buen ajuste, o ajuste
que se come toda la variabilidad—.

## 5.2 Rbar entre árboles **[nuevo]**

Dos radios del mismo árbol comparten el individuo, no solo el sitio. Contarlos
como réplica independiente **infla el Rbar**, la EPS y la SSS.

DPI separa por árbol reutilizando el lector de códigos:

| | mismo árbol | entre árboles | efectivo |
|---|---|---|---|
| Ciprés QLH (69 series / 46 árboles) | 0,815 | 0,430 | 0,450 |
| Araucaria ACI10 (169 / 99) | 0,693 | 0,250 | 0,280 |
| Roble QUI2 (31 / 16) | 0,910 | 0,632 | 0,660 |
| Lenga cos8 (36 / 27) | 0,445 | 0,227 | 0,250 |

**El caso que lo justifica:** en una colección de araucaria los radios del
mismo árbol correlacionaban 0,597 y los árboles entre sí solo 0,087. El Rbar
simple daba 0,291, casi el triple, y el período utilizable se acortaba **72
años** al corregirlo.

El efectivo a veces **sube**, como en ciprés y lenga: no es una corrección
conservadora por sistema.

## 5.3 SSS **[nuevo]**

Qué fracción de la señal de tu propia cronología conserva cada año. A
diferencia de la EPS, que compara contra una población infinita, la SSS compara
contra la colección que realmente tienes, y es la pregunta correcta para
decidir desde qué año usar la cronología.

## 5.4 Rbar sobre series detrendadas **[error]**

Se calculaba sobre las crudas, y eso lo inflaba: las tendencias decadales hacen
que las series brutas covaríen a largo plazo aunque no compartan señal
climática.

## 5.5 Gleichläufigkeit **[error]**

La fórmula de dplR da crédito **completo** cuando ambas series están planas en
el mismo par de años. DPI le daba medio punto. Con mediciones a 0,01 mm los
valores repetidos no son raros.

## 5.6 Media biponderada alineada con dplR **[fidelidad]**

`tbrm` suma 1e-6 a la escala —lo que evita la división por cero sin tratar el
caso aparte— y su corte del peso es inclusivo. Es la agregación por omisión de
la pestaña de cronología.

## 5.7 El spline, verificado contra la fuente

El Fortran original de Ed Cook modificado por Holmes está en `src/capsf.f95`
de dplR. Traducido literalmente y comparado con el de DPI: **r = 1,000000,
diferencia máxima 0,00000**. No es una hipótesis descartada: es una
verificación.

---

# 6. Interfaz y flujo de trabajo

## 6.1 Ícono y versión centralizados **[error]**

`run_dpi.py` buscaba `dpi_icon.ico` pero el archivo es `dpi.ico`. En Windows
se veía igual porque PyInstaller lo incrusta en el ejecutable; en Linux fallaba
en silencio.

## 6.2 Casillas del modo COFECHA **[error]**

Se creaban pero quedaban fuera de todo layout: invisibles y congeladas.

## 6.3 El zoom del gráfico de medición **[error]**

Se reiniciaba en cada anillo medido. Ahora el encuadre se recalcula solo
cuando cambia el conjunto de series dibujadas.

## 6.4 Métodos de correlación unificados **[error]**

Medición y Skeleton usaban diferencias-log; Co-Datación usaba el método
COFECHA. El mismo par de series daba **0,7679 y 0,8104** según dónde se mirara,
sin que nada lo explicara. Hoy hay un solo módulo, `modulo_transformacion.py`,
y un selector idéntico en las tres pestañas.

## 6.5 Ordenamiento de códigos al unir **[nuevo]**

Un código como QLH107A son tres cosas: sitio, número de árbol y radio.
Ordenar alfabéticamente daba COS1, COS10, COS2. Cubre radios compuestos,
códigos sin radio, renombrados por duplicado y prefijos con símbolos. Sirve
también para ordenar un archivo ya unido.

## 6.6 Panel inferior con tres pestañas **[nuevo]**

Correlación móvil, Informe y Perfil del quiebre, cada una con su barra de zoom
independiente.

## 6.7 Detalles de la interfaz

- El botón de barras se movió junto a «Ver todo», donde se esperan los
  controles de ese gráfico **[error]**
- Selección de fila completa en la tabla de sugerencias, con color que se
  impone sobre el fondo de origen **[error]**
- Tipo y tamaño de letra del informe, con Garamond, persistentes entre
  sesiones **[nuevo]**
- Botón «🗑 Nuevo análisis» en la pestaña COFECHA **[nuevo]**
- Hover con el año y leyenda nombrada en el perfil **[error]**

## 6.8 Instalador de escritorio para Linux **[nuevo]**

`instalar_lanzador_linux.py` detecta la carpeta del proyecto y el intérprete,
extrae siete tamaños de ícono e instala el `.desktop`. En Wayland el compositor
no puede leer el ícono desde la ventana: necesita ese archivo y el
identificador `setDesktopFileName`, ahora declarado en los dos puntos de
entrada.

---

# 7. Documentación **[nuevo]**

Cinco documentos: la guía de defensa y los manuales de Medición, COFECHA,
Cronología y Skeleton, y Co-Datación.

---

# 8. Lo que se probó y se descartó

Vale la pena tenerlo escrito: si alguien propone una de estas ideas, ya está
medida.

| idea | resultado |
|---|---|
| Verificación por consistencia para ordenar candidatas | Peor: 62→58 % con señal fuerte |
| Ventana local en vez de partición global | Error de 40 años contra 2 |
| Detrending por diferencia en vez de cociente | Espejismo de una serie; sobre 14 cae de 0,96 a 0,82 |
| Nulo por rotación de la cronología | Rechaza los casos verdaderos |
| Nulo por sustitutas sintéticas | Hasta 39 % de falsos positivos |
| Quitar la constante del logaritmo | Mejora aislada, empeora de punta a punta |
| Descartar los primeros residuos del AR | Peor en las dos métricas que importan |
| Respaldo a la media al estilo dplR en el spline | Error 0,0495 contra 0,0359 (antes de 2.6.0; ver 0.4) |
| Maestra biponderada para la fidelidad | Error 0,0423 contra 0,0379 |
| Primer mínimo del AIC para el orden | 81 %, contra 92 % del BIC, sin la estabilización de varianza; con ella es el que va (0.4) |
| Rigidez o forma del filtro distintas | Cresta plana; el spline de Cook es el mejor |
| Relleno de extremos del spline | Sin efecto medible |
| Métodos alternativos de estimación del AR | Burg y mínimos cuadrados dan lo mismo |

---

# 9. Lo que queda abierto

1. **Las columnas filtradas de la Parte 7.** COFECHA informa el doble de
   varianza y ninguna de siete transformaciones lo reproduce. Documentado en el
   informe; no afecta ningún cálculo.
2. **Las series cuyo spline cruza cero.** Cerrado en 2.6.0 lo que se llamaba
   «el 3 % de la estandarización» (0.4): faltaba la estabilización de
   varianza. Queda abierta la regla de COFECHA para las series cuyo spline
   cruza cero, 3 de 484, donde DPI pone un piso del 10 % de la media. Y la
   amplitud de la estabilización es empírica: 0,878 desviaciones típicas en
   4.04P; en 6.06P, el ejecutable suelto, 0,99.
3. **Errores que se cancelan.** Un ausente y un falso en la misma serie se
   detectan menos de la mitad de las veces. Es una limitación del método.

---

# 10. Decisiones tomadas a conciencia

- El `+0` del encabezado de la sección [A] no calca el original
- `_spline_cook`, `_fit_trend` y `_detrend_serie_indice` siguen en
  `modulo_codatacion.py`, aunque los use la pestaña COFECHA
- El respaldo de curva completa aplica a las tres pestañas, no solo a
  cronología: se activa en 1 de 168 series con la cadena de COFECHA

---

*Registro de cambios · DPI 2.3.0 · Suite MoiCedrus*
