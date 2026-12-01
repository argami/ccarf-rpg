# CCAR-F Arena — mecánica del juego

Documento de referencia. Todo lo que sigue está decidido; lo que no está decidido aparece al final, marcado.

---

## 1. Qué es

Un mundo 2D por el que se mueven varios jugadores a la vez. No hay combate: hay **duelos de preguntas**. Te encuentras con una criatura y la interrogas, o te encuentras con una persona y os preguntáis lo mismo hasta que uno falla.

El juego prepara el examen CCAR-F sin reproducir sus preguntas: usa preguntas **propias** escritas sobre el temario publicado. Las preguntas son públicas y compartibles, así que el servidor nunca necesita conocer la respuesta correcta — solo el estado del duelo.

**Independencia total del proyecto de flashcards:**
- Worker distinto, con nombre distinto. Nunca rutas nuevas en `ccarf-sync`.
- Namespace propio de Durable Objects para las salas.
- Claves de `localStorage` con prefijo propio (`arena_*`), sin reutilizar `ccarf_*`.
- Sin beacon de Cloudflare Web Analytics compartido.
- Único artefacto compartido: **una copia** del JSON de preguntas, generada por script propio.

---

## 2. El mundo

> **Controles (decidido):** las **flechas** mueven y el **ratón** gira la cámara. Arrastrar orbita 360°, la rueda acerca y aleja. `Shift` corre. `E` habla. El movimiento es relativo a la cámara, nunca al cuerpo: retroceder no gira al personaje.

**Una sola pantalla, sin scroll.** Cinco zonas interiores en anillo, cinco costuras entre ellas y una plaza central. Todo visible a la vez.

```
              D1 Agentes
         ╱                  ╲
   D5 Contexto   ( plaza )   D2 Herramientas
         ╲                  ╱
        D4 Prompting —— D3 Configuración
```

- **Zonas interiores (5)** — el dominio puro. Solo preguntas de ese dominio.
- **Costuras (5)** — el cruce entre dos zonas vecinas. Mezcla 50/50 de los dos dominios.
- **Plaza (1)** — mezcla de los cinco. Es el centro y el destino.

La geometría del mapa es un mnemónico del temario: si recuerdas el mapa, recuerdas los cinco dominios. Ninguna zona se diseña como decorado; cada una tiene su terreno propio (arcos y bifurcaciones, taller, ciudad de edificios iguales, bosque con ecos, costa con niebla).

Reparto real del banco de preguntas:

| Zona | Dominio | Preguntas |
|---|---|---:|
| D1 | Agentes | 79 |
| D2 | Herramientas / MCP | 58 |
| D3 | Claude Code y configuración | 71 |
| D4 | Prompting y salida estructurada | 71 |
| D5 | Contexto y fiabilidad | 68 |
| | **Total** | **347** |

---

## 3. Los dos medidores

> **Sustituido por la sección 13.** Los "puntos" de zona desaparecen; ahora hay experiencia (niveles), vida y monedas. Las cartas y la cobertura siguen vigentes.

Cada zona tiene **dos números**, y una zona solo se domina con los dos llenos.

| Medidor | Qué mide | Tope | De dónde sale |
|---|---|---|---|
| **Puntos** | cuánto sabes | 200 | solo duelos contra personas |
| **Cartas** | cuánto has recorrido | 60 % del banco de la zona | criaturas y duelos |

**Cartas exigidas (60 %):** D1 47/79 · D2 35/58 · D3 43/71 · D4 43/71 · D5 41/68 → **209 preguntas distintas** en total.

Solo cuenta la **primera vez** que contestas una carta. Repetir no suma amplitud, igual que repetir una criatura no da puntos.

Esa división es el corazón del juego:

- **Las criaturas llenan el medidor de cartas** (se repiten, nunca dan puntos de nota).
- **Las personas llenan el de puntos** (finitas, escasas, con bonus por corregir errores).

Jugar solo te hace recorrer el mundo. Jugar con alguien te hace entrar en la plaza. Hacen falta las dos cosas.

