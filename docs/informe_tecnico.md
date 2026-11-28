# Informe Técnico: Consulta y Optimización de Rutas de Costo Mínimo en una Red de Transporte

**Proyecto Final II — Análisis y Diseño de Algoritmos**  
**Entorno verificado:** Python `3.14.5` (CPython 64 bits), Windows 11 (`10.0.26200-SP0`), Intel(R) Core(TM) Ultra 5 235U (14 núcleos lógicos)  
**Datos experimentales de respaldo:** [`results/experiment_metadata.json`](../results/experiment_metadata.json), [`results/raw_measurements.csv`](../results/raw_measurements.csv) (1,500 filas crudas) y [`results/summary_measurements.csv`](../results/summary_measurements.csv) (322 filas agregadas)

---

## 1. Definición del Problema, Alcance, Exclusiones y Supuestos

### 1.1 Formulación formal del problema

Sea $G = (V, E, w)$ un grafo ponderado dirigido (o no dirigido, representado mediante expansión simétrica de aristas) donde:
- $V$ es un conjunto finito no vacío de nodos ($|V| = n$) que representan estaciones, intersecciones, centros logísticos o terminales de transporte, identificados mediante cadenas únicas `id` y una etiqueta descriptiva `name`.
- $E \subseteq V \times V$ es el conjunto de aristas dirigidas ($|E| = m$) que representan tramos de conexión directa entre pares de nodos $(u, v)$.
- $w : E \to \mathbb{R}$ es una función de costo finito que asigna a cada tramo $(u, v) \in E$ un peso real $w(u, v) \in (-\infty, +\infty)$ expresado en una **unidad única homogénea a nivel de instancia** (`UnitType`: `km`, `min`, `h`, `MXN` o `USD`).

Un **camino dirigido** $P$ desde un nodo origen $s \in V$ hasta un nodo destino $t \in V$ es una secuencia finita de nodos $P = (v_0, v_1, \dots, v_k)$ con $k \ge 0$ tal que $v_0 = s$, $v_k = t$ y $(v_{i-1}, v_i) \in E$ para todo $1 \le i \le k$. El **costo total** del camino es la función aditiva:

$$W(P) = \sum_{i=1}^{k} w(v_{i-1}, v_i)$$

Por convención estructural, el camino trivial de longitud cero ($k = 0$, cuando $s = t$ sin recorrer aristas) tiene costo $W((s)) = 0$. El **costo mínimo** $\delta(s, t)$ entre $s$ y $t$ se define como:

$$\delta(s, t) = \begin{cases} 
+\infty & \text{si no existe ningún camino dirigido de } s \text{ a } t \text{ en } G, \\
-\infty & \text{si existe un camino de } s \text{ a } t \text{ que pasa por un ciclo dirigido } C \text{ con } W(C) < 0, \\
\min \{ W(P) : P \text{ es un camino dirigido de } s \text{ a } t \} & \text{en cualquier otro caso.}
\end{cases}$$

El problema consiste en diseñar, implementar desde cero y evaluar empíricamente un sistema capaz de responder consultas individuales $(s, t)$, consultas de un origen a todos los destinos $\{s\} \times V$, lotes arbitrarios de consultas $\{(s_1, t_1), \dots, (s_q, t_q)\}$ y el problema de todos los pares $V \times V$, devolviendo para cada par un contrato inmutable `QueryResult` que clasifique la consulta en uno de cuatro estados (`OPTIMA_FINITA`, `INALCANZABLE`, `COSTO_NO_ACOTADO` o `ENFOQUE_INCOMPATIBLE`), reconstruya la secuencia exacta de nodos y tramos cuando $\delta(s, t) \in \mathbb{R}$, audite la validez estructural de la ruta y registre métricas desglosadas de tiempo de preparación, tiempo de consulta, operaciones elementales y memoria auxiliar.

### 1.2 Alcance del sistema

El alcance cubierto y verificado en este proyecto abarca:
1. **Ingesta y validación estricta de datos (`src/data_io.py`):** Lectura y escritura de redes en formato JSON y CSV de archivo único, con validación exhaustiva de tipos, unicidad de identificadores de nodos, existencia de extremos de aristas, homogeneidad de unidad de medida y rechazo de pesos no numéricos, booleanos o no finitos (`NaN`, `Inf`, `-Inf`).
2. **Modelado dual de la red (`src/graph.py`):** Preservación íntegra de todas las aristas originales en `raw_edges` y construcción de una estructura de adyacencia simplificada (`adjacency`) que expande conexiones bidireccionales, resuelve aristas paralelas conservando la de costo mínimo, separa lazos $u \to u$ en `self_loops` y registra lazos negativos en `negative_self_loop_nodes`.
3. **Dos motores algorítmicos propios sin librerías de grafos (`src/algorithms.py`):**
   - `DijkstraSolver` apoyado en un montículo binario mínimo implementado desde cero (`BinaryMinHeap`) con caché de árboles de caminos mínimos por origen.
   - `FloydWarshallSolver` con matrices densas $D$ y $\text{next\_node}$, equipado con detección parcial exacta de ciclos negativos mediante máscaras de bits por nodo.
4. **Auditoría automática de rutas (`verify_route`):** Verificación independiente post-consulta para garantizar que toda ruta reportada como `OPTIMA_FINITA` exista físicamente tramo a tramo en el grafo y que la suma de sus pesos coincida con `total_cost` dentro de una tolerancia de $10^{-9}$.
5. **CLI, exportación y visualización (`src/cli.py`, `src/exporter.py`, `src/visualizer.py`):** Ejecución por línea de comandos y sesión interactiva, exportación a CSV/JSON y renderizado PNG con `matplotlib` para redes de hasta 20 nodos.
6. **Evaluación experimental reproducible (`experiments/benchmark.py`, `experiments/plot_results.py`):** Protocolo de 4 bloques sobre 42 instancias y 250 configuraciones (1,500 corridas medidas).

### 1.3 Exclusiones explícitas

Quedan fuera del alcance del sistema:
- **Optimización multicriterio simultánea (Pareto):** Cada instancia opera bajo una única magnitud (`km`, `min`, `h`, `MXN` o `USD`). No se combinan distancia y tarifa en un mismo archivo; si se intenta mezclar unidades por arista, `load_json` lanza `DataFormatError`.
- **Pesos dinámicos dependientes del tiempo (FIFO / Time-Dependent Shortest Paths):** Los pesos $w(u, v)$ son estáticos durante la vida de la instancia cargada.
- **Restricciones de capacidad de flujo (Max-Flow / Min-Cost Flow) o ventanas de tiempo (VRPTW):** No se modela congestión por volumen de tráfico ni límites de carga vehicular.
- **Cálculo de caminos simples más cortos en presencia de ciclos negativos:** Si un par $(s, t)$ puede transitar por un ciclo negativo, el problema de encontrar el *camino simple* (sin repetir vértices) de menor costo es **NP-duro** (reducción directa desde *Hamiltonian Path*). El sistema sigue la definición estándar de teoría de grafos y reporta `COSTO_NO_ACOTADO` ($\delta(s, t) = -\infty$).
- **Visualización gráfica de redes con $|V| > 20$:** El trazado circular en `src/visualizer.py` se restringe deliberadamente a `MAX_NODES = 20` para evitar saturación visual y superposición ilegible de etiquetas.

### 1.4 Supuestos de diseño

1. **Aditividad y estacionariedad de costos:** El costo de una ruta compuesta por varios tramos es la suma algebraica exacta de los costos de sus tramos individuales en punto flotante IEEE 754 de doble precisión (`float` de 64 bits en Python).
2. **Racionalidad de simplificación de multiaristas:** Si existen múltiples aristas dirigidas paralelas entre el mismo par ordenado $(u, v)$ en la misma unidad (por ejemplo, tres tarifas o vías entre `A` y `D` con pesos $7$, $4$ y $6$ en `red_casos_especiales.json`), cualquier ruta de costo mínimo elegirá invariablemente la arista de menor peso ($4$). Por tanto, conservar el mínimo en `adjacency` y contabilizar las descartadas en `duplicates_simplified` preserva exactamente todos los costos óptimos $\delta(s, t)$.
3. **Inercia de lazos no negativos:** Un lazo $u \to u$ con peso $w(u, u) \ge 0$ jamás reduce el costo de un camino simple; ignorarlo en `adjacency` (conservándolo en `self_loops`) evita ciclos triviales de peso cero. Por el contrario, un lazo $u \to u$ con $w(u, u) < 0$ es un ciclo negativo inmediato de longitud 1 y se registra en `negative_self_loop_nodes`.
4. **Entorno de memoria principal:** Toda la red cabe en la memoria RAM del proceso; los tamaños de estudio experimental ($|V| \in [4, 100]$, $|E| \in [4, 3960]$) operan íntegramente en memoria sin paginación a disco.

---

## 2. Investigación de Alternativas Algorítmicas y Justificación

### 2.1 Análisis comparativo de las 3 alternativas estudiadas

Para resolver el problema de rutas de costo mínimo se investigaron tres algoritmos fundamentales de la literatura clásica: **Dijkstra (1959)**, **Bellman-Ford (Bellman, 1958; Ford, 1956)** y **Floyd-Warshall (Floyd, 1962; Warshall, 1962)**.

| Criterio | Alternativa 1: Dijkstra (con `BinaryMinHeap` y caché por origen) | Alternativa 2: Bellman-Ford (relajación iterativa por origen) | Alternativa 3: Floyd-Warshall (programación dinámica matricial $V \times V$) |
|---|---|---|---|
| **Paradigma algorítmico** | Estrategia voraz (*greedy*) de etiquetado permanente por incremento monótono de distancia desde un origen $s$. | Programación dinámica por longitud en número de aristas ($1$ hasta $|V|-1$ relajaciones globales desde $s$). | Programación dinámica sobre el conjunto de vértices intermedios permitidos $\{1, \dots, k\}$. |
| **Tipo de problema nativo** | Un origen a un destino (con parada temprana) o un origen a todos los destinos (*Single-Source Shortest Paths*, SSSP). | Un origen a todos los destinos (SSSP). | Todos los pares (*All-Pairs Shortest Paths*, APSP) en una sola fase de preparación. |
| **Complejidad temporal (1 origen $\to$ todos)** | $O((|V| + |E|) \log |V|)$ con montículo binario. | $O(|V| \cdot |E|)$ en el peor caso; $O(k_{\text{iter}} |E|)$ con parada temprana si no hay cambios. | $O(|V|^3)$ en preparación + $O(|V| + L)$ para extraer las $|V|$ rutas de longitud $L$. |
| **Complejidad temporal (todos los pares $V \times V$)** | $O(|V|(|V| + |E|) \log |V|)$ ejecutando una vez desde cada origen. | $O(|V|^2 \cdot |E|)$ (que escala a $O(|V|^4)$ en grafos densos con $|E| = \Theta(|V|^2)$). | $\Theta(|V|^3)$ independiente de la densidad de aristas $|E|$. |
| **Complejidad espacial auxiliar** | $O(|V|)$ para una consulta sin caché; hasta $O(|V|^2)$ si se almacenan en caché los árboles de los $|V|$ orígenes. | $O(|V|)$ por origen; $O(|V|^2)$ si se cachean todos los orígenes. | $\Theta(|V|^2)$ fijo para las matrices `dist` ($n \times n$) y `next_node` ($n \times n$) más vectores de máscaras de bits $O(|V|)$. |
| **Soporte de pesos negativos ($w < 0$)** | **No.** El invariante voraz falla si $w(u, v) < 0$. Debe rechazar la instancia (`ENFOQUE_INCOMPATIBLE`). | **Sí.** Calcula rutas óptimas finitas si no hay ciclos negativos alcanzables. | **Sí.** Calcula rutas óptimas finitas para todos los pares no afectados por ciclos negativos. |
| **Detección de ciclos negativos** | No aplica (rechaza cualquier peso negativo preventivamente en $O(|E|)$ durante `prepare`). | Detecta ciclos negativos alcanzables desde $s$ en la iteración $|V|$-ésima, más requiere BFS/DFS adicional para marcar todos los destinos afectados. | Detecta cualquier ciclo negativo del grafo verificando la diagonal principal $D[k][k] < 0$ y permite identificar en $O(1)$ por consulta si el par $(u, v)$ pasa por algún $k$ negativo. |

### 2.2 Justificación de las 2 alternativas seleccionadas (`DijkstraSolver` y `FloydWarshallSolver`)

Se seleccionaron **Dijkstra** y **Floyd-Warshall** como los dos motores principales del sistema (y se implementó **Bellman-Ford** como oráculo independiente de verificación en `src/generators.py` y `experiments/benchmark.py`) por tres razones técnicas y experimentales:

