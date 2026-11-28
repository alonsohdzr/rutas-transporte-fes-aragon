# Bitácora del Equipo y Guion de Defensa — Proyecto Final II

**Proyecto:** Consulta y optimización de rutas en una red de transporte  
**Institución:** FES Aragón — UNAM  
**Equipo:** 4 integrantes  
**Repositorio / Entorno:** Python `3.14.5` (`.venv`), implementación propia sin librerías externas de grafos (`DijkstraSolver` + `FloydWarshallSolver`)

> **Instrucciones de llenado:** Reemplace únicamente los campos entre corchetes `[Nombre Apellido]`, `[Número de cuenta]` y `[enlace/commit]` con los datos administrativos finales de los 4 integrantes antes de imprimir o subir el entregable. Los artefactos técnicos, módulos, pruebas y resultados experimentales citados ya corresponden al estado real verificado del repositorio.

---

## 1. Distribución de responsabilidades de los 4 integrantes

| Integrante | Nombre completo y No. de cuenta | Rol principal | Módulos y artefactos bajo su responsabilidad primaria | Entregables verificados en el repositorio |
|---|---|---|---|---|
| **Integrante 1** | `[Nombre Apellido 1]`<br>Cuenta: `[000000001]` | **Arquitectura de Datos, Validación y Generadores (Fase 1)** | `src/models.py`, `src/graph.py`, `src/data_io.py`, `src/generators.py`, `data/instances_manual/`, `data/instances_generated/` | Contrato `QueryResult` y enums (`QueryStatus`, `UnitType`), `TransportGraph` con preservación de `raw_edges`, simplificación de duplicados y separación de lazos; validación estricta JSON/CSV (`DataFormatError`); 6 instancias manuales y 36 generadas con `manifest.json`. |
| **Integrante 2** | `[Nombre Apellido 2]`<br>Cuenta: `[000000002]` | **Núcleo Algorítmico y Auditoría de Corrección (Fase 2)** | `src/algorithms.py`, `tests/test_algorithms.py` | Implementación desde cero de `BinaryMinHeap` (desempate determinista FIFO y conteo de operaciones), `DijkstraSolver` con caché por origen, `FloydWarshallSolver` con detección parcial exacta de ciclos negativos mediante máscaras de bits (`_reach_neg & _from_neg`) y auditor independiente `verify_route`. |
| **Integrante 3** | `[Nombre Apellido 3]`<br>Cuenta: `[000000003]` | **Interfaz CLI, Exportación, Visualización y Suite de Aceptación (Fase 3)** | `src/cli.py`, `src/exporter.py`, `src/visualizer.py`, `tests/test_validation.py`, `tests/test_acceptance.py`, `docs/guia_uso.md` | CLI unificada por argumentos y modo interactivo (`Session`), exportación 1-fila-por-consulta a CSV/JSON, visualizador circular `matplotlib` (`<= 20` nodos) con curvas para aristas bidireccionales y resaltado de ruta óptima (`results/ejemplo_ruta.png`), suite completa de 101 pruebas en `pytest`. |
| **Integrante 4** | `[Nombre Apellido 4]`<br>Cuenta: `[000000004]` | **Protocolo Experimental, Gráficas e Informe Técnico (Fases 4 y 5)** | `experiments/benchmark.py`, `experiments/plot_results.py`, `results/`, `README.md`, `docs/informe_tecnico.md`, `docs/bitacora_equipo.md` | Arnés experimental con subprocesos y timeout (`30 s`), lotes sub-milisegundo, medición separada de tiempo (`perf_counter_ns` con GC deshabilitado) y memoria (`tracemalloc`), oráculo Bellman-Ford, 1,500 mediciones crudas, 3 gráficas reproducibles e informe técnico completo. |

---

## 2. Registro de sesiones de trabajo del equipo