---

## 4. Niveles de zona

El número de puntos de la zona decide qué puertas se abren:

| Puntos de zona | Nivel | Qué abre |
|---:|---|---|
| 0–79 | 1 | nada |
| 80–129 | 2 | la costura, si la zona vecina también está en 2 |
| 130–199 | 3 | atajos hacia la plaza |
| 200 | 4 | zona dominada |

- **Suelo por zona: 80.** Con menos de 80 en cualquier zona no se entra a la plaza, aunque la suma dé.
- **Plaza: suma ≥ 720** (de 1000) **y** las 209 cartas vistas.

---

## 5. Criaturas

- **Ocho por zona**, cada una ligada a un subdominio: entre todas recorren la zona entera.
- **Siempre presentes, en sitios fijos.** Puntos de aparición conocidos.
- **Aparecen sin aviso.** Cruzas por su sitio y te interpelan; no hay icono previo ni elección de evitarlas.
- **Reaparecen.** Tras vencerlas, el sitio queda vacío entre **2 y 3 minutos** y luego vuelve la criatura.
- **Duelo de 3 preguntas, 2 aciertos para ganar.**
- **Recompensa: +12 puntos**, pero **solo la primera vez que vences a esa criatura concreta**. Las siguientes victorias no dan puntos: dan cartas nuevas (si la pregunta no la habías visto) y un poco de EXP de nivel.
- Rendimiento decreciente por criatura: 12 la primera vez, 6 la segunda, 3 la tercera, 0 después.

Techo real del mundo en solitario: 8 × 12 = 96 por zona, **480 en las cinco**. La plaza pide 720. Nunca se llega solo, y no hace falta ninguna regla que lo prohíba: el exp del mundo es finito por diseño.

**Huir** es posible: te cuesta la posición (retrocedes al borde del sitio) y la criatura revive al instante, así que huir no gana nada. Sirve solo para no quedarte atascado.

---

## 6. Duelo contra persona — el duelo espejo

Es la mecánica central. Sustituye a cualquier idea anterior de mano de cartas: **la pregunta la pone el juego, no el jugador**.

**Reglas:**

1. Se sortea una pregunta del dominio de la zona (uno de los dos, si es costura; cualquiera de los cinco, en la plaza).
2. **Los dos la ven a la vez y contestan a la vez.** No se ve la elección del otro hasta que ambos han respondido.
3. **20 segundos** por pregunta. Sin respuesta, cuenta como fallo.
4. Si **ambos aciertan** o **ambos fallan**, siguiente pregunta.
5. Si uno acierta y el otro falla, **gana el que acierta**.
6. **Máximo 8 rondas.** Si sigue empatado, gana quien tenga mejor precisión acumulada en ese duelo. Nunca una moneda.

**Reparto de preguntas:** el sorteo prefiere cartas que **ninguno de los dos** haya contestado. Si no las hay, cartas que al menos uno no haya visto. Así los veteranos no se encierran en el mismo 20 % del banco.

**Recompensa al ganar: +60**, más **+20 por cada carta que habías fallado antes y ahora aciertas**, máximo dos. Un duelo vale 60, 80 o 100.

**Al perder: +10** si en ese duelo acertaste alguna carta que tenías fallada. Perder no resta, pero enseñar durante una derrota sí cuenta. Una vez por rival y día.

**Nadie rechaza un duelo entre humanos**: si te encuentran, se juega. Y el mismo rival no puntúa dos veces el mismo día.

---


### El duelo saca a los dos del mundo

Quien entra en un duelo **desaparece para los demás** mientras dura. No es un truco visual: es la regla que impide que un tercero se meta, que alguien sea retado dos veces a la vez o que el duelo se rompa porque pasa alguien corriendo.