1. **Contraste algorítmico máximo entre enfoques (Voraz SSSP bajo demanda vs. Programación Dinámica APSP con preprocesamiento total):**
   - **Dijkstra** tiene un costo de preparación prácticamente nulo ($\Theta(|E|)$ solo para verificar ausencia de pesos negativos: $0.0118\text{ ms}$ a $0.1751\text{ ms}$ en todas las redes medidas) y concentra el trabajo en el momento de la consulta, siendo sensible a la densidad $|E|$ y al número de orígenes distintos consultados.
   - **Floyd-Warshall** invierte la relación: realiza un preprocesamiento cúbico intensivo $\Theta(|V|^3)$ en `prepare()` ($0.3611\text{ ms}$ en $|V|=20$ hasta $65.3312\text{ ms}$ en $|V|=100$ alta), tras el cual cada consulta puntual verifica alcanzabilidad en $O(1)$ y reconstruye el camino en $O(L)$ donde $L$ es el número de tramos de la ruta.
   - Esta dualidad permite estudiar empíricamente el **punto de equilibrio (*crossover*)** en función del número de consultas repetidas $q$ y de la densidad de la red.

2. **Complementariedad de dominio ante pesos negativos y ciclos negativos:**
   - En redes de transporte convencionales (distancias en `km`, tiempos de traslado positivos en `min` o `h`, peajes en `MXN`/`USD`), todos los pesos son no negativos y Dijkstra es la opción natural para consultas puntuales o desde un centro de distribución.
   - En modelos con descuentos por transbordo, subsidios tarifarios o recuperación de energía en pendientes (pesos negativos en `red_negativa_valida.json` o `red_ciclo_negativo_aislado.json`), Dijkstra es teóricamente inválido, mientras que Floyd-Warshall resuelve toda la matriz de pares y clasifica de forma exacta qué pares específicos sufren `COSTO_NO_ACOTADO` y cuáles conservan una ruta `OPTIMA_FINITA`.

3. **Superioridad estructural de Floyd-Warshall sobre $V \times$ Bellman-Ford para el régimen multi-par con pesos negativos:**
   - En redes con pesos negativos o al evaluar todos los pares en redes densas ($|E| = \Theta(|V|^2)$), repetir Bellman-Ford desde cada nodo cuesta $O(|V|^2 |E|) = O(|V|^4)$ y requiere ejecutar un recorrido de propagación de ciclos negativos por cada origen. Floyd-Warshall resuelve todos los pares en $\Theta(|V|^3)$ con bucles matriciales altamente compactos y permite codificar la alcanzabilidad hacia y desde todos los ciclos negativos mediante operaciones bit a bit en $O(1)$ por par.

---

### 2.3 Respuesta explícita a las 6 preguntas de investigación

1. **¿Por qué el algoritmo de Dijkstra falla en presencia de aristas con peso negativo y por qué no basta con sumar una constante positiva a todas las aristas?**  
   - *Fallo del invariante voraz:* La demostración de corrección de Dijkstra depende de que, al extraer de la cola de prioridad el nodo no visitado $u$ con menor distancia tentativa $d[u]$, ningún camino que pase por otro nodo no visitado $x$ (con $d[x] \ge d[u]$) pueda llegar a $u$ con un costo menor que $d[u]$. Esto solo es cierto si toda arista posterior tiene peso $w \ge 0$. En `data/instances_manual/red_negativa_valida.json`, desde `A` existen las aristas $A \to B = 4$ y $A \to C = 2$, pero existe una arista negativa $C \to B = -3$. El camino óptimo hacia $B$ es $A \to C \to B$ con costo $2 + (-3) = -1$ (y hacia $D$ es $A \to C \to B \to D$ con costo $1$). Si un nodo ya cerrado pudiera ser mejorado más tarde por una arista negativa muy grande después de haber sido extraído del montículo, el algoritmo voraz sin re-apertura ya habría propagado distancias subóptimas a sus sucesores.  
   - *Por qué no basta desplazar pesos sumando $M > 0$:* Si se suma una constante $M > 0$ a cada arista $(u, v)$ para que $w'(u, v) = w(u, v) + M \ge 0$, entonces el nuevo costo de cualquier camino $P$ con $k$ aristas pasa a ser $W'(P) = W(P) + k \cdot M$. La penalización $k \cdot M$ depende del **número de tramos $k$** del camino: un camino de 2 aristas recibe $+2M$, mientras que un camino de 3 aristas recibe $+3M$. En `red_ejemplo_dirigida.json`, el camino $A \to B \to D$ tiene 2 tramos y costo $4 + 1 = 5$, mientras que el óptimo $A \to C \to B \to D$ tiene 3 tramos y costo $1 + 2 + 1 = 4$. Si sumáramos $M = 2$ a cada arista, $A \to B \to D$ pasaría a costar $5 + 2(2) = 9$ y $A \to C \to B \to D$ pasaría a costar $4 + 3(2) = 10$, **alterando la ruta óptima** a favor del camino con menos aristas. (La única transformación válida que preserva caminos óptimos es el re-escalado por potenciales de Johnson, $w'(u, v) = w(u, v) + p(u) - p(v)$, donde la suma telescópica en cualquier camino $s \leadsto t$ cancela los nodos intermedios: $W'(P) = W(P) + p(s) - p(t)$, que depende solo de los extremos y no de $k$).

2. **¿Cómo distinguir algorítmicamente entre un grafo con pesos negativos válido y un grafo con ciclos de costo negativo, y por qué un ciclo negativo en una región del grafo no invalida necesariamente todas las consultas?**  
   - Un grafo con pesos negativos es **válido para caminos mínimos finitos** entre $s$ y $t$ si todo ciclo dirigido $C$ alcanzable desde $s$ y desde el cual se pueda alcanzar a $t$ satisface $W(C) \ge 0$. En nuestras instancias generadas `neg_n*_sinciclo`, esto se garantiza constructivamente mediante la técnica de potenciales ($w(u, v) = \text{base}(u, v) + p(u) - p(v)$ con $\text{base}(u, v) \ge 1$), pues a lo largo de cualquier ciclo cerrado la suma de diferencias de potencial $\sum (p(u) - p(v)) = 0$, quedando $W(C) = \sum \text{base}(u, v) > 0$.  
   - En cambio, existe un **ciclo negativo** si para algún vértice $k \in V$ existe un camino cerrado no vacío de $k$ a $k$ con suma total estrictamente negativa ($D[k][k] < 0$ en Floyd-Warshall, o relajación exitosa en la ronda $|V|$ de Bellman-Ford).  
   - **Localidad del efecto (`COSTO_NO_ACOTADO` parcial):** Un ciclo negativo $C$ reduce sin cota el costo de ir de $u$ a $v$ **si y solo si** existe un vértice $k \in C$ tal que existe camino $u \leadsto k$ y existe camino $k \leadsto v$. Si $u$ no puede llegar al ciclo ($D[u][k] = \infty$) o el ciclo no puede llegar a $v$ ($D[k][v] = \infty$), ninguna caminata válida de $u$ a $v$ puede pasar por $C$. En `red_ciclo_negativo_aislado.json`, el ciclo $N_1 \to N_2 \to N_3 \to N_1$ suma $-1$, haciendo que $(S, T)$ sea `COSTO_NO_ACOTADO`, pero la componente $(A, B, C, D)$ está desconectada del ciclo y la consulta $(A, D)$ tiene un mínimo finito bien definido e inmutable igual a $4\text{ min}$ (`OPTIMA_FINITA`). Incluso para el propio nodo $S$ que entra al ciclo ($S \to N_1 = 2$), la consulta $(S, S)$ es `OPTIMA_FINITA` con costo $0$ porque desde $N_1$ no se puede regresar a $S$.

3. **¿A partir de qué volumen de consultas repetidas ($q$) sobre una misma red el costo de preprocesamiento $\Theta(|V|^3)$ de Floyd-Warshall se amortiza frente a ejecutar Dijkstra repetidamente?**  
   - Teóricamente, sin caché, $q$ consultas independientes de Dijkstra cuestan $O(q (|V| + |E|) \log |V|)$, que iguala al preprocesamiento $\Theta(|V|^3)$ de Floyd-Warshall cuando $q \approx \frac{|V|^3}{(|V| + |E|) \log |V|}$. Con caché por origen en `DijkstraSolver`, a lo sumo se ejecutan $|V|$ corridas completas de Dijkstra (una por cada origen distinto consultado), acotando el trabajo acumulado de las corridas de Dijkstra a $O(\min(q, |V|) \cdot (|V| + |E|) \log |V| + q \cdot L)$, mientras que Floyd-Warshall cuesta $\Theta(|V|^3) + O(q \cdot L)$.  
   - **Respuesta empírica medida en el Bloque 2 (`|V| = 50`):** En `results/summary_measurements.csv` y `results/grafica_consultas_repetidas.png`, al incrementar el número de consultas aleatorias $q \in \{1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2500\}$, el cruce exacto (interpolación log-log sobre las medianas de las 3 semillas) ocurre en:
     - **$q \approx 33\text{ consultas}$ ($33.3$)** para **densidad baja** ($|E| = 150$): para $q=20$, Dijkstra tarda $2.3882\text{ ms}$ vs $3.3960\text{ ms}$ de Floyd-Warshall; para $q=50$, Dijkstra sube a $4.8162\text{ ms}$ mientras Floyd-Warshall se mantiene en $3.6445\text{ ms}$.
     - **$q \approx 17\text{ consultas}$ ($16.7$)** para **densidad alta** ($|E| = 980$): como cada origen nuevo en Dijkstra debe inspeccionar $6.5\times$ más aristas que en densidad baja, Dijkstra pasa de $4.2664\text{ ms}$ en $q=10$ a $7.8533\text{ ms}$ en $q=20$, cruzando la curva de Floyd-Warshall ($6.5219\text{ ms}$ en $q=20$) mucho antes.
     - **Caso especial 1-origen-a-todos (`un_origen_todos`, $q = 50$ consultas con el mismo origen):** Aquí Dijkstra **nunca** es superado por Floyd-Warshall ($0.4270\text{ ms}$ vs $3.6284\text{ ms}$ en baja; $0.7006\text{ ms}$ vs $6.9868\text{ ms}$ en alta), porque las 50 consultas comparten un único origen y se resuelven con 1 sola ejecución del árbol de Dijkstra.

4. **¿Cómo impacta la densidad del grafo ($|E|$ frente a $|V|^2$) en el tiempo de ejecución y en el número de operaciones de Dijkstra frente a Floyd-Warshall?**  
   - En **Dijkstra**, cada arista saliente de un vértice extraído se inspecciona y potencialmente provoca una inserción (`push` + `_sift_up` en $O(\log |V|)$) en `BinaryMinHeap`. En cambio, la estructura de triple bucle anidado de **Floyd-Warshall** itera sobre $k, i, j \in \{0, \dots, |V|-1\}$, por lo que su número de operaciones de preparación es $\Theta(|V|^3)$ independientemente de $|E|$.  
   - **Evidencia medida en el Bloque 1 (`|V| = 100`, todos los pares):** Al pasar de densidad baja ($|E| = 300$, densidad $0.0303$) a densidad alta ($|E| = 3,960$, densidad $0.4000$, es decir, **$13.2\times$ más aristas**):
     - Las operaciones medianas de **Dijkstra** aumentan **$5.49\times$** (de $197,300$ a $1,082,360$ operaciones) y su tiempo mediano de núcleo se más que duplica (**$+111.7\%$**, de $109.1627\text{ ms}$ a $231.0763\text{ ms}$).
     - Las operaciones medianas de **Floyd-Warshall** permanecen **prácticamente invariantes** (de $1,071,436$ a $1,060,976$ operaciones, una variación de apenas $-0.98\%$ debida a la longitud media de los caminos reconstruidos) y su tiempo mediano de núcleo cambia solo un **$+22.4\%$** (de $108.1459\text{ ms}$ a $132.3405\text{ ms}$), debido a que en densidad baja la poda `if dik == INF: continue` y `if dkj == INF: continue` evita sumas internas en las primeras iteraciones de $k$, mientras que en densidad alta la matriz $D$ es finita casi desde $k=0$.