| Sesión | Fecha | Horario / Duración | Participantes | Fase / Objetivo de la sesión | Acuerdos, decisiones técnicas y hallazgos registrados | Evidencia en el repositorio |
|---|---|---|---|---|---|---|
| **S1** | `[AAAA-MM-DD]` | `2.0 h` | Integrantes 1, 2, 3, 4 | **Fase 1:** Definición de `SPEC.md`, contratos de datos y reglas de simplificación del grafo | Se acordó prohibir cualquier librería de grafos, conservar todas las aristas originales en `raw_edges`, simplificar aristas paralelas conservando el mínimo en `adjacency`, y separar los lazos $u \to u$ en `self_loops` y `negative_self_loop_nodes`. Se diseñaron las 6 instancias manuales y el generador por técnica de potenciales $w(u,v) = \text{base} + p(u) - p(v)$. | `SPEC.md`, `src/models.py`, `src/graph.py`, `src/data_io.py`, `src/generators.py`, `scripts/verificar_fase1.py` |
| **S2** | `[AAAA-MM-DD]` | `2.5 h` | Integrantes 1, 2, 3, 4 | **Fase 2:** Implementación de `BinaryMinHeap`, `DijkstraSolver`, `FloydWarshallSolver` y auditor `verify_route` | Se verificó que cuando un ciclo negativo está aislado (ej. `red_ciclo_negativo_aislado.json`), marcar toda la red como inválida es incorrecto. Se implementó la condición exacta de alcanzabilidad con máscaras de bits: $(u, v)$ es `COSTO_NO_ACOTADO` si y solo si $\exists k$ con $D[k][k] < -10^{-12}$ tal que $D[u][k] < \infty$ y $D[k][v] < \infty$. | `src/algorithms.py`, `tests/test_algorithms.py` |
| **S3** | `[AAAA-MM-DD]` | `2.0 h` | Integrantes 1, 2, 3, 4 | **Fase 3:** Construcción de CLI, exportador CSV/JSON, visualizador `matplotlib` y matriz de pruebas | Se separó el tiempo de preparación (`prep_time_ms`) del tiempo de consulta (`query_time_ms`) en `Session` y en la salida de consola. En `src/visualizer.py` se ajustó `arc3,rad=0.28` para evitar que las aristas bidireccionales se superpongan. Se completaron las 101 pruebas unitarias y de aceptación. | `src/cli.py`, `src/exporter.py`, `src/visualizer.py`, `tests/test_validation.py`, `tests/test_acceptance.py` |
| **S4** | `[AAAA-MM-DD]` | `2.5 h` | Integrantes 1, 2, 3, 4 | **Fase 4:** Diseño y ejecución del benchmark experimental y generación de gráficas | Se detectó que activar `tracemalloc` durante la medición de tiempo distorsionaba el tiempo del núcleo; por ello en `experiments/benchmark.py` se sustituyó `_measure` durante las 5 repeticiones cronometradas y se añadió una corrida dedicada exclusiva para medir el pico de memoria auxiliar con `tracemalloc`. Se ejecutaron las 250 configuraciones (1,500 filas crudas, 0 timeouts, 0 errores). | `experiments/benchmark.py`, `experiments/plot_results.py`, `results/raw_measurements.csv`, `results/summary_measurements.csv`, `results/*.png` |
| **S5** | `[AAAA-MM-DD]` | `2.0 h` | Integrantes 1, 2, 3, 4 | **Fase 5:** Análisis conjunto de resultados, redacción del informe técnico y ensayo de defensa | Se analizaron los puntos de cruce en `grafica_consultas_repetidas.png` ($\approx 33$ consultas en densidad baja y $\approx 17$ consultas en densidad alta para $|V|=50$) y el hallazgo sobre el crecimiento de la caché de `DijkstraSolver` frente a las matrices fijas de `FloydWarshallSolver`. Se consolidó la documentación final y se verificó `pytest -v`. | `README.md`, `docs/guia_uso.md`, `docs/informe_tecnico.md`, `docs/bitacora_equipo.md` |

---

## 3. Revisiones cruzadas (Pull Requests / Code Reviews)

Cada módulo fue desarrollado por su responsable primario y auditado por al menos otro integrante antes de integrarse a la rama principal:

| ID / PR | Módulo o artefacto revisado | Autor(a) | Revisor(a) | Hallazgo o mejora aplicada durante la revisión | Verificación de cierre |
|---|---|---|---|---|---|
| **PR-01** | `src/data_io.py` y `src/graph.py` | Integrante 1 | Integrante 3 | En Python `isinstance(True, int)` evalúa a `True`. Se añadió la guarda explícita `if isinstance(raw, bool): raise DataFormatError(...)` en `_parse_weight` y en `TransportGraph.add_edge`, además de rechazar literales `NaN`, `Inf` y `-Inf` con `math.isfinite`. | `tests/test_validation.py` (`test_non_finite_weight_json_literals`, `test_non_finite_weight_strings`) |
| **PR-02** | `src/algorithms.py` (`DijkstraSolver` y `FloydWarshallSolver`) | Integrante 2 | Integrante 1 | Cuando `use_cache=True` en `DijkstraSolver.query(origin, destination)`, si se detuviera la búsqueda al extraer `destination`, el diccionario `(dist, pred)` guardado en `_cache[origin]` quedaría incompleto para futuros destinos desde el mismo `origin`. Se corrigió fijando `target = None if self.use_cache else destination`. | `tests/test_algorithms.py` (`test_dijkstra_cache_consistency`, `test_dijkstra_equals_floyd_warshall`) |
| **PR-03** | `src/cli.py`, `src/exporter.py` y `src/visualizer.py` | Integrante 3 | Integrante 4 | Se verificó que al combinar `-o A` con múltiples `-q O:D` en una misma invocación de CLI, el lote exportado conservara tanto las consultas de `query_all` como las de `query_many` (`session.results = prior + session.results`), y que `sys.stdout.reconfigure(encoding="utf-8")` evitara problemas de codificación en consolas de Windows. | `tests/test_acceptance.py` (`test_cli_all_and_multiple_queries`, `test_cli_interactive`) |
| **PR-04** | `experiments/benchmark.py` y `experiments/plot_results.py` | Integrante 4 | Integrante 2 | Se revisó que el oráculo de referencia `bellman_ford_reference` en `experiments/benchmark.py` propagara mediante BFS todos los nodos alcanzables desde un ciclo negativo o desde un lazo negativo (`negative_self_loop_nodes`), logrando coincidencia del 100 % (`outcome_correct = True`) en todas las configuraciones de los bloques 3 y 4. | `results/summary_measurements.csv` (`outcome_correct = True` en las 322 filas resumen) |
| **PR-05** | `docs/informe_tecnico.md`, `docs/guia_uso.md`, `README.md` | Integrante 4 | Integrantes 1, 2, 3 | Auditoría cruzada cifra por cifra contra `results/summary_measurements.csv` y `results/experiment_metadata.json` para garantizar que todos los tiempos, conteos de operaciones, consumos de memoria en KB y puntos de cruce citados en el informe técnico coincidan exactamente con las mediciones reales. | `pytest -v` (101 passed) |

---

## 4. Guion de demostración y defensa oral

Este guion está estructurado para una defensa ágil de **10 a 12 minutos** frente al jurado o profesor, cubriendo tres pilares obligatorios: **(1) Caso normal de extremo a extremo**, **(2) Caso límite / patológico** y **(3) Resultado experimental clave**, además de preguntas de defensa frecuentes distribuidas entre los 4 integrantes.

---

### 4.1 Demostración 1 — Caso normal (Integrantes 1 y 3, ~3 minutos)

**Objetivo:** Demostrar la carga validada, el cálculo de una ruta óptima no trivial con desglose de tramos, la reutilización de la red para detectar un nodo aislado, la exportación a CSV y la visualización en PNG.

1. **Comando en vivo:**
   ```powershell
   .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A -d D -q A:Z --export-csv results\demo_normal.csv --image results\ejemplo_ruta.png
   ```
2. **Qué señalar en pantalla:**
   - **Validación estructural:** $|V| = 5$, $|E| = 5$, unidad única `km`, nodo aislado `Z` identificado automáticamente.
   - **Ruta óptima (`OPTIMA_FINITA`):** De `A` a `D`, el algoritmo descarta el camino directo por $A \to B \to D$ ($4 + 1 = 5\text{ km}$) y el camino $A \to C \to D$ ($1 + 5 = 6\text{ km}$), seleccionando $A \to C \to B \to D$ con tramos $1 + 2 + 1 = 4\text{ km}$.
   - **Auditoría integrada (`verify_route`):** Muestra `Auditoría de ruta: válida` (`is_valid = True`), lo que certifica que cada tramo existe en la lista de adyacencia simplificada y que la suma de costos coincide con `total_cost` dentro de $10^{-9}$.
   - **Nodo aislado (`INALCANZABLE`) y caché:** La segunda consulta `A -> Z` devuelve `INALCANZABLE` (`total_cost = None`, `path = []`) en `1` sola operación lógica gracias a la caché por origen (`(desde caché)`).
   - **Visualización:** Abrir `results/ejemplo_ruta.png` para mostrar la ruta $A \to C \to B \to D$ resaltada en rojo y el nodo aislado `Z` con borde gris punteado.

---

### 4.2 Demostración 2 — Casos límite: pesos negativos y ciclo negativo aislado (Integrante 2, ~3.5 minutos)