- Los dos avatares dejan de transmitirse; el resto ve el sitio vacío.
- Nadie puede retar a quien está en duelo, ni interactuar con él, ni verlo.
- Al terminar, los dos reaparecen **exactamente donde estaban**, con un fundido de un segundo.
- Huir de un duelo (cerrar la pestaña, desconectarse) cuenta como **derrota**: se paga la vida correspondiente y el rival cobra la experiencia.
- Consecuencia buscada: esconderse en un duelo no sirve para escapar, porque el duelo cuesta vida y tiempo.


### Lo que hay ahora mismo en la demo

Implementado y comprobado en `demo/ccarf-arena-demo.html`:

- **Criaturas = guardianes de dominio, con modelos reales.** Cinco criaturas del pack **Quaternius Cute Monsters (CC0)**: cíclope (agentes), cangrejo (herramientas), calavera (configuración), dragón amarillo (prompting) y fantasma (contexto). Traen animaciones de Idle, Walk, Death y Hit, así que caminan de verdad.
- **Atacan solas.** Si te acercas a menos de **12 m** y no estás ya en un duelo, el guardián te ve, se gira hacia ti y viene a **2,8 m/s** andando. Al alcanzarte (3,1 m) empieza el duelo automáticamente y sale el aviso "*te ha visto*". Si huyes más de **24 m** se rinde y vuelve a su puesto. Después de un duelo tiene **14 s de espera**: no se encadenan dos seguidos contra el mismo bicho.
- **Mueren y desaparecen.** Al ganarles se reproduce su animación de muerte y, segundo y medio después, **se borran del mundo**: no queda ni el modelo, ni el aro, ni el nombre. Vuelven a su puesto **tres minutos** después. Si lo mataste, está muerto; el mundo solo se repuebla pasado un rato.
- **Acercarse a un guardián** y pulsar `E` también abre el duelo, sin esperar a que te alcance: es la forma de retar tú primero. El panel tapa el mundo con un velo oscuro y desenfocado: eso es la regla de "desaparecer" en su versión de un jugador.
- **Duelo contra criatura:** 3 preguntas del dominio de la zona, 20 s cada una, 2 aciertos para ganar. Cada fallo quita 10 de vida. Al ganar: +12 de experiencia la primera vez, +2 monedas y +15 de vida.
- **Duelo espejo:** los dos contestan a la vez y no se ve la elección del otro hasta que ambos han respondido. Gana el primero que acierte mientras el otro falla; cinco rondas y si nunca se separan, empate. Cada fallo propio quita 25 de vida.
- **Tiempo agotado cuenta como fallo, pero no revela nada.** Si no contestas, pierdes la vida correspondiente y pasas a la siguiente pregunta **sin marcar ninguna opción**: ni la correcta en verde ni la tuya en rojo. Así el reloj no se convierte en una forma de ver la solución sin arriesgar.
- **Morir** cierra el duelo, muestra la pantalla de derrota y devuelve al jugador con el 50 % de la vida, sin perder experiencia, monedas ni cartas.
- **HUD** con las dos barras: vida en rojo, experiencia en oro con el nivel y el progreso hacia el siguiente. Subir de nivel sube la vida máxima (+20) y el aviso sale por el toast.

Dos cosas que quedan fuera y hay que decidir antes de la versión buena:

1. **Las 46 cartas de respuesta múltiple están excluidas del duelo** (301 de 347 son de respuesta única). El duelo espejo se resuelve con una sola letra; para meter las múltiples hace falta un tipo de pregunta con varias casillas y reglas de puntuación propias.
2. **El banco está en inglés.** Los escenarios y las preguntas solo existen en inglés; lo que está traducido es la explicación (`why_correct_es`). Si el juego va a ser en español, hacen falta 347 escenarios traducidos, que es el trabajo más grande de todo el proyecto.

## 7. La plaza

> **Sustituido parcialmente por la sección 13.** La plaza se abre con el **nivel 5 (720 de experiencia)**, no con 720 de puntuación.