5. **¿Qué tratamiento formal deben recibir las anomalías topológicas como nodos aislados, aristas paralelas (duplicadas), lazos ($u \to u$) y grafos mixtos (aristas dirigidas y bidireccionales)?**  
   - **Nodos aislados:** Deben conservarse en $V$ con lista de adyacencia vacía `adjacency[u] = {}`. Para $u \neq v$, toda consulta $(u, v)$ o $(v, u)$ donde uno sea aislado produce `INALCANZABLE`, mientras que $(u, u)$ produce `OPTIMA_FINITA` con costo `0.0` y ruta `[u]` (salvo que $u$ tenga un lazo negativo $u \to u < 0$, en cuyo caso $(u, u)$ es `COSTO_NO_ACOTADO`).  
   - **Aristas paralelas (duplicadas):** Deben preservarse intactas en `raw_edges` para trazabilidad de datos, pero en `adjacency[u][v]` se conserva únicamente $\min_{(u,v,w)} w$, incrementando el contador `duplicates_simplified`. En `red_casos_especiales.json`, las tres aristas $A \to D$ con pesos $7, 4, 6$ se simplifican a peso $4$ (`duplicates_simplified = 2`).  
   - **Lazos ($u \to u$):** Nunca se insertan en `adjacency`. Si $w(u, u) \ge 0$ (como $C \to C = 2$ en `red_casos_especiales.json`), se almacena en `self_loops` y se ignora en el cálculo de rutas simples. Si $w(u, u) < 0$ (como $L \to L = -1$ en `red_casos_especiales.json`), se añade además a `negative_self_loop_nodes`: esto activa `has_negative_weights = True` (haciendo que Dijkstra reporte `ENFOQUE_INCOMPATIBLE`) y en Floyd-Warshall fija $D[L][L] = -1 < 0$, clasificando $(L, L)$ como `COSTO_NO_ACOTADO`.  
   - **Grafos mixtos / bidireccionales:** Si la red es no dirigida (`directed = False`), toda arista $(u, v, w)$ se inserta en ambos sentidos $u \to v$ y $v \to u$ (cuando $u \neq v$). Si la red es dirigida (`directed = True`), las aristas son unidireccionales por defecto salvo aquellas con `bidirectional = True` (como $R \leftrightarrow T = 1$ en `red_unidireccional.json`), las cuales se expanden en ambos sentidos.

6. **¿Cómo afecta la elección de estructuras de datos en Python (diccionarios de adyacencia y caché de árboles vs. listas bidimensionales densas) al consumo real de memoria auxiliar?**  
   - Aunque tanto la caché completa de $|V|$ árboles de Dijkstra como las matrices $n \times n$ de Floyd-Warshall tienen complejidad espacial asintótica $\Theta(|V|^2)$ al consultar todos los pares, las constantes estructurales de CPython producen una diferencia sustancial medida con `tracemalloc`:
   - En `FloydWarshallSolver`, el estado se almacena en dos listas de listas de tamaño $n \times n$ (`dist` con `float` y `next_node` con `int`) más vectores lineales `_reach_neg` y `_from_neg`.
   - En `DijkstraSolver(use_cache=True)`, al consultar todos los pares se almacenan en `self._cache` un total de $n$ tuplas `(dist, pred)`, donde cada `dist: dict[str, float]` y `pred: dict[str, str]` es una tabla hash independiente de Python con sobrecarga de cubetas (*buckets*) y punteros por cada uno de los $n$ nodos.
   - **Evidencia medida (`results/summary_measurements.csv`, Bloque 1):** Para $|V| = 100$ (todos los pares), la memoria auxiliar pico de **Floyd-Warshall** es de **$519.87\text{ KB}$** (baja) y **$487.30\text{ KB}$** (alta), mientras que **Dijkstra con caché completa de 100 orígenes** alcanza **$1,000.04\text{ KB}$** (baja) y **$998.05\text{ KB}$** (alta), es decir, prácticamente **el doble de memoria auxiliar** ($1.92\times$ a $2.05\times$). En contraste, cuando se realiza **una sola consulta (`una_consulta`)** en $|V| = 50$, Dijkstra solo cachea 1 origen y consume apenas **$10.90\text{ KB}$** (baja) y **$17.28\text{ KB}$** (alta) frente a los **$106.41\text{ KB}$** y **$103.98\text{ KB}$** de Floyd-Warshall (**$6\times$ a $9.8\times$ menos memoria a favor de Dijkstra**).

---

## 3. Diseño, Modelo de Datos, Pseudocódigo, Corrección y Complejidad

### 3.1 Modelo de datos y decisiones de arquitectura

La arquitectura del sistema (`src/`) desacopla estrictamente la representación de datos, la topología del grafo y los algoritmos de resolución:

```mermaid
classDiagram
    class UnitType {
        <<enumeration>>
        KM = "km"
        MIN = "min"
        HORAS = "h"
        MXN = "MXN"
        USD = "USD"
        +parse(value: str) UnitType
    }
    class QueryStatus {
        <<enumeration>>
        OPTIMA_FINITA
        INALCANZABLE
        COSTO_NO_ACOTADO
        ENFOQUE_INCOMPATIBLE
    }
    class Node {
        +str id
        +str name
    }
    class Edge {
        +str source
        +str target
        +float weight
        +bool bidirectional
    }
    class Network {
        +str name
        +UnitType unit
        +bool directed
        +list~Node~ nodes
        +list~Edge~ edges
        +dict metadata
    }
    class TransportGraph {
        +bool directed
        +UnitType unit
        +list~Edge~ raw_edges
        +dict adjacency
        +list self_loops
        +set negative_self_loop_nodes
        +int expanded_edge_count
        +int duplicates_simplified
        +from_network(network: Network) TransportGraph
        +weight(u: str, v: str) float
        +isolated_nodes() list~str~
    }
    class RouteLeg {
        +str origin
        +str destination
        +float cost
    }
    class QueryResult {
        +str origin
        +str destination
        +QueryStatus status
        +list~str~ path
        +list~RouteLeg~ legs
        +float total_cost
        +UnitType unit
        +str method
        +float prep_time_ms
        +float query_time_ms
        +int operations
        +int aux_memory_bytes
        +bool is_valid
        +str message
    }
    class ShortestPathSolver {
        <<abstract>>
        +float prep_time_ms
        +int prep_operations
        +int prep_memory_bytes
        +prepare(graph: TransportGraph)
        +query(origin: str, destination: str) QueryResult
        +query_from_origin(origin: str) dict
        +query_all_pairs() dict
    }
    class BinaryMinHeap {
        +int operations
        +push(priority: float, item: Any)
        +pop() tuple
    }
    class DijkstraSolver {
        +bool use_cache
        +int cache_hits
    }
    class FloydWarshallSolver {
        +list~list~float~~ dist
        +list~list~int~~ next_node
        +list~int~ negative_nodes
    }

    Network *-- Node
    Network *-- Edge
    Network --> UnitType
    TransportGraph ..> Network : from_network()
    QueryResult *-- RouteLeg
    QueryResult --> QueryStatus
    QueryResult --> UnitType
    ShortestPathSolver <|-- DijkstraSolver
    ShortestPathSolver <|-- FloydWarshallSolver
    DijkstraSolver ..> BinaryMinHeap : usa
    ShortestPathSolver ..> TransportGraph : consulta
    ShortestPathSolver ..> QueryResult : produce y audita
```

**Decisiones clave de implementación:**
1. **Inmutabilidad de entidades base (`@dataclass(frozen=True)`):** `Node`, `Edge` y `RouteLeg` son inmutables, evitando efectos secundarios al compartir referencias entre `Network`, `TransportGraph.raw_edges` y `QueryResult`.
2. **Montículo binario con desempate monótono (`BinaryMinHeap`):** Cada entrada en `self._data` es una terna `(priority, counter, item)` donde `counter` se incrementa en cada `push`. Esto garantiza que `_less(i, j)` compare únicamente flotantes y enteros `(a[0], a[1]) < (b[0], b[1])`, logrando estabilidad FIFO determinista y registrando cada comparación e intercambio en `heap.operations`.
3. **Eliminación perezosa (*lazy deletion*) en Dijkstra:** En lugar de implementar `decrease_key` con un diccionario auxiliar de posiciones en el heap (lo que encarece cada intercambio en `_swap`), se inserta el par actualizado `(nd, v)` en el montículo y, al hacer `pop()`, se descartan en $O(1)$ las entradas obsoletas mediante el conjunto `done: set[str]` (`if u in done: continue`). Dado que $|E| \le |V|(|V|-1)$, el tamaño del montículo nunca excede $|E|$ y $\log |E| \le 2 \log |V|$.
4. **Detección parcial exacta con máscaras de bits en Floyd-Warshall:** En Python los enteros (`int`) tienen precisión arbitraria. Al finalizar el triple bucle de Floyd-Warshall, se identifican todos los índices $k$ con $D[k][k] < -10^{-12}$ (`NEG_CYCLE_EPS`, para evitar falsos ciclos negativos por ruido de redondeo cercano a cero) y se asigna el bit `1 << b` al $b$-ésimo nodo negativo. Para cada nodo $x \in V$:
   - `_reach_neg[x]` acumula el OR bit a bit de los nodos negativos $k$ tales que $D[x][k] < \infty$.
   - `_from_neg[x]` acumula el OR bit a bit de los nodos negativos $k$ tales que $D[k][x] < \infty$.
   Así, durante cualquier consulta $(i, j)$, saber si existe **algún** ciclo negativo intermedio entre $i$ y $j$ se reduce a una única instrucción bitwise en tiempo $O(1)$: `(self._reach_neg[i] & self._from_neg[j]) != 0`.

---

### 3.2 Pseudocódigo propio de los algoritmos implementados

#### Algoritmo 1: `TransportGraph.from_network` (Construcción y simplificación del grafo)
```text
ALGORITMO ConstruirGrafoTransporte(network)
ENTRADA: network(name, unit, directed, nodes, edges) ya validada
SALIDA:  grafo G con raw_edges, adjacency simplificada, self_loops y negative_self_loop_nodes

1. Inicializar G.directed <- network.directed, G.unit <- network.unit
2. Inicializar G.raw_edges <- [], G.adjacency <- {}, G.self_loops <- [], G.negative_self_loop_nodes <- conjunto vacío
3. Inicializar G.expanded_edge_count <- 0, G.duplicates_simplified <- 0
4. PARA CADA node EN network.nodes HACER
5.     G._nodes[node.id] <- node
6.     G.adjacency[node.id] <- diccionario vacío {}
7. PARA CADA edge(u, v, w, bidir) EN network.edges HACER
8.     Agregar edge a G.raw_edges
9.     InsertarAristaDirigida(G, u, v, float(w))
10.    SI (bidir O NO G.directed) Y (u != v) ENTONCES
11.        InsertarAristaDirigida(G, v, u, float(w))
12. DEVOLVER G

PROCEDIMIENTO InsertarAristaDirigida(G, u, v, w)
1. G.expanded_edge_count <- G.expanded_edge_count + 1
2. SI u == v ENTONCES
3.     Agregar (u, w) a G.self_loops
4.     SI w < 0 ENTONCES agregar u a G.negative_self_loop_nodes
5.     RETORNAR
6. SI v NO ESTÁ EN G.adjacency[u] ENTONCES
7.     G.adjacency[u][v] <- w
8. SI NO ENTONCES
9.     G.duplicates_simplified <- G.duplicates_simplified + 1
10.    SI w < G.adjacency[u][v] ENTONCES G.adjacency[u][v] <- w
```

#### Algoritmo 2: `DijkstraSolver` con `BinaryMinHeap` y caché por origen
```text
ALGORITMO DijkstraPrepare(G)
1. Limpiar caché _cache <- {}, cache_hits <- 0
2. _negative <- G.has_negative_weights   // True si negative_self_loop_nodes != vacío o existe w < 0 en adjacency
3. _ops <- |E(G)| + |G.negative_self_loop_nodes|

ALGORITMO DijkstraQuery(G, origin, destination, use_cache)
1. Verificar que origin y destination existan en G (si no, lanzar GraphError)
2. SI _negative ES VERDADERO ENTONCES
3.     DEVOLVER QueryResult(origin, destination, status=ENFOQUE_INCOMPATIBLE, path=None, cost=None, is_valid=False)
4. SI use_cache Y origin ESTÁ EN _cache ENTONCES
5.     cache_hits <- cache_hits + 1
6.     (dist, pred) <- _cache[origin]
7.     DEVOLVER ConstruirYAuditarResultado(G, origin, destination, dist, pred, ops=1)
8. target <- NULO SI use_cache SI NO destination
9. dist <- {origin: 0.0}, pred <- {}, done <- conjunto vacío
10. heap <- nuevo BinaryMinHeap()
11. heap.push(0.0, origin); ops <- 1
12. MIENTRAS NO heap.is_empty() HACER
13.     (d, u) <- heap.pop(); ops <- ops + 1
14.     SI u ESTÁ EN done ENTONCES CONTINUAR
15.     Agregar u a done
16.     SI u == target ENTONCES ROMPER BUCLE
17.     PARA CADA (v, w) EN G.adjacency[u] HACER
18.         ops <- ops + 1
19.         nd <- d + w
20.         SI nd < dist.get(v, +INF) ENTONCES
21.             dist[v] <- nd
22.             pred[v] <- u
23.             heap.push(nd, v); ops <- ops + 1
24. ops_totales <- ops + heap.operations
25. SI use_cache ENTONCES _cache[origin] <- (dist, pred)
26. DEVOLVER ConstruirYAuditarResultado(G, origin, destination, dist, pred, ops_totales)
```