**Objetivo:** Demostrar por qué se requieren dos algoritmos distintos, cómo `DijkstraSolver` protege al usuario ante pesos negativos sin producir resultados silenciosamente erróneos, y cómo `FloydWarshallSolver` aísla con precisión quirúrgica el efecto de un ciclo negativo sin contaminar regiones independientes del grafo.

1. **Paso A — Rechazo seguro en Dijkstra vs resolución exacta en Floyd-Warshall (red con pesos negativos sin ciclos):**
   ```powershell
   .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_negativa_valida.json -m dijkstra -o A -d D
   .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_negativa_valida.json -m floyd_warshall -o A -d D
   ```
   - **Explicación:** En `red_negativa_valida.json` la arista $C \to B = -3\text{ min}$ rompe el invariante voraz de Dijkstra (un intento voraz sin re-extracción o sin validación no puede garantizar optimalidad general ante pesos negativos). Nuestro `DijkstraSolver` detecta `graph.has_negative_weights` en `prepare()` y devuelve explícitamente `ENFOQUE_INCOMPATIBLE` con $0$ falsos positivos. Al cambiar a `--method floyd_warshall`, obtiene la ruta óptima `A -> C -> B -> D` con costo `1 min` ($2 - 3 + 2 = 1$).

2. **Paso B — Detección parcial exacta en una red con ciclo negativo aislado (`red_ciclo_negativo_aislado.json`):**
   ```powershell
   .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ciclo_negativo_aislado.json -m floyd_warshall -q S:T -q A:D -q S:S
   ```
   - **Explicación del resultado en pantalla:**
     - `[S -> T] estado: COSTO_NO_ACOTADO`: el origen `S` entra al ciclo negativo $N_1 \to N_2 \to N_3 \to N_1$ (suma $1 - 3 + 1 = -1\text{ min}$) y desde $N_3$ alcanza a `T`. Por tanto, el costo mínimo tiende a $-\infty$.
     - `[A -> D] estado: OPTIMA_FINITA`: en la misma red y en la misma ejecución, la región $A \to C \to B \to D$ (costo `4 min`) no puede alcanzar al ciclo negativo; `FloydWarshallSolver` verifica `(_reach_neg[i] & _from_neg[j]) == 0` y entrega la ruta óptima válida y auditada.
     - `[S -> S] estado: OPTIMA_FINITA` (costo `0 min`): aunque `S` alcanza al ciclo negativo, el ciclo no puede regresar a `S` ($D[k][S] = \infty$), por lo que ir de `S` a `S` sigue teniendo costo mínimo finito `0`.

---

### 4.3 Demostración 3 — Resultado experimental clave y punto de cruce (Integrante 4, ~3.5 minutos)

**Objetivo:** Defender con datos reales medidos cuándo conviene cada enfoque y explicar la relación entre complejidad asintótica, caché por origen y memoria auxiliar.

1. **Evidencia visual:** Mostrar [`results/grafica_consultas_repetidas.png`](../results/grafica_consultas_repetidas.png) y [`results/grafica_memoria_auxiliar.png`](../results/grafica_memoria_auxiliar.png).
2. **Tres cifras clave de `results/summary_measurements.csv` para exponer al jurado:**
   - **Para 1 sola consulta (`una_consulta`) en $|V| = 50$:**
     - En densidad baja ($|E|=150$), **Dijkstra** tarda una mediana de **$0.1628\text{ ms}$** ($1,013$ operaciones; $10.90\text{ KB}$) frente a **$4.3007\text{ ms}$** de **Floyd-Warshall** ($127,653$ operaciones; $106.41\text{ KB}$): Dijkstra es **$26.4\times$ más rápido** y usa **$9.8\times$ menos memoria**.
     - En densidad alta ($|E|=980$), **Dijkstra** tarda **$0.4972\text{ ms}$** ($4,156$ operaciones; $17.28\text{ KB}$) frente a **$7.5326\text{ ms}$** de **Floyd-Warshall** ($128,484$ operaciones; $103.98\text{ KB}$): Dijkstra es **$15.1\times$ más rápido**.
   - **Para 1 origen hacia todos los destinos (`un_origen_todos`, 50 consultas desde un mismo origen) en $|V| = 50$:**
     - **Dijkstra** resuelve las 50 consultas en una sola corrida del árbol de caminos mínimos en **$0.4270\text{ ms}$** (densidad baja) y **$0.7006\text{ ms}$** (densidad alta), superando a Floyd-Warshall por **$8.5\times$ y $10.0\times$** respectivamente.
   - **Punto de cruce exacto en consultas de pares aleatorios ($k$ consultas con orígenes variados en $|V|=50$) y todos los pares:**
     - En **densidad baja**, las curvas de tiempo acumulado se cruzan en **$k \approx 33\text{ consultas}$** ($33.3$).
     - En **densidad alta**, como cada corrida de Dijkstra relaja más aristas ($|E|=980$), el cruce ocurre antes, en **$k \approx 17\text{ consultas}$** ($16.7$).
     - Al llegar a **todos los pares** en $|V|=100$ ($10,000$ consultas), en densidad baja ambos empatan prácticamente ($109.16\text{ ms}$ Dijkstra vs $108.15\text{ ms}$ Floyd-Warshall), pero en **densidad alta** ($|E|=3,960$) **Floyd-Warshall** ($132.34\text{ ms}$) supera claramente a **Dijkstra** ($231.08\text{ ms}$), además de consumir la mitad de memoria auxiliar pico ($487.30\text{ KB}$ vs $998.05\text{ KB}$) porque las dos matrices planas `n x n` en Python tienen menor sobrecarga que almacenar 100 tuplas de diccionarios `(dist, pred)` en la caché de Dijkstra.