- Se entra con **720 de puntos** y **209 cartas distintas** en las cinco zonas, con **mínimo 80** en cada una.
- Dentro: duelos al 100 % mezclado, y el **simulacro completo** — 60 preguntas, 120 minutos, reparto 16/11/12/12/9 (los pesos reales del examen: 27/18/20/20/15), escala 100–1000, corte en 720.
- El simulacro usa los pesos del examen **a propósito**: las puertas de las zonas son iguales entre sí (nadie compensa), pero el examen de verdad sí compensa, y el jugador debe notarlo antes de presentarse.

**Grada:** antes de clasificarse se puede entrar a mirar y a practicar contra criaturas de la plaza, que dan nivel alto. No se puntúa. Sirve para que el centro tenga vida desde el día uno y para que el que mira quiera llegar.

---

## 8. Cómo se llega, en números

> **Sustituido por la sección 13.** Ver allí las cuentas de experiencia, vida y monedas.

Camino típico hasta la plaza:

- ~209 cartas vistas entre criaturas y duelos (≈ 1,5 h de contestar).
- 96 puntos por zona como máximo en solitario; el resto, contra personas.
- Plaza a 720: unos **10–12 duelos humanos ganados**, dos por zona.

Con cinco amigos, es una tarde y media. Con un solo amigo, no se llega — y eso es una decisión de diseño, no un fallo: el juego es de dos.

---

## 9. Lo que hay que guardar por jugador

Un registro por carta con tres estados — **no vista / vista / fallada** — y el número de veces que se falló. De ahí salen el bonus del duelo y el medidor de cartas. Es el dato más importante del juego.

Además: puntos por zona, criaturas vencidas (para el exp único), y marca de tiempo de la última victoria contra cada rival (para el "una vez al día").

Nada de esto sale del juego. No se comparte con el proyecto de flashcards.

---

## 10. Anti-farmeo, resumido

| Riesgo | Freno |
|---|---|
| Farmear criaturas por puntos | Las criaturas nunca dan puntos de nota |
| Farmear el exp del mundo | Exp decreciente por criatura y a cero |
| Farmear el bonus de corrección | Cada carta paga su bonus una sola vez en la vida |
| Farmar un rival concreto | Mismo rival, una victoria puntúa al día |
| Veterano cazando novatos | Solo puntúa contra alguien a un escalón de tu nivel de zona |
| Repetir preguntas para inflar amplitud | Solo cuenta la primera vez por carta |
| Rechazar duelos perdiendo | No hay rechazo entre humanos |

---

## 11. Pendiente de decidir

1. **Nombre de las criaturas.** Apareció como "mousthropics"; no está confirmado que sea ese.
2. **Motor.** Phaser 4 + Cloudflare Workers + Durable Objects (una sala por zona, WebSocket hibernado) es la opción recomendada: URL compartible, gratis en el plan gratuito, sin servidor que mantener. Alternativa: Godot + Colyseus, mejor herramienta de mapa pero exige servidor y distribución.
3. **Arte.** Ilustración única de fondo (1–3 noches) con los polígonos de zona invisibles encima, antes que un tilemap real (12–18 noches).
4. **Qué pasa si un jugador se desconecta a mitad de duelo:** ¿victoria del otro, o el duelo se anula sin puntos?

---

## 12. Anexo — constantes