#### Algoritmo 3: `FloydWarshallSolver` con detección parcial exacta de ciclos negativos
```text
ALGORITMO FloydWarshallPrepare(G)
1. ids <- G.node_ids; n <- |ids|; index <- {ids[i]: i para i en 0..n-1}
2. Crear matriz dist[0..n-1][0..n-1] inicializada en +INF
3. Crear matriz next_node[0..n-1][0..n-1] inicializada en -1
4. PARA i <- 0 HASTA n - 1 HACER
5.     dist[i][i] <- 0.0; next_node[i][i] <- i
6. PARA CADA (u, v, w) EN G.edges() HACER
7.     i <- index[u]; j <- index[v]
8.     SI w < dist[i][j] ENTONCES dist[i][j] <- w; next_node[i][j] <- j
9. PARA CADA (u, w) EN G.self_loops HACER
10.    i <- index[u]
11.    SI w < dist[i][i] ENTONCES dist[i][i] <- w    // Lazo negativo inicializa diagonal < 0
12. ops <- n * n + |E(G)|
13. PARA k <- 0 HASTA n - 1 HACER
14.    PARA i <- 0 HASTA n - 1 HACER
15.        SI dist[i][k] == +INF ENTONCES
16.            ops <- ops + n; CONTINUAR
17.        PARA j <- 0 HASTA n - 1 HACER
18.            ops <- ops + 1
19.            SI dist[k][j] == +INF ENTONCES CONTINUAR
20.            nd <- dist[i][k] + dist[k][j]
21.            SI nd < dist[i][j] ENTONCES
22.                dist[i][j] <- nd
23.                next_node[i][j] <- next_node[i][k]
24. negative_nodes <- [k para k en 0..n-1 si dist[k][k] < -1e-12]
25. Inicializar _reach_neg[0..n-1] <- 0, _from_neg[0..n-1] <- 0
26. PARA CADA posición b, nodo k EN enumerate(negative_nodes) HACER
27.    bit <- (1 << b)
28.    PARA x <- 0 HASTA n - 1 HACER
29.        SI dist[x][k] < +INF ENTONCES _reach_neg[x] <- _reach_neg[x] BIT_OR bit
30.        SI dist[k][x] < +INF ENTONCES _from_neg[x]  <- _from_neg[x]  BIT_OR bit

ALGORITMO FloydWarshallQuery(G, origin, destination)
1. Verificar que origin y destination existan en G
2. i <- index[origin]; j <- index[destination]
3. SI (_reach_neg[i] BIT_AND _from_neg[j]) != 0 ENTONCES
4.     DEVOLVER QueryResult(origin, destination, status=COSTO_NO_ACOTADO, path=None, cost=None, is_valid=False)
5. SI dist[i][j] == +INF ENTONCES
6.     DEVOLVER QueryResult(origin, destination, status=INALCANZABLE, path=None, cost=None, is_valid=False)
7. path_indices <- [i]
8. MIENTRAS path_indices[-1] != j HACER
9.     step <- next_node[path_indices[-1]][j]
10.    Agregar step a path_indices
11. path <- [ids[x] para x en path_indices]
12. res <- construir QueryResult(origin, destination, status=OPTIMA_FINITA, path=path, cost=dist[i][j])
13. AuditarRuta(G, res)    // verify_route fija res.is_valid
14. DEVOLVER res
```

---

### 3.3 Argumento formal de corrección e invariantes

#### A) Invariante y corrección de `DijkstraSolver`
- **Precondición garantizada:** Durante `_prepare(G)`, se evalúa `G.has_negative_weights`. Si existe cualquier arista con $w(u, v) < 0$ o cualquier lazo negativo $w(u, u) < 0$, `_negative` queda en `True` y toda consulta retorna inmediatamente `ENFOQUE_INCOMPATIBLE`. Por tanto, el bucle principal de `_run` solo se ejecuta cuando $\forall (u, v) \in E, \, w(u, v) \ge 0$.
- **Invariante de bucle:** Al inicio de cada iteración del bucle `while not heap.is_empty()`, sea $S = \text{done}$ el conjunto de vértices ya extraídos y cerrados. Se cumple que:
  1. Para todo $u \in S$, `dist[u]` $= \delta(s, u)$ (la distancia tentativa almacenada es exactamente el costo mínimo real desde el origen $s$).
  2. Para todo $v \notin S$ con `v in dist`, `dist[v]` es el costo del camino más corto desde $s$ hasta $v$ restringido a usar únicamente vértices intermedios pertenecientes a $S$, y `pred[v]` apunta al penúltimo vértice de dicho camino.
- **Mantenimiento y terminación:** Al extraer $u \notin S$ que minimiza $d = \text{dist}[u]$ en `BinaryMinHeap`, supongamos por contradicción que existiera un camino más corto $P$ de $s$ a $u$ con $W(P) < d$. Como $s \in S$ y $u \notin S$, $P$ debe salir de $S$ por primera vez a través de alguna arista $(x, y)$ con $x \in S$ y $y \notin S$. Dado que $x$ ya fue cerrado y sus aristas fueron relajadas, $\text{dist}[y] \le \delta(s, x) + w(x, y)$. Como todos los pesos son no negativos ($w \ge 0$), el subcamino de $y$ a $u$ tiene peso $\ge 0$, por lo que $W(P) \ge \text{dist}[y] \ge \text{dist}[u] = d$, contradicción. Como cada vértice se añade a `done` a lo sumo una vez y cada arista se relaja a lo sumo una vez, el bucle termina tras a lo sumo $|E| + 1$ extracciones.