---

### 4.4 Preguntas frecuentes de defensa (Q&A de preparación)

- **P1 (para Integrante 1):** *¿Por qué `TransportGraph` elimina los lazos $u \to u$ de `adjacency` pero los guarda en `self_loops`?*  
  **R:** Si un lazo tiene peso $w \ge 0$, recorrerlo solo añade costo no negativo a cualquier camino, por lo que nunca puede formar parte de un camino simple óptimo. En cambio, si $w < 0$, el lazo constituye por sí mismo un ciclo negativo de longitud 1. Al registrarlo en `negative_self_loop_nodes`, `DijkstraSolver` sabe que el grafo tiene pesos negativos (`ENFOQUE_INCOMPATIBLE`) y `FloydWarshallSolver` inicializa $D[u][u] = w < 0$, propagando `COSTO_NO_ACOTADO` a todo par que pase por $u$.

- **P2 (para Integrante 2):** *¿Por qué en `BinaryMinHeap` se guardan ternas `(priority, counter, item)` en lugar de pares `(priority, item)`?*  
  **R:** Porque si dos nodos tienen exactamente la misma distancia tentativa `priority`, Python compararía el segundo elemento de la tupla (`item`). Incluir un contador monótono creciente `self._counter` garantiza un desempate determinista FIFO (primero en entrar, primero en salir) en $O(1)$ sin comparar cadenas de texto y mantiene la reproducibilidad exacta del conteo de operaciones.

- **P3 (para Integrante 3):** *¿Cómo se garantiza que una ruta reportada como `OPTIMA_FINITA` realmente existe en el grafo y cuesta lo que dice?*  
  **R:** Antes de devolver cualquier `QueryResult` con estado `OPTIMA_FINITA`, el método `_make` invoca obligatoriamente a `verify_route(graph, res)`. Este auditor externo comprueba que `path[0] == origin`, `path[-1] == destination`, que cada par consecutivo `(u, v)` exista en `graph.adjacency` y que la suma de sus pesos coincida con `total_cost` con tolerancia $10^{-9}$. Incluso tenemos una prueba (`test_audit_detects_tampering`) que altera artificialmente costos y nodos para demostrar que el auditor detecta cualquier inconsistencia.

- **P4 (para Integrante 4):** *¿Cómo evitaron que el recolector de basura de Python, el costo de `tracemalloc` o la resolución del reloj contaminaran los tiempos del benchmark?*  
  **R:** Aplicamos cuatro controles en `experiments/benchmark.py`: (1) ejecutamos `gc.collect()` antes de cada corrida y deshabilitamos el GC (`gc.disable()`) durante el núcleo; (2) si la corrida de calentamiento dura menos de $1\text{ ms}$, calculamos automáticamente un tamaño de lote `batch_size = ceil(20 ms / t_warmup)` para medir ventanas de $\sim 20\text{ ms}$ con `time.perf_counter_ns` y dividir entre `batch_size`; (3) desactivamos `tracemalloc` durante las 5 repeticiones de tiempo y ejecutamos una corrida adicional exclusiva para medir el pico de memoria auxiliar (`peak - base`); y (4) reportamos la mediana junto con el rango mínimo–máximo sobre 15 corridas por familia ($3\text{ semillas} \times 5\text{ repeticiones}$).