```
# --- progreso -------------------------------------------------
EXP_POR_NIVEL           144
EXP_PLAZA               720   (nivel 5)
NIVEL_MAX                10
EXP_DUELO_GANADO         60
EXP_BONUS_CORREGIDA      20   (máx. 2 por duelo → 60/80/100)
EXP_DUELO_PERDIDO        10   (si corrigió alguna; 1 vez/rival/día)
EXP_CRIATURA             12   (solo la primera vez de cada criatura)

# --- vida -----------------------------------------------------
VIDA_BASE               100
VIDA_POR_NIVEL          +20   (nivel 5 = 180)
VIDA_TOPE_NIVEL5        180   (congelada: los niveles 6–10 no dan vida)
DANO_FALLO_HUMANO        25
DANO_FALLO_CRIATURA      10
CURA_AL_GANAR            15
REGEN                   % de la barra, fija en tiempo: 50 % / 60 s
                        → barra entera en 120 s, a cualquier nivel
REGEN_TRAS_COMBATE        8 s
COMIDA                   canalización 10 s → 50 % de la barra (interrumpible)
CAMA                     instantáneo → 100 % (solo en la posada)
MUERTE                   revives al 50 %, sin perder EXP ni cartas
ATURDIDO_TRAS_RESUCITAR  10 s (no te pueden retar)
REGEN_DOBLE_TRAS_RESUCITAR  20 s

# --- monedas --------------------------------------------------
MONEDA_CARTA_NUEVA        1   (primera vez que aciertas una carta)
MONEDA_CORRECCION         2   (una vez por carta en la vida)
MONEDA_DUELO              5
MONEDA_CRIATURA           2   (primera victoria sobre esa criatura)
DROP_REPETICION          25 %  → 1 moneda
DROP_UNO_POR_CICLO       sí     (una tirada por reaparición)
PRECIO_BEBIDA             2   → +15 %
PRECIO_RACION             5   → +30 %
PRECIO_PLATO              9   → +50 %
PRECIO_CAMA              14   → 100 %
INVENTARIO_COMIDAS_MAX    5
ENFRIAMIENTO_COMIDA      60 s

# --- mundo ----------------------------------------------------
POSADAS                   6   (1 por zona + 1 en la plaza)
DISTANCIA_MEDIA_POSADAS 250 m
COBERTURA                60 %  (209 cartas: 47/35/43/43/41)
CRIATURAS_POR_ZONA        8
TIEMPO_PREGUNTA          20 s
CRIATURA_PREGUNTAS        3    (2 aciertos para ganar)
```

---

## 13. Economía v2 — experiencia, vida y monedas

Sustituye al sistema de puntos por zona de §3, §4 y §8. El mundo, el duelo espejo y las criaturas no cambian.

### Tres cosas que se ganan y se pierden

| | Qué es | Se gana | Se pierde | Se gasta en |
|---|---|---|---|---|
| **Experiencia** | progreso permanente | ganando duelos | nunca | nada, solo sube |
| **Vida** | margen de error | con el tiempo y comida | fallando | — |
| **Monedas** | tiempo | aprender cosas nuevas | — | comida y cama |

Regla que mantiene las tres separadas: **las monedas compran tiempo, nunca progreso.** No se compra EXP, ni cartas, ni niveles. Si el dinero comprara progreso, el que más paga llega antes a la plaza.

### Experiencia y niveles

144 de EXP por nivel. El nivel 5 se alcanza a los **720**, y el nivel 5 abre la plaza — el mismo 720 de antes, ahora como umbral de nivel en vez de nota escalada.

| Nivel | EXP acumulada | Qué abre |
|---:|---:|---|
| 1 | 0 | zona propia |
| 2 | 144 | costura con la vecina |
| 3 | 288 | segunda costura |
| 4 | 432 | atajos al centro |
| **5** | **720** | **la plaza** |
| 6–10 | +144 por nivel | títulos y cosméticos |

Las criaturas dan 12 solo la primera vez de cada una: 96 por zona, **480 en todo el mundo**. Sigue siendo imposible llegar a 720 sin medirse con personas.

### Vida

La vida máxima sube **20 por nivel** y **se congela en 180 al llegar al nivel 5**. Los niveles 6–10 no dan vida: en la plaza todo el mundo está al 5 o más, y si siguiera creciendo, quien lleva más tiempo tendría más aguante en los duelos que de verdad importan.

El daño es **plano**, no porcentual: 25 por fallo contra una persona, 10 contra una criatura. Plano es lo que convierte "subo de nivel" en "*aguanto más fallos*".

| Nivel | Vida | Fallos de 25 | Segundos por fallo |
|---:|---:|---:|---:|
| 1 | 100 | 4 | 30 s |
| 2 | 120 | 4 | 25 s |
| 3 | 140 | 5 | 21 s |
| 4 | 160 | 6 | 19 s |
| **5** | **180** | **7** | **17 s** |