#### B) Invariante y corrección de `FloydWarshallSolver` (incluyendo detección parcial de ciclos negativos)
- **Invariante de programación dinámica:** Sea $D^{(k)}[i][j]$ el valor de `dist[i][j]` al terminar la iteración externa $k \in \{0, \dots, n-1\}$. Por inducción sobre $k$, si ningún camino de $i$ a $j$ con vértices intermedios en $\{0, \dots, k\}$ contiene un ciclo negativo, entonces $D^{(k)}[i][j]$ es el costo mínimo de un camino dirigido de $i$ a $j$ cuyos vértices intermedios pertenecen a $\{0, \dots, k\}$, y `next_node[i][j]` almacena el primer sucesor de $i$ en dicho camino.
- **Lema de detección parcial exacta de `COSTO_NO_ACOTADO`:** Un par $(i, j)$ tiene costo no acotado ($\delta(i, j) = -\infty$) si y solo si `(_reach_neg[i] & _from_neg[j]) != 0`.
  - *Demostración ($\Leftarrow$):* Si el AND bit a bit es distinto de cero, existe al menos un bit $b$ activo en común, correspondiente a un vértice $k$ con $D^{(n-1)}[k][k] < -10^{-12} < 0$ (es decir, $k$ pertenece a un ciclo dirigido $C_k$ de costo negativo), tal que $D^{(n-1)}[i][k] < \infty$ (existe camino $i \leadsto k$) y $D^{(n-1)}[k][j] < \infty$ (existe camino $k \leadsto j$). Concatenando $i \leadsto k$, $r$ vueltas al ciclo $C_k$ y $k \leadsto j$, el costo tiende a $-\infty$ cuando $r \to \infty$.
  - *Demostración ($\Rightarrow$):* Si existe una caminata de $i$ a $j$ que pasa por un ciclo simple negativo $C$, sea $k \in C$ el vértice de mayor índice dentro del ciclo $C$. Todos los demás vértices de $C$ tienen índice $< k$, por lo que al llegar a la etapa $k-1$, tanto el camino de $k$ a $k$ alrededor de $C$ como la alcanzabilidad entre los nodos del ciclo ya han sido relajados, produciendo $D[k][k] \le W(C) < 0$ (o bien algún otro vértice $k' \in C$ ya satisfizo $D[k'][k'] < 0$). Como $i$ alcanza al ciclo y el ciclo alcanza a $j$, ese nodo negativo tiene su bit encendido tanto en `_reach_neg[i]` como en `_from_neg[j]`.
  - *Protección de regiones independientes:* Si `(_reach_neg[i] & _from_neg[j]) == 0`, ningún camino de $i$ a $j$ puede tocar un vértice con ciclo negativo; por tanto, las relajaciones hacia $(i, j)$ solo involucraron caminos acíclicos óptimos y $D^{(n-1)}[i][j] = \delta(i, j)$ es exacto.

#### C) Auditoría independiente (`verify_route`)
Para eliminar cualquier posibilidad de inconsistencia entre `total_cost`, `path` y `legs`, la función `verify_route(graph, result)` verifica en $O(|P|)$:
1. `result.path[0] == result.origin` y `result.path[-1] == result.destination`.
2. Para cada tramo consecutivo $(u, v)$ en `zip(path, path[1:])`, `graph.weight(u, v)` no es `None` (la arista dirigida existe realmente en el grafo simplificado).
3. $\left| \sum_{(u,v) \in P} \text{graph.weight}(u, v) - \text{result.total\_cost} \right| \le 10^{-9}$.
En las **1,500 corridas crudas del benchmark** y en las **101 pruebas de `pytest`** (incluyendo $60 \times 2 = 120$ grafos aleatorios en `test_dijkstra_equals_floyd_warshall`), `n_invalid_routes = 0` en el 100 % de los casos.

---

### 3.4 Resumen de complejidad teórica (Tiempo y Memoria Auxiliar)

| Operación / Escenario | `DijkstraSolver` (con `BinaryMinHeap` y `use_cache=True`) | `FloydWarshallSolver` (matrices $n \times n$ y máscaras de bits) |
|---|---|---|
| **Preparación (`prepare`) — Tiempo** | $\Theta(|E|)$ (inspección de pesos negativos y lazos) | $\Theta(|V|^3)$ (triple bucle + indexación de máscaras en $O(|V| \cdot |V_{\text{neg}}|)$) |
| **Preparación (`prepare`) — Memoria** | $\Theta(1)$ auxiliar | $\Theta(|V|^2)$ para `dist` y `next_node` + $\Theta(|V|)$ para vectores e índices |
| **1 consulta $(s, t)$ (1er acceso a $s$) — Tiempo** | $O((|V| + |E|) \log |V|)$ (calcula y cachea árbol desde $s$) | $O(L)$ donde $L \le |V|$ es el número de tramos de la ruta ($O(1)$ si es `INALCANZABLE` o `COSTO_NO_ACOTADO`) |
| **1 consulta $(s, t)$ (con $s$ ya en caché) — Tiempo** | $O(L)$ para reconstruir el camino desde `pred` | $O(L)$ para reconstruir el camino desde `next_node` |
| **1 origen $\to$ todos ($s \to V$) — Tiempo** | $O((|V| + |E|) \log |V| + |V| \cdot \bar{L})$ | $O(|V| \cdot \bar{L})$ (tras haber pagado $\Theta(|V|^3)$ en `prepare`) |
| **$q$ consultas aleatorias ($s_r, t_r$) — Tiempo total** | $O(\min(q, |V|) \cdot (|V| + |E|) \log |V| + q \cdot \bar{L})$ | $\Theta(|V|^3) + O(q \cdot \bar{L})$ |
| **Todos los pares ($V \times V$) — Tiempo total** | $O(|V|(|V| + |E|) \log |V| + |V|^2 \bar{L})$ | $\Theta(|V|^3)$ (domina sobre la reconstrucción $O(|V|^2 \bar{L})$) |
| **Memoria auxiliar pico acumulada** | $O(k_{\text{orig}} \cdot |V|)$ donde $k_{\text{orig}} \le \min(q, |V|)$ es el número de orígenes distintos consultados ($\Theta(|V|^2)$ si $k_{\text{orig}} = |V|$) | $\Theta(|V|^2)$ constante desde `prepare`, independiente de $q$ |

---

## 4. Diseño Experimental y Análisis Crítico de Resultados

### 4.1 Preguntas experimentales y expectativas razonadas previas (Hipótesis)

Antes de ejecutar el benchmark (`experiments/benchmark.py`), se formularon tres preguntas experimentales con expectativas cuantitativas deducidas de la teoría:

1. **Pregunta Experimental 1 (Escalabilidad con $|V|$ y sensibilidad a la densidad $|E|$ en todos los pares — Bloque 1):**  
   *¿Cómo escalan el tiempo del núcleo (`core_time_ms`) y el conteo de operaciones (`operations`) de Dijkstra y Floyd-Warshall al resolver todos los pares ($V \times V$) cuando $|V|$ crece de $20 \to 50 \to 100$ bajo densidad baja ($|E| = 3|V|$) frente a densidad alta ($|E| = 0.4 |V|(|V|-1)$)?*  
   - **Expectativa razonada previa:** Al pasar de densidad baja a alta en un mismo $|V|$, el número de aristas crece por un factor de $\frac{0.4(|V|-1)}{3}$ ($2.53\times$ en $|V|=20$, $6.53\times$ en $|V|=50$ y $13.2\times$ en $|V|=100$). Esperamos que en **Floyd-Warshall** el número de operaciones permanezca casi constante en $\approx |V|^3 + |V|^2$ ($\approx 1.06 \times 10^6$ para $|V|=100$) sin importar la densidad, mientras que en **Dijkstra** las operaciones y el tiempo crezcan fuertemente en densidad alta, haciendo que Floyd-Warshall supere ampliamente a Dijkstra en redes densas de $|V|=50$ y $|V|=100$.

2. **Pregunta Experimental 2 (Punto de cruce por amortización en consultas repetidas — Bloque 2):**  
   *En una red fija de $|V| = 50$ nodos, ¿cuántas consultas aleatorias $q$ se requieren para que el tiempo acumulado (`prepare` + $q$ consultas) de Floyd-Warshall sea menor que el de Dijkstra con caché por origen, y cómo desplaza la densidad ese punto de cruce?*  
   - **Expectativa razonada previa:** En $|V| = 50$, una corrida de `prepare` de Floyd-Warshall realiza $\approx 50^3 = 125,000$ iteraciones del bucle interno ($\sim 3\text{–}7\text{ ms}$), mientras que una corrida de Dijkstra desde un origen no cacheado toma $\sim 0.15\text{–}0.50\text{ ms}$. Por el problema del coleccionista de cupones, al muestrear pares aleatorios $(u, v)$ sobre $50$ nodos, las primeras $20\text{–}40$ consultas tocan una alta proporción de orígenes distintos (disparando nuevas corridas de Dijkstra), y a partir de $q > 100$ casi todos los 50 orígenes ya están en caché. Por tanto, esperamos que el cruce ocurra **antes de $q = 50$ consultas**, y que en **densidad alta** el cruce ocurra a un número de consultas $q$ **aproximadamente la mitad** que en densidad baja, debido al mayor costo por corrida de Dijkstra cuando $|E| = 980$ frente a $|E| = 150$.

3. **Pregunta Experimental 3 (Memoria auxiliar real en Python y manejo de pesos/ciclos negativos — Bloques 1, 3 y 4):**  
   *¿Cuál es la sobrecarga real de memoria auxiliar (`tracemalloc`) de la caché de diccionarios de Dijkstra frente a las matrices planas de Floyd-Warshall al escalar $|V|$, y cómo se comportan ambos métodos en redes con pesos negativos con y sin ciclos negativos?*  
   - **Expectativa razonada previa:** Aunque ambos son $\Theta(|V|^2)$ al consultar todos los pares, esperamos que almacenar $|V|$ tuplas de diccionarios `(dist, pred)` en `DijkstraSolver` consuma aproximadamente el doble de kilobytes en CPython que las dos matrices $n \times n$ de listas en `FloydWarshallSolver`, pero que para pocas consultas ($q \ll |V|$) Dijkstra consuma hasta un orden de magnitud menos memoria. En los bloques 3 y 4, esperamos $100\%$ de acuerdo (`outcome_correct = True`) con el oráculo independiente de Bellman-Ford.

---

### 4.2 Protocolo de medición y controles de validez (`results/experiment_metadata.json`)

El protocolo ejecutado en `experiments/benchmark.py` cumple estrictamente las siguientes reglas:
- **Volumen y cobertura:** **42 instancias** guardadas en `data/instances_exp/` ($18$ no negativas: $|V| \in \{20, 50, 100\} \times \{\text{baja}, \text{alta}\} \times 3\text{ semillas } \{42, 137, 2026\}$; $18$ negativas pequeñas: $|V| \in \{8, 12, 15\} \times \{\text{sinciclo}, \text{ciclo}\} \times 3\text{ semillas}$; y $6$ instancias manuales deterministas), evaluadas en **250 configuraciones** con **1 corrida de calentamiento (`is_warmup=True`) + 5 repeticiones medidas**, generando **1,500 filas crudas** en `results/raw_measurements.csv` y **322 filas resumen** en `results/summary_measurements.csv` ($250$ por instancia + $72$ agregadas en `todas_las_semillas` sobre $15$ repeticiones por familia).
- **Aislamiento del núcleo y reloj de alta resolución:** Se utiliza `time.perf_counter_ns` (resolución verificada $10^{-7}\text{ s}$). Antes de cada repetición se invoca `gc.collect()` y se deshabilita el recolector de basura (`gc.disable()`) durante el núcleo (`prepare` + consultas + contadores, sin retener objetos `QueryResult` en listas). La lectura de disco se cronometra por separado (`load_time_ms`).
- **Lotes automáticos sub-milisegundo:** Si el calentamiento dura $< 1.0\text{ ms}$, el trabajador calcula automáticamente `batch_size = min(100000, max(2, ceil(20.0 / core_ms)))` y divide el tiempo total del lote entre `batch_size`.
- **Desacoplamiento entre tiempo y memoria (`tracemalloc`):** Durante las 5 repeticiones cronometradas se reemplaza `algorithms._measure` por `_timing_only_measure` para evitar la sobrecarga de `tracemalloc` sobre el tiempo de CPU. Al terminar las 5 repeticiones, se realiza una ejecución dedicada del núcleo con `tracemalloc` activo para registrar el pico exacto de memoria auxiliar (`peak - base`).
- **Aislamiento en subprocesos y timeout:** Cada configuración corre en un proceso hijo (`multiprocessing` con contexto `spawn`) sujeto a un límite estricto de `30.0 s` por ejecución. El experimento completó las 250 configuraciones en **$130.77\text{ s}$** de tiempo de reloj con **`num_timeouts = 0`**, **`num_errors = 0`** y **`outcome_correct = True` en el 100 % de las configuraciones**.

---

### 4.3 Tablas resumen de resultados reales medidos (`results/summary_measurements.csv`)

#### Tabla 1: Bloque 1 (`tamano_conectividad`) — Todos los pares ($V \times V$), agregación `todas_las_semillas` ($n_{\text{reps}} = 15$ por fila: 3 semillas $\times$ 5 repeticiones)

| Familia de instancia | $|V|$ | $|E|$ | Densidad | Consultas ($|V|^2$) | Método | Mediana Núcleo (ms) | Rango Núcleo [Mín – Máx] (ms) | Mediana Prep. (ms) | Mediana Consulta (ms) | Mediana Operaciones | Rango Operaciones [Mín – Máx] | Mediana Memoria Aux. (KB) | Estado / Exactitud |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| `nonneg_n20_baja` | 20 | 60 | 0.1579 (`baja`) | 400 | **Dijkstra** | **2.9920** | [2.2652 – 7.0468] | 0.0135 | 2.9779 | 4,600 | [4,580 – 4,900] | 48.44 | `OPTIMA_FINITA` / `True` |
| `nonneg_n20_baja` | 20 | 60 | 0.1579 (`baja`) | 400 | **Floyd-Warshall** | **2.4468** | [1.9442 – 3.5611] | 0.3611 | 2.0857 | 9,955 | [9,955 – 9,967] | **37.89** | `OPTIMA_FINITA` / `True` |
| `nonneg_n20_alta` | 20 | 152 | 0.4000 (`alta`) | 400 | **Dijkstra** | **3.7728** | [3.0326 – 5.2073] | 0.0159 | 3.7560 | 11,632 | [11,452 – 12,012] | 49.45 | `OPTIMA_FINITA` / `True` |
| `nonneg_n20_alta` | 20 | 152 | 0.4000 (`alta`) | 400 | **Floyd-Warshall** | **2.5287** | [2.2731 – 2.9248] | 0.5289 | 1.9731 | 9,958 | [9,932 – 9,986] | **36.81** | `OPTIMA_FINITA` / `True` |
| `nonneg_n50_baja` | 50 | 150 | 0.0612 (`baja`) | 2,500 | **Dijkstra** | **23.7451** | [20.4853 – 30.2491] | 0.0217 | 23.7201 | 42,050 | [39,900 – 43,550] | 266.72 | `OPTIMA_FINITA` / `True` |
| `nonneg_n50_baja` | 50 | 150 | 0.0612 (`baja`) | 2,500 | **Floyd-Warshall** | **20.3144** | [19.2557 – 24.8293] | 3.9619 | 16.3311 | 140,699 | [140,233 – 140,983] | **157.69** | `OPTIMA_FINITA` / `True` |
| `nonneg_n50_alta` | 50 | 980 | 0.4000 (`alta`) | 2,500 | **Dijkstra** | **38.9898** | [36.3715 – 45.4551] | 0.0533 | 38.9376 | 163,580 | [161,580 – 167,430] | 268.39 | `OPTIMA_FINITA` / `True` |
| `nonneg_n50_alta` | 50 | 980 | 0.4000 (`alta`) | 2,500 | **Floyd-Warshall** | **24.7518** | [21.5042 – 34.4783] | 8.0208 | 16.7393 | 139,103 | [138,868 – 139,914] | **148.00** | `OPTIMA_FINITA` / `True` |
| `nonneg_n100_baja` | 100 | 300 | 0.0303 (`baja`) | 10,000 | **Dijkstra** | **109.1627** | [96.3989 – 129.3476] | 0.0322 | 109.1317 | 197,300 | [196,000 – 203,500] | 1,000.04 | `OPTIMA_FINITA` / `True` |
| `nonneg_n100_baja` | 100 | 300 | 0.0303 (`baja`) | 10,000 | **Floyd-Warshall** | **108.1459** | [98.2474 – 124.9786] | 29.7887 | 77.8270 | 1,071,436 | [1,069,457 – 1,071,667] | **519.87** | `OPTIMA_FINITA` / `True` |
| `nonneg_n100_alta` | 100 | 3,960 | 0.4000 (`alta`) | 10,000 | **Dijkstra** | **231.0763** | [218.4650 – 249.6846] | 0.1751 | 230.9062 | 1,082,360 | [1,075,460 – 1,090,560] | 998.05 | `OPTIMA_FINITA` / `True` |
| `nonneg_n100_alta` | 100 | 3,960 | 0.4000 (`alta`) | 10,000 | **Floyd-Warshall** | **132.3405** | [121.3102 – 162.6090] | 65.3312 | 68.0686 | 1,060,976 | [1,060,802 – 1,061,535] | **487.30** | `OPTIMA_FINITA` / `True` |

---

#### Tabla 2: Bloque 2 (`consultas_repetidas`) — Tiempo acumulado y memoria en $|V| = 50$, agregación `todas_las_semillas` ($n_{\text{reps}} = 15$)

| Escenario | Núm. consultas ($q$) | Densidad Baja ($|E|=150$): Dijkstra Mediana (ms) / Ops / Mem (KB) | Densidad Baja ($|E|=150$): Floyd-Warshall Mediana (ms) / Ops / Mem (KB) | Método más rápido (Baja) | Densidad Alta ($|E|=980$): Dijkstra Mediana (ms) / Ops / Mem (KB) | Densidad Alta ($|E|=980$): Floyd-Warshall Mediana (ms) / Ops / Mem (KB) | Método más rápido (Alta) |
|---|---:|---:|---:|---|---:|---:|---|
| `una_consulta` | 1 | **0.1628 ms** / 1,013 / 10.90 KB | 4.3007 ms / 127,653 / 106.41 KB | **Dijkstra ($26.4\times$)** | **0.4972 ms** / 4,156 / 17.28 KB | 7.5326 ms / 128,484 / 103.98 KB | **Dijkstra ($15.1\times$)** |
| `k_aleatorias_2` | 2 | **0.3279 ms** / 1,952 / 15.84 KB | 3.4640 ms / 127,661 / 106.51 KB | **Dijkstra ($10.6\times$)** | **1.0061 ms** / 7,535 / 22.55 KB | 7.0142 ms / 128,487 / 103.85 KB | **Dijkstra ($7.0\times$)** |
| `k_aleatorias_5` | 5 | **0.7958 ms** / 4,082 / 28.55 KB | 3.3766 ms / 127,682 / 106.73 KB | **Dijkstra ($4.2\times$)** | **2.1656 ms** / 17,736 / 36.43 KB | 7.1403 ms / 128,500 / 103.88 KB | **Dijkstra ($3.3\times$)** |
| `k_aleatorias_10` | 10 | **1.5845 ms** / 8,204 / 50.63 KB | 3.6749 ms / 127,707 / 106.95 KB | **Dijkstra ($2.3\times$)** | **4.2664 ms** / 33,753 / 57.42 KB | 7.2006 ms / 128,524 / 104.01 KB | **Dijkstra ($1.7\times$)** |
| `k_aleatorias_20` | 20 | **2.3882 ms** / 14,297 / 77.07 KB | 3.3960 ms / 127,756 / 106.73 KB | **Dijkstra ($1.4\times$)** | 7.8533 ms / 53,502 / 84.34 KB | **6.5219 ms** / 128,566 / 104.02 KB | **Floyd-W. ($1.2\times$)** |
| `k_aleatorias_50` | 50 | 4.8162 ms / 28,630 / 150.52 KB | **3.6445 ms** / 127,924 / 106.95 KB | **Floyd-W. ($1.3\times$)** | 15.0480 ms / 107,868 / 157.41 KB | **7.2980 ms** / 128,689 / 104.10 KB | **Floyd-W. ($2.1\times$)** |
| `k_aleatorias_100` | 100 | 7.1428 ms / 37,727 / 193.43 KB | **4.1518 ms** / 128,185 / 106.95 KB | **Floyd-W. ($1.7\times$)** | 20.6750 ms / 144,592 / 200.71 KB | **7.7323 ms** / 128,910 / 104.20 KB | **Floyd-W. ($2.7\times$)** |
| `k_aleatorias_200` | 200 | 8.3996 ms / 43,307 / 224.26 KB | **5.4866 ms** / 128,759 / 107.20 KB | **Floyd-W. ($1.5\times$)** | 23.4981 ms / 164,817 / 231.73 KB | **8.1014 ms** / 129,360 / 104.41 KB | **Floyd-W. ($2.9\times$)** |
| `k_aleatorias_500` | 500 | 12.2622 ms / 43,607 / 224.39 KB | **6.9926 ms** / 130,239 / 107.23 KB | **Floyd-W. ($1.8\times$)** | 26.8764 ms / 165,117 / 231.48 KB | **9.8879 ms** / 130,635 / 104.45 KB | **Floyd-W. ($2.7\times$)** |
| `k_aleatorias_1000` | 1,000 | 15.1823 ms / 44,107 / 224.36 KB | **10.1678 ms** / 133,008 / 107.23 KB | **Floyd-W. ($1.5\times$)** | 29.5972 ms / 165,617 / 231.79 KB | **13.3472 ms** / 132,823 / 104.45 KB | **Floyd-W. ($2.2\times$)** |
| `todos_los_pares` | 2,500 | 20.6488 ms / 42,050 / 266.72 KB | **18.3515 ms** / 140,699 / 157.69 KB | **Floyd-W. ($1.1\times$)** | 35.7472 ms / 163,580 / 268.39 KB | **21.9233 ms** / 139,103 / 148.00 KB | **Floyd-W. ($1.6\times$)** |
| **`un_origen_todos`** | **50 (1 origen)** | **0.4270 ms** / 950 / 53.13 KB | 3.6284 ms / 127,917 / 148.20 KB | **Dijkstra ($8.5\times$)** | **0.7006 ms** / 4,030 / 52.47 KB | 6.9868 ms / 128,699 / 140.17 KB | **Dijkstra ($10.0\times$)** |

---

#### Tabla 3: Bloques 3 (`costos_negativos`, agregación `todas_las_semillas`, $n_{\text{reps}} = 15$) y 4 (`casos_especiales`, instancias manuales, $n_{\text{reps}} = 5$)

| Bloque | Instancia / Familia | $|V|$ | $|E|$ | Escenario ($q$) | Método | Estado devuelto (`status`) | `is_valid` | `outcome_correct` (vs Bellman-Ford) | Mediana Núcleo (ms) | Mediana Operaciones | Mediana Memoria Aux. (KB) |
|---|---|---:|---:|---|---|---|---:|---:|---:|---:|---:|
| **Bloque 3** | `neg_n8_sinciclo` | 8 | 24 | `todos_los_pares` (64) | Dijkstra | `ENFOQUE_INCOMPATIBLE` | `False` | `True` | 0.0867 | 24 | 5.15 |
| **Bloque 3** | `neg_n8_sinciclo` | 8 | 24 | `todos_los_pares` (64) | Floyd-Warshall | `OPTIMA_FINITA` | `True` | `True` | 0.3052 | 768 | 12.81 |
| **Bloque 3** | `neg_n8_ciclo` | 8 | 26 | `todos_los_pares` (64) | Dijkstra | `ENFOQUE_INCOMPATIBLE` | `False` | `True` | 0.0898 | 25 | 5.15 |
| **Bloque 3** | `neg_n8_ciclo` | 8 | 26 | `todos_los_pares` (64) | Floyd-Warshall | `COSTO_NO_ACOTADO` | `True` | `True` | 0.1544 | 665 | 10.38 |
| **Bloque 3** | `neg_n12_sinciclo` | 12 | 36 | `todos_los_pares` (144) | Dijkstra | `ENFOQUE_INCOMPATIBLE` | `False` | `True` | 0.1855 | 36 | 6.59 |
| **Bloque 3** | `neg_n12_sinciclo` | 12 | 36 | `todos_los_pares` (144) | Floyd-Warshall | `OPTIMA_FINITA` | `True` | `True` | 0.7142 | 2,327 | 19.73 |
| **Bloque 3** | `neg_n12_ciclo` | 12 | 39 | `todos_los_pares` (144) | Dijkstra | `ENFOQUE_INCOMPATIBLE` | `False` | `True` | 0.1891 | 39 | 6.59 |
| **Bloque 3** | `neg_n12_ciclo` | 12 | 39 | `todos_los_pares` (144) | Floyd-Warshall | `COSTO_NO_ACOTADO` | `True` | `True` | 0.3407 | 2,055 | 15.65 |
| **Bloque 3** | `neg_n15_sinciclo` | 15 | 45 | `todos_los_pares` (225) | Dijkstra | `ENFOQUE_INCOMPATIBLE` | `False` | `True` | 0.2939 | 45 | 7.54 |
| **Bloque 3** | `neg_n15_sinciclo` | 15 | 45 | `todos_los_pares` (225) | Floyd-Warshall | `OPTIMA_FINITA` | `True` | `True` | 1.1474 | 4,369 | 25.57 |
| **Bloque 3** | `neg_n15_ciclo` | 15 | 48 | `todos_los_pares` (225) | Dijkstra | `ENFOQUE_INCOMPATIBLE` | `False` | `True` | 0.2880 | 48 | 7.54 |
| **Bloque 3** | `neg_n15_ciclo` | 15 | 48 | `todos_los_pares` (225) | Floyd-Warshall | `COSTO_NO_ACOTADO` | `True` | `True` | 0.5820 | 3,874 | 20.95 |
| **Bloque 4** | `manual_red_ejemplo_dirigida` | 5 | 5 | `ruta_normal` (`A->D`) | Dijkstra / Floyd-W. | `OPTIMA_FINITA` | `True` | `True` | 0.0160 / 0.0192 | 31 / 159 | 3.83 / 5.30 |
| **Bloque 4** | `manual_red_ejemplo_dirigida` | 5 | 5 | `desconexion` (`A->Z`) | Dijkstra / Floyd-W. | `INALCANZABLE` | `True` | `True` | 0.0118 / 0.0141 | 31 / 156 | 3.11 / 4.65 |
| **Bloque 4** | `manual_red_ejemplo_dirigida` | 5 | 5 | `origen_igual_destino` (`A->A`) | Dijkstra / Floyd-W. | `OPTIMA_FINITA` | `True` | `True` | 0.0171 / 0.0160 | 31 / 156 | 3.44 / 4.87 |
| **Bloque 4** | `manual_red_empates` | 5 | 5 | `empate` (`A->D`) | Dijkstra / Floyd-W. | `OPTIMA_FINITA` | `True` | `True` | 0.0126 / 0.0176 | 22 / 158 | 3.64 / 5.26 |
| **Bloque 4** | `manual_red_unidireccional` | 4 | 4 | `desconexion` (`Q->P`) | Dijkstra / Floyd-W. | `INALCANZABLE` | `True` | `True` | 0.0078 / 0.0171 | 13 / 85 | 2.87 / 4.30 |
| **Bloque 4** | `manual_red_casos_especiales` | 6 | 6 | `costo_cero` (`A->C`) | Dijkstra / Floyd-W. | `ENFOQUE_INCOMP.` / `OPTIMA_FINITA` | `False` / `True` | `True` / `True` | 0.0042 / 0.0219 | 7 / 261 | 2.41 / 5.76 |
| **Bloque 4** | `manual_red_casos_especiales` | 6 | 6 | `ciclo_negativo_en_lazo` (`L->L`) | Dijkstra / Floyd-W. | `ENFOQUE_INCOMP.` / `COSTO_NO_ACOTADO` | `False` / `True` | `True` / `True` | 0.0041 / 0.0193 | 7 / 259 | 2.41 / 5.17 |
| **Bloque 4** | `manual_red_casos_especiales` | 6 | 6 | `duplicados_minimo` (`A->D`) | Dijkstra / Floyd-W. | `ENFOQUE_INCOMP.` / `OPTIMA_FINITA` | `False` / `True` | `True` / `True` | 0.0047 / 0.0225 | 7 / 262 | 2.44 / 5.85 |
| **Bloque 4** | `manual_red_ciclo_negativo_aislado` | 9 | 9 | `costo_no_acotado` (`S->T`) | Dijkstra / Floyd-W. | `ENFOQUE_INCOMP.` / `COSTO_NO_ACOTADO` | `False` / `True` | `True` / `True` | 0.0055 / 0.0397 | 9 / 820 | 2.41 / 6.68 |
| **Bloque 4** | `manual_red_ciclo_negativo_aislado` | 9 | 9 | `region_independiente` (`A->D`) | Dijkstra / Floyd-W. | `ENFOQUE_INCOMP.` / `OPTIMA_FINITA` | `False` / `True` | `True` / `True` | 0.0043 / 0.0326 | 9 / 823 | 2.41 / 7.39 |

---

### 4.4 Interpretación detallada de las 3 gráficas experimentales

#### Gráfica 1: Tiempo de cómputo vs. tamaño de red (`results/grafica_tamano_conectividad.png`)

![Gráfica 1: Tiempo de cómputo vs tamaño de red](../results/grafica_tamano_conectividad.png)

- **Qué se observa:** En escala log-log para el escenario de **todos los pares ($|V|^2$ consultas)**, las cuatro curvas crecen de forma monótona entre $|V| = 20$ ($400$ consultas), $|V| = 50$ ($2,500$ consultas) y $|V| = 100$ ($10,000$ consultas), con barras de error (rango mínimo–máximo sobre 15 repeticiones) estrechas que confirman alta estabilidad estadística. En **densidad baja**, las curvas de Dijkstra ($2.9920 \to 23.7451 \to 109.1627\text{ ms}$) y Floyd-Warshall ($2.4468 \to 20.3144 \to 108.1459\text{ ms}$) corren casi superpuestas y convergen en $|V| = 100$ con una diferencia de apenas $1.02\text{ ms}$ ($0.94\%$). En cambio, en **densidad alta**, la curva azul discontinua de Dijkstra ($3.7728 \to 38.9898 \to 231.0763\text{ ms}$) se separa progresivamente por encima de la curva roja discontinua de Floyd-Warshall ($2.5287 \to 24.7518 \to 132.3405\text{ ms}$), siendo Floyd-Warshall **$1.75\times$ más rápido** en $|V| = 100$ alta.
- **Relación con la teoría:** Este comportamiento confirma la predicción asintótica: para todos los pares, Dijkstra ejecuta $|V|$ búsquedas de costo $O(|V|(|V| + |E|) \log |V|)$. Cuando el grafo es disperso ($|E| = 3|V|$), $|V|(|V| + 3|V|) \log_2 |V| \approx 4 |V|^2 \log_2 |V|$ operaciones compiten de cerca con el término $\Theta(|V|^3)$ de Floyd-Warshall (en $|V|=100$ baja, Dijkstra realiza $197,300$ operaciones de heap/grafo frente a $1,071,436$ de Floyd-Warshall, aunque cada operación de montículo en Python tiene mayor costo constante por llamada a funciones y diccionarios que el bucle matricial indexado de Floyd-Warshall). Cuando el grafo es denso ($|E| = 0.4 |V|(|V|-1) = \Theta(|V|^2)$), la complejidad de Dijkstra para todos los pares sube a $\Theta(|V|^3 \log |V|)$, superando tanto en operaciones ($1,082,360$ vs $1,060,976$) como en tiempo real ($231.08\text{ ms}$ vs $132.34\text{ ms}$) al $\Theta(|V|^3)$ puro de Floyd-Warshall.
- **Qué NO puede concluirse de esta gráfica:** No puede concluirse que Floyd-Warshall sea siempre más rápido que Dijkstra en cualquier tipo de uso sobre estas mismas redes, ya que esta gráfica evalúa exclusivamente la carga extrema de **todos los pares ($|V|^2$ consultas)**. Como demuestra la Gráfica 2, para consultas individuales, lotes pequeños o consultas desde un único origen, Dijkstra es hasta $26.4\times$ más rápido. Tampoco puede extrapolarse linealmente a redes de $|V| \ge 10,000$ nodos dispersos, donde el factor $\log_2 |V|$ de Dijkstra para pocos orígenes sería órdenes de magnitud menor que la barrera cúbica $|V|^3 = 10^{12}$ de Floyd-Warshall.

---

#### Gráfica 2: Tiempo acumulado vs. número de consultas repetidas (`results/grafica_consultas_repetidas.png`)

![Gráfica 2: Tiempo acumulado vs consultas repetidas](../results/grafica_consultas_repetidas.png)

- **Qué se observa:** Los dos paneles en escala log-log para $|V| = 50$ (izquierda: densidad baja $|E|=150$; derecha: densidad alta $|E|=980$) muestran la transición de régimen entre ambos algoritmos a medida que $q$ crece de $1$ a $2,500$ consultas:
  1. La curva roja de **Floyd-Warshall** presenta una meseta horizontal desde $q = 1$ hasta $q = 50$ ($\sim 3.4\text{–}4.3\text{ ms}$ en baja; $\sim 6.5\text{–}7.5\text{ ms}$ en alta) dominada por el costo fijo de `prepare()`, y solo empieza a inclinarse hacia arriba para $q \ge 100$ cuando el tiempo acumulado de reconstruir $q$ rutas (`query_time_ms`: de $0.72\text{ ms}$ en $q=100$ a $14.25\text{ ms}$ en $q=2,500$) iguala y supera al tiempo de preparación.
  2. La curva azul de **Dijkstra** arranca más de un orden de magnitud por debajo en $q = 1$ ($0.1628\text{ ms}$ en baja; $0.4972\text{ ms}$ en alta), crece con pendiente pronunciada entre $q = 1$ y $q = 100$ conforme aparecen nuevos orígenes no cacheados, y luego **aplana su pendiente** entre $q = 200$ y $q = 1,000$ (donde las operaciones de Dijkstra se estabilizan en $43,307 \to 44,107$ en baja y $164,817 \to 165,617$ en alta porque los 50 orígenes ya están en `self._cache`).
  3. El **punto de cruce** ocurre en **$q \approx 33\text{ consultas}$** ($33.3$) para densidad baja y se adelanta a **$q \approx 17\text{ consultas}$** ($16.7$) para densidad alta.
  4. Los marcadores de estrella (`*`) para el escenario **`1 origen -> todos` ($q = 50$)** muestran que mientras la estrella roja de Floyd-Warshall cae exactamente sobre su curva general ($3.6284\text{ ms}$ en baja; $6.9868\text{ ms}$ en alta), la estrella azul de Dijkstra cae drásticamente por debajo de la curva de 50 pares aleatorios (**$0.4270\text{ ms}$ vs $4.8162\text{ ms}$ en baja; $0.7006\text{ ms}$ vs $15.0480\text{ ms}$ en alta**).
- **Relación con la teoría:** El aplanamiento de la curva de Dijkstra para $q \ge 200$ verifica experimentalmente la cota con caché $O(\min(q, |V|)(|V|+|E|)\log |V| + q \bar{L})$: una vez que los $|V|=50$ orígenes han sido visitados, cada consulta adicional es un `cache_hit` que cuesta únicamente $1$ operación de búsqueda más la reconstrucción del camino. Asimismo, la posición de la estrella azul en `1 origen -> todos` demuestra que el parámetro determinante del costo en Dijkstra con caché **no es el número total de consultas $q$, sino el número de orígenes distintos $k_{\text{orig}}$** presentes en el lote ($k_{\text{orig}} = 1$ en `un_origen_todos` frente a $k_{\text{orig}} \approx 32$ orígenes distintos esperados al muestrear 50 pares aleatorios sobre 50 nodos: $50(1 - (49/50)^{50}) \approx 31.8$).
- **Qué NO puede concluirse de esta gráfica:** No puede concluirse que el umbral de cruce sea universalmente "17 a 33 consultas" para cualquier red o patrón de tráfico: (a) si las consultas provienen de un único centro de despacho ($k_{\text{orig}} = 1$, estrella azul), Dijkstra sigue siendo $8.5\times$ a $10.0\times$ más rápido incluso para $q = 50$ consultas; y (b) el número de consultas de cruce escala con $|V|$, pues el costo de preparación de Floyd-Warshall crece como $|V|^3$ mientras que una consulta de Dijkstra crece como $(|V|+|E|)\log |V|$.

---

#### Gráfica 3: Memoria auxiliar pico vs. tamaño de red (`results/grafica_memoria_auxiliar.png`)

![Gráfica 3: Memoria auxiliar pico vs tamaño de red](../results/grafica_memoria_auxiliar.png)

- **Qué se observa:** En escala log-log para el escenario de todos los pares (Bloque 1), las curvas de memoria auxiliar pico medida con `tracemalloc` son rectas paralelas casi perfectas desde $|V|=20$ hasta $|V|=100$, con varianza prácticamente nula entre semillas y repeticiones:
  - **Dijkstra (todos los pares, caché de $|V|$ orígenes):** pasa de $48.44\text{ KB}$ ($|V|=20$) a $266.72\text{ KB}$ ($|V|=50$) y a $1,000.04\text{ KB}$ ($|V|=100$), sin diferencia significativa entre densidad baja y alta ($1,000.04\text{ KB}$ vs $998.05\text{ KB}$).
  - **Floyd-Warshall:** pasa de $37.89\text{ KB}$ ($|V|=20$) a $157.69\text{ KB}$ ($|V|=50$) y a $519.87\text{ KB}$ ($|V|=100$ baja) / $487.30\text{ KB}$ ($|V|=100$ alta).
- **Relación con la teoría:** Al duplicar $|V|$ de $50$ a $100$ (factor $2\times$), la memoria pico de Dijkstra se multiplica por $1000.04 / 266.72 = \mathbf{3.75\times}$ y la de Floyd-Warshall por $519.87 / 157.69 = \mathbf{3.30\times}$, confirmando empíricamente el crecimiento cuadrático $\Theta(|V|^2)$ (cuyo factor teórico puro es $2^2 = 4\times$, ligeramente amortiguado por las estructuras fijas por nodo $O(|V|)$). La independencia respecto a la densidad $|E|$ se explica porque tanto las matrices $n \times n$ de Floyd-Warshall como los $n$ árboles de caminos mínimos `(dist, pred)` almacenados en `DijkstraSolver._cache` tienen exactamente $n$ entradas por origen (solo dependen de $|V|$, no de $|E|$, ya que el grafo `TransportGraph` se construye fuera del núcleo medido). La gráfica revela además que en CPython, 100 pares de diccionarios hash `(dist, pred)` ocupan $\approx 2\times$ más bytes por par $(u, v)$ que dos listas anidadas preasignadas `[[INF] * n for _ in range(n)]`.
- **Qué NO puede concluirse de esta gráfica:** No debe concluirse que Dijkstra tenga mayor complejidad espacial intrínseca que Floyd-Warshall. Ese consumo de $\sim 1,000\text{ KB}$ en $|V|=100$ ocurre únicamente porque `use_cache=True` retuvo los $|V|=100$ árboles de orígenes para responder todos los pares. Cuando se consulta un solo par (`una_consulta` en Tabla 2, $|V|=50$), Dijkstra utiliza apenas **$10.90\text{ KB}$** frente a los **$106.41\text{ KB}$** de Floyd-Warshall ($\approx 10\times$ menos memoria), y si se instancia `DijkstraSolver(use_cache=False)`, su memoria auxiliar es estrictamente $O(|V|)$ sin importar cuántas consultas se ejecuten.

---

## 5. Limitaciones Documentadas, Restricciones Reales No Modeladas y Amenazas a la Validez

### 5.1 Limitaciones técnicas documentadas del sistema

A continuación se documentan cuatro limitaciones técnicas identificadas durante el desarrollo y la experimentación, especificando para cada una su **condición desencadenante**, **efecto en el sistema**, **evidencia medida en el repositorio** y **mitigación propuesta**:

| # | Limitación | Condición desencadenante | Efecto en el sistema | Evidencia medida (`results/`) | Mitigación propuesta |
|---|---|---|---|---|---|
| **L1** | **Incompatibilidad total de `DijkstraSolver` ante cualquier peso negativo en la red (incluso si el peso negativo está en una componente desconectada de la consulta)** | Que la instancia contenga al menos una arista con $w(u, v) < 0$ o un lazo negativo $w(u, u) < 0$ (`graph.has_negative_weights == True`), y el usuario ejecute consultas con `--method dijkstra`. | `DijkstraSolver` rechaza de forma conservadora **todas** las consultas sobre esa red devolviendo `ENFOQUE_INCOMPATIBLE`, incluso si la arista o lazo negativo se encuentra en un nodo aislado (como el lazo `L -> L = -1` en `red_casos_especiales.json` cuando se consulta `A -> C` o `A -> D`). | En `summary_measurements.csv` (filas 236, 238, 240, 244 y 250): en `manual_red_casos_especiales` (`costo_cero` `A->C`, `duplicados_minimo` `A->D`) y `manual_red_ciclo_negativo_aislado` (`region_independiente` `A->D`), `Dijkstra` devuelve `ENFOQUE_INCOMPATIBLE`, mientras `Floyd-Warshall` resuelve `OPTIMA_FINITA` en $0.0219\text{ ms}$ a $0.0326\text{ ms}$. | 1) En `DijkstraSolver._prepare`, verificar signos por componente débilmente conexa o solo sobre las aristas alcanzables desde `origin` mediante un pre-barrido ligero; o 2) implementar un selector automático (*hybrid dispatcher*) en `Session` que conmute a `FloydWarshallSolver` (o a algoritmo de Johnson) cuando `graph.has_negative_weights` sea `True`. |
| **L2** | **Barrera cúbica de tiempo $\Theta(|V|^3)$ y cuadrática de memoria $\Theta(|V|^2)$ en `FloydWarshallSolver.prepare()`** | Invocar `FloydWarshallSolver` cuando el tamaño de la red $|V|$ crece o cuando solo se requiere un número reducido de consultas ($q < 17$ en densidad alta o $q < 33$ en densidad baja para $|V|=50$). | El usuario paga por adelantado el costo completo de la clausura transitiva matricial `prepare()` antes de obtener la primera respuesta, desperdiciando cómputo si solo necesita unas pocas rutas puntuales. | En `summary_measurements.csv` (Bloque 1, filas 253, 257, 261 y 263): el tiempo mediano de `prepare` de Floyd-Warshall escala de **$0.3611\text{ ms}$** ($|V|=20$) a **$3.9619\text{ ms}$** ($|V|=50$ baja) y a **$65.3312\text{ ms}$** ($|V|=100$ alta, un factor de $181\times$ al multiplicar $|V|$ por $5$). En `una_consulta` ($|V|=50$ baja, fila 265), Floyd-Warshall tarda $4.3007\text{ ms}$ frente a $0.1628\text{ ms}$ de Dijkstra ($26.4\times$ más lento). | Para redes con $|V| > 200$ y pesos no negativos, usar exclusivamente `DijkstraSolver`. Si existen pesos negativos en redes grandes y dispersas ($|V| > 200, |E| \ll |V|^2$), implementar el **algoritmo de Johnson** (1 corrida de Bellman-Ford para calcular potenciales $p(v)$ en $O(|V||E|)$ seguida de Dijkstra bajo demanda con pesos re-ponderados $w'(u,v) = w(u,v) + p(u) - p(v) \ge 0$). |
| **L3** | **Crecimiento cuadrático de memoria auxiliar en `DijkstraSolver` cuando `use_cache=True` y se consultan muchos orígenes distintos** | Ejecutar lotes grandes de consultas con orígenes muy diversos ($k_{\text{orig}} \to |V|$) sobre `DijkstraSolver(use_cache=True)`. | Por cada origen distinto $s$, `DijkstraSolver` ejecuta el árbol completo (`target = None`) y retiene permanentemente en `self._cache[s]` dos diccionarios de Python (`dist` y `pred`) de tamaño hasta $|V|$, elevando la memoria auxiliar a $\Theta(|V|^2)$ con una constante el doble de alta que las matrices de Floyd-Warshall. | En `summary_measurements.csv` (Bloque 1, filas 260–263): para $|V|=100$ (`todos_los_pares`), la memoria auxiliar pico de `Dijkstra` alcanza **$1,000.04\text{ KB}$** (baja) y **$998.05\text{ KB}$** (alta), frente a **$519.87\text{ KB}$** y **$487.30\text{ KB}$** de `Floyd-Warshall`. En Bloque 2 ($|V|=50$ baja), la memoria de Dijkstra crece de **$10.90\text{ KB}$** ($q=1$) a **$150.52\text{ KB}$** ($q=50$) y **$266.72\text{ KB}$** ($q=2,500$). | 1) Añadir una política de caché acotada tipo **LRU (`functools.lru_cache` o `OrderedDict` con `max_cached_origins`)** para limitar la memoria a $O(K_{\max} \cdot |V|)$; o 2) usar arreglos compactos `array('d')` / `array('i')` indexados por entero en lugar de `dict[str, float]` y `dict[str, str]`. |
| **L4** | **Límite estricto de $|V| \le 20$ nodos y disposición circular fija en el visualizador gráfico (`src/visualizer.py`)** | Solicitar `--image ruta.png` (o `draw_network`) sobre una red con más de `MAX_NODES = 20` nodos (como las instancias generadas de $50$ o $100$ nodos) o con topología planar compleja. | Para $|V| > 20$, `draw_network` lanza `ValueError: La red tiene <N> nodos; el visualizador solo admite hasta 20.` (y la CLI emite aviso en `stderr` sin generar imagen). Para $|V| \le 20$, el layout circular (`_positions`) coloca los nodos en una circunferencia unitaria sin considerar coordenadas geográficas, lo que puede producir cruces visuales de flechas en grafos densos. | Verificado en `tests/test_acceptance.py` (`test_image_rejects_large_network`) y en `src/visualizer.py` (`MAX_NODES = 20`). En `nonneg_n20_alta_s42` ($|V|=20, |E|=152$), las 152 cuerdas sobre el círculo se cruzan en el centro. | Permitir coordenadas espaciales opcionales `(lat, lon)` o `(x, y)` en el diccionario `metadata` de cada `Node` cuando provengan de mapas reales, y para grafos abstractos implementar un layout de fuerzas (*Fruchterman-Reingold* en Python puro) con ocultamiento opcional de etiquetas de aristas fuera de la ruta óptima. |

---

### 5.2 Impacto de restricciones reales del transporte no modeladas

En una operación real de movilidad urbana o logística de carga, existen factores físicos y operativos que nuestro modelo estático $G = (V, E, w)$ abstrae; su impacto y la forma de incorporarlos se detallan a continuación:

1. **Cierres viales dinámicos, obras y congestión horaria:**
   - *Impacto:* Un accidente o cierre vial equivale a eliminar una arista $(u, v)$ o incrementar abruptamente su peso $w(u, v) \to +\infty$. En `FloydWarshallSolver`, cualquier cambio en una sola arista invalida las matrices `dist` y `next_node`, obligando a re-ejecutar `prepare()` completo en $\Theta(|V|^3)$. En `DijkstraSolver`, basta con vaciar `self._cache` en $O(1)$ y recalcular bajo demanda únicamente las rutas solicitadas en $O((|V|+|E|)\log |V|)$.
2. **Restricciones de accesibilidad universal (movilidad reducida, escaleras, transbordos peatonales):**
   - *Impacto:* En sistemas de transporte público (Metro, BRT), una estación o transbordo puede no ser accesible para sillas de ruedas. Modelar esto requiere etiquetar nodos y aristas con atributos de accesibilidad y aplicar un **filtro de subgrafo admisible** antes de ejecutar el solver, o bien expandir cada estación en sub-nodos por andén con penalizaciones de transbordo.