**La regeneración es un tiempo fijo, no una cantidad por segundo.** 50 % de la barra cada 60 s: barra entera en 120 s, a cualquier nivel. En puntos por segundo eso son 0,83/s con 100 de vida y 1,50/s con 180, pero el reloj es siempre el mismo. Subir de nivel no acelera la curación: abarata cada error en tiempo real (30 s → 17 s).

Comer no es instantáneo: **10 s de canalización** que devuelven el 50 % de la barra. Si te retan mientras comes, pierdes la comida. Dormir en la posada sí es instantáneo y deja la barra al 100 %.

### Muerte

Morir **no cuesta experiencia, ni cartas, ni posición**. Despiertas en la posada más cercana al 50 % de vida, con 10 s de aturdimiento en los que no te pueden retar y con la regeneración al doble durante 20 s. El castigo real no es la pérdida: es que entras en la siguiente pelea con menos margen para equivocarte.

### Monedas

| Acción | Monedas |
|---|---:|
| Primera vez que aciertas una carta nueva | 1 |
| Corregir una carta que habías fallado | 2 |
| Ganar un duelo contra una persona | 5 |
| Vencer una criatura | 2 |

Pagan una sola vez por carta y por criatura: repetir no da nada. Techo de toda la vida: ~620 monedas recorriendo las 347 cartas; llegando a la plaza con 209 vistas, unas 210.

**Las criaturas además sueltan monedas al morir.** La primera vez que vences a una criatura, suelta 2 monedas garantizadas. A partir de ahí puede soltar 1 más, con un 25 % de probabilidad, y solo **una vez por ciclo de reaparición**: si vuelves a matar a la misma criatura antes de que se regenere, no suelta nada. Así el mundo da un goteo de dinero por recorrerlo, pero no se puede ordeñar la misma criatura en bucle.

Con 40 criaturas repartidas por el mundo, recorrerlo entero da del orden de 80 monedas de primera vez y un goteo de ~10 por vuelta completa. Es calderilla comparada con los duelos (5 cada uno) y con las cartas nuevas: suficiente para una ración cuando vas justo, insuficiente para vivir de matar bichos.

La moneda **se acredita sola** al morir la criatura, con un "+1" flotante y un aviso. Nada de objetos en el suelo que haya que recoger: en un mundo con gente pasando, un pickup que se puede pisar por otro es una fuente de bugs y de disputas para cero diversión.

| Artículo | Precio | Devuelve | Ahorra |
|---|---:|---:|---:|
| Bebida | 2 | 15 % | 15 s |
| Ración | 5 | 30 % | 30 s |
| Plato caliente | 9 | 50 % | 50 s |
| Cama | 14 | 100 % | ~100 s |

Todas rondan 0,1 monedas por segundo ahorrado: se elige por situación, no por matemáticas. Una sesión de 6 duelos da 30 monedas y en esos 6 duelos se pierden ~150 de vida; comprando raciones recuperas ~180. **Recuperas casi todo lo que gastas, pero nunca sales ganando.**

### Posadas

Seis, estáticas, parte del mapa: una en la puerta de cada zona y una en la plaza. Son la única luz encendida de noche y se ven desde 150 m. Tres funciones: punto de respawn, referencia de orientación y tienda con PNJ.

Al ser estáticas no son entidades de servidor: son geometría y una caja de colisión. Viven en el archivo del mapa como una tabla de seis entradas `{id, x, z, zona, nombre}`, de la que salen el minimapa, el respawn y el punto de venta. Del lado del servidor solo hace falta recordar la última posada, y aun eso se puede calcular por distancia.

### Lo que hay que guardar por jugador

- `exp`, `nivel` (derivado de `exp`).
- `vida` actual, y el instante del último daño para la regeneración.
- `monedas`, y el inventario de comida con su enfriamiento.
- `cartas` con tres estados: no vista / vista / fallada — sirve para cobertura, para las monedas y para el bonus de corrección.
- La última posada visitada.

---