3. **Tipología y restricciones físicas de vehículos (gálibo, peso máximo, sentidos exclusivos, autonomía eléctrica):**
   - *Impacto:* Un camión de carga pesada no puede circular por ciertas vías secundarias o puentes de baja altura, mientras que un vehículo eléctrico con frenado regenerativo puede experimentar costos energéticos negativos en descensos pero está sujeto a una restricción dura de batería máxima y mínima en cada tramo (donde una subida que agote la batería al $0\%$ es infactible aunque un descenso posterior la recargue). Esto transforma el problema clásico en un *Resource-Constrained Shortest Path Problem (RCSPP)*.
4. **Prohibiciones de giro e intersecciones con semáforos:**
   - *Impacto:* En nuestro grafo primario, si existen las aristas $A \to B$ y $B \to C$, el camino $A \to B \to C$ siempre es válido y cuesta $w(A, B) + w(B, C)$. En vialidades reales, girar a la izquierda en $B$ viniendo de $A$ hacia $C$ puede estar prohibido o tener un tiempo de espera distinto a seguir derecho. Para modelarlo sin cambiar nuestros algoritmos, debe aplicarse la **transformación al grafo dual de líneas (grafo de aristas)**, donde cada calle dirigida es un nodo y cada giro permitido en una intersección es una arista ponderada con el tiempo de maniobra.

---

### 5.3 Amenazas a la validez del estudio experimental

1. **Validez interna (precisión de las mediciones):**
   - *Amenaza:* Ruido del sistema operativo multitarea (Windows 11), pausas del recolector de basura de Python, interferencia de `tracemalloc` sobre los tiempos de CPU y cuantización del reloj en ejecuciones de pocos microsegundos.
   - *Mitigación aplicada:* Se usó `time.perf_counter_ns` con el recolector de basura deshabilitado durante el núcleo tras `gc.collect()`, se separó completamente la corrida de `tracemalloc` de las 5 corridas de tiempo, se aplicó agrupación en lotes (`batch_size` hasta $620$ iteraciones en casos sub-milisegundo) para que toda ventana cronometrada durara $\ge 20\text{ ms}$, y se reportó la **mediana** (estadístico robusto ante valores atípicos de planificación del SO) acompañada del rango `[mín, máx]` sobre 15 corridas por familia.
2. **Validez externa (generalización de las topologías):**
   - *Amenaza:* Las instancias sintéticas de los bloques 1 y 2 se generaron mediante un anillo hamiltoniano aleatorio más muestreo uniforme de aristas (`src/generators.py`). Las redes viales reales suelen ser casi planares, con grado de salida acotado ($d_{\text{out}} \in [2, 5]$) y diámetro grande ($\Theta(\sqrt{|V|})$), mientras que los grafos aleatorios uniformes tienen diámetro logarítmico pequeño ($O(\log |V|)$).
   - *Impacto:* En redes viales planares con parada temprana (`use_cache=False` para una consulta puntual), la longitud media del camino $\bar{L}$ es mayor pero el grado es siempre bajo (similar a nuestro escenario de densidad baja $|E|=3|V|$). Por tanto, las conclusiones de densidad baja son las más representativas para redes viales urbanas, mientras que las de densidad alta ($40\%$) representan redes logísticas consolidadas o matrices de vuelos/transbordos entre terminales principales.
3. **Validez de constructo (efecto del lenguaje interpretado CPython):**
   - *Amenaza:* Tanto `DijkstraSolver` como `FloydWarshallSolver` están implementados en Python puro. En Python, un bucle triple sobre listas indexadas por enteros (`di[j]`, `dk[j]`) tiene menor sobrecarga por operación elemental que las llamadas a métodos de `BinaryMinHeap` y búsquedas en diccionarios hash `dict[str, float]`.
   - *Mitigación aplicada:* Se reportó simultáneamente el **tiempo en milisegundos** y el **conteo exacto de operaciones algorítmicas independientes del reloj (`median_operations`)**. Esto permite comprobar que en $|V|=100$ densidad baja, aunque ambos tardan $\approx 108\text{–}109\text{ ms}$, Dijkstra realiza **$5.43\times$ menos operaciones algorítmicas** ($197,300$ vs $1,071,436$) que Floyd-Warshall.

---

## 6. Conclusiones y Recomendaciones por Escenario Operativo

Con base en el análisis teórico y en la evidencia empírica de las 1,500 ejecuciones medidas en `results/summary_measurements.csv`, se establecen las siguientes reglas de decisión para la operación del sistema:

| Escenario operativo | Enfoque recomendado | Justificación cuantitativa basada en las mediciones reales |
|---|---|---|
| **1. Consultas puntuales $(s, t)$ o lotes pequeños ($q < 15$) en redes con costos no negativos** | **`DijkstraSolver`** (`--method dijkstra`) | En $|V|=50$, para $q=1$ consulta Dijkstra es **$26.4\times$ más rápido** en densidad baja ($0.1628\text{ ms}$ vs $4.3007\text{ ms}$) y **$15.1\times$ más rápido** en densidad alta ($0.4972\text{ ms}$ vs $7.5326\text{ ms}$), consumiendo además entre **$6.0\times$ y $9.8\times$ menos memoria auxiliar** ($10.90\text{–}17.28\text{ KB}$ vs $103.98\text{–}106.41\text{ KB}$). |
| **2. Despacho desde una terminal central hacia todos los destinos (`1 origen -> todos`, $s \to V$) con costos no negativos** | **`DijkstraSolver`** (`--method dijkstra -o <ORIGEN>`) | Resuelve los $|V|=50$ destinos en una sola exploración del grafo en **$0.4270\text{ ms}$** ($950$ ops, baja) y **$0.7006\text{ ms}$** ($4,030$ ops, alta), superando a Floyd-Warshall por **$8.5\times$ y $10.0\times$** en tiempo y por **$2.7\times$** en ahorro de memoria auxiliar. |
| **3. Consultas intensivas multi-origen ($q > 35$ en redes dispersas o $q > 20$ en redes densas de tamaño medio $|V| \le 100$) o matriz completa todos-contra-todos ($V \times V$)** | **`FloydWarshallSolver`** (`--method floyd_warshall`) | Una vez superado el umbral de amortización medido en $|V|=50$ ($q \approx 33$ en densidad baja; $q \approx 17$ en densidad alta), el tiempo de consulta $O(L)$ de Floyd-Warshall domina. En $|V|=100$ densidad alta ($10,000$ consultas), Floyd-Warshall reduce el tiempo total de **$231.08\text{ ms}$ a $132.34\text{ ms}$** ($1.75\times$ más rápido) y reduce la memoria auxiliar pico a la mitad (**$487.30\text{ KB}$ vs $998.05\text{ KB}$**). |
| **4. Redes con descuentos, subsidios o recuperación energética (pesos negativos $w < 0$, con o sin ciclos negativos)** | **`FloydWarshallSolver`** (`--method floyd_warshall`) | `DijkstraSolver` detecta preventivamente la violación de su precondición y reporta `ENFOQUE_INCOMPATIBLE` en $< 0.30\text{ ms}$. `FloydWarshallSolver` resuelve con $100\%$ de exactitud frente al oráculo de Bellman-Ford (`outcome_correct = True`), reconstruyendo las rutas `OPTIMA_FINITA` en redes sin ciclos (`neg_n15_sinciclo` en $1.1474\text{ ms}$) y aislando mediante máscaras de bits únicamente los pares afectados por `COSTO_NO_ACOTADO` sin invalidar las regiones conexas independientes (`red_ciclo_negativo_aislado` en $0.0326\text{ ms}$). |

---

## 7. Referencias Bibliográficas Formales

1. **Ahuja, R. K., Magnanti, T. L., & Orlin, J. B.** (1993). *Network Flows: Theory, Algorithms, and Applications*. Prentice Hall. (Capítulos 4 y 5: *Shortest Paths: Label-Setting and Label-Correcting Algorithms*).
2. **Bellman, R.** (1958). On a routing problem. *Quarterly of Applied Mathematics*, 16(1), 87–90. https://doi.org/10.1090/qam/102435
3. **Cormen, T. H., Leiserson, C. E., Rivest, R. L., & Stein, C.** (2022). *Introduction to Algorithms* (4th ed.). MIT Press. (Capítulo 22: *Single-Source Shortest Paths*; Capítulo 23: *All-Pairs Shortest Paths*).
4. **Dijkstra, E. W.** (1959). A note on two problems in connexion with graphs. *Numerische Mathematik*, 1(1), 269–271. https://doi.org/10.1007/BF01386390
5. **Floyd, R. W.** (1962). Algorithm 97: Shortest path. *Communications of the ACM*, 5(6), 345. https://doi.org/10.1145/367766.368168
6. **Ford, L. R.** (1956). *Network Flow Theory* (Paper P-923). RAND Corporation, Santa Monica, California.
7. **Johnson, D. B.** (1977). Efficient algorithms for shortest paths in sparse networks. *Journal of the ACM*, 24(1), 1–13. https://doi.org/10.1145/321992.321993
8. **Sedgewick, R., & Wayne, K.** (2011). *Algorithms* (4th ed.). Addison-Wesley Professional. (Sección 4.4: *Shortest Paths*).
9. **Tarjan, R. E.** (1983). *Data Structures and Network Algorithms*. Society for Industrial and Applied Mathematics (SIAM). https://doi.org/10.1137/1.9781611970265
10. **Warshall, S.** (1962). A theorem on boolean matrices. *Journal of the ACM*, 9(1), 11–12. https://doi.org/10.1145/321105.321107
