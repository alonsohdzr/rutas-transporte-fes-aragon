# SPEC.md — Rutas de costo mínimo en redes de transporte

Documento autocontenido: un chat nuevo debe poder continuar el proyecto leyendo solo este archivo.

## 1. Reglas globales
- Python 3.11+ (entorno `.venv`; se verificó con 3.14). Solo librería estándar + `pytest` + `matplotlib`.
- **Prohibido** `networkx`, `igraph`, `scipy` y cualquier librería de grafos/rutas.
- Todo código completo, con type hints y dataclasses; sin `TODO` ni datos simulados.
- Respuestas finales concisas; no explicar código línea por línea.
- Ejecutar con `.\.venv\Scripts\python.exe` desde la raíz (`python -m src.generators`, `pytest`).

## 2. Arquitectura
```
SPEC.md  requirements.txt  .gitignore  .venv/
src/
  __init__.py
  models.py      # QueryStatus, UnitType, Node, Edge, Network, RouteLeg, QueryResult        [Fase 1]
  graph.py       # TransportGraph, GraphError                                                [Fase 1]
  data_io.py     # load_json/load_csv/load_network/load_graph, save_json/save_csv, DataFormatError [Fase 1]
  generators.py  # generate_nonnegative, generate_negative_small, generate_suite             [Fase 1]
  heap.py        # BinaryMinHeap propio                                                      [Fase 2]
  solvers.py     # DijkstraSolver, FloydWarshallSolver, auditor de rutas, métricas           [Fase 2]
  cli.py, exporter.py, visualizer.py                                                         [Fase 3]
  experiments.py                                                                             [Fase 4]
data/instances_manual/      # instancias manuales reales (Fase 1)
data/instances_generated/   # instancias generadas + manifest.json (Fase 1)
scripts/verificar_fase1.py
tests/                      # pytest (Fase 3)
results/                    # CSV/JSON/gráficas experimentales (Fase 4)
docs/                       # guia_uso.md, informe_tecnico.md, bitacora (Fase 5)
```

### Modelos (`src/models.py`)
- `QueryStatus(str, Enum)`, `UnitType(str, Enum)`: `km, min, h, MXN, USD` (`UnitType.parse`).
- `Node(id, name)`, `Edge(source, target, weight, bidirectional=False)` (frozen).
- `Network(name, unit, directed, nodes, edges, metadata)`: instancia tal como se lee/genera.
- `RouteLeg(origin, destination, cost)`.

### Grafo (`src/graph.py`) — `TransportGraph`
- `from_network(network)`, `add_node(id, name)`, `add_edge(u, v, w, bidirectional=False)`.
- Nodos aislados permitidos. `directed=False` expande toda arista en ambos sentidos; en grafos dirigidos solo si `bidirectional=True`.
- `raw_edges`: **todas** las aristas originales, sin modificar. `adjacency`: `u -> {v: peso}` tras expansión y simplificación.
- Duplicados `(u,v)`: se conserva el menor peso; `duplicates_simplified` cuenta cuántas aristas expandidas se descartaron.
- Lazos `u->u`: no entran en `adjacency` (se guardan en `self_loops`). Peso ≥ 0 no mejora un camino simple; peso < 0 es ciclo negativo inmediato (`negative_self_loop_nodes`).
- |V| = `num_nodes`; |E| = `num_edges` (simplificadas, sin lazos); `num_raw_edges`, `expanded_edge_count`.

### Entrada/salida (`src/data_io.py`)
- JSON: `{name, unit, directed, nodes:[{id,name}], edges:[{source,target,weight,bidirectional}], metadata?}`.
- CSV (un archivo): líneas `# name:`, `# unit:`, `# directed:` + columnas `record,id,name,source,target,weight,bidirectional` (`record` = `node`|`edge`).
- Validación estricta con `DataFormatError`: unidad faltante/desconocida, unidad por arista distinta (no se mezclan unidades), IDs duplicados, nodos inexistentes en aristas, pesos no numéricos o no finitos (`NaN`, `Inf`, `-Inf`), campos faltantes.

### Generadores (`src/generators.py`)
- Siempre `random.Random(seed)`; guardan JSON en disco y `manifest.json` con |V|, |E| y |E| crudas reales.
- No negativas: 20/50/100 nodos × densidad `baja` (|E|=3|V|) y `alta` (40 % de pares ordenados); pesos enteros 1–100; anillo que asegura conectividad fuerte; unidad `km`.
- Negativas pequeñas: 8/12/15 nodos, 3|V| aristas, unidad `min`; sin ciclo negativo (técnica de potenciales) o con un ciclo negativo de 3–4 nodos; verificado internamente.
- Semillas por defecto: 1, 2, 3. Comando: `python -m src.generators --output data/instances_generated`.

## 3. Estados obligatorios (`QueryStatus`)
| Estado | Significado |
|---|---|
| `OPTIMA_FINITA` | Existe ruta; costo mínimo finito y ruta reconstruida. |
| `INALCANZABLE` | No hay ruta de origen a destino. |
| `COSTO_NO_ACOTADO` | Destino alcanzable desde origen a través de un ciclo negativo alcanzable (costo −∞). |
| `ENFOQUE_INCOMPATIBLE` | El algoritmo no admite la instancia (p. ej. Dijkstra con pesos negativos). |

## 4. Contrato `QueryResult`
Campos exactos: `origin: str`, `destination: str`, `status: QueryStatus`, `path: list[str]`, `legs: list[RouteLeg]`, `total_cost: float | None`, `unit: UnitType`, `method: str`, `prep_time_ms: float`, `query_time_ms: float`, `operations: int`, `aux_memory_bytes: int`, `is_valid: bool`, `message: str`.
Reglas: solo `OPTIMA_FINITA` tiene `path`/`legs`/`total_cost` no vacíos; en los demás estados `path=[]`, `legs=[]`, `total_cost=None`. `is_valid` lo fija el auditor (la suma de `legs` coincide con `total_cost` y cada tramo existe en el grafo con su peso mínimo). Origen = destino con costo 0 es `OPTIMA_FINITA` salvo ciclo negativo alcanzable (`COSTO_NO_ACOTADO`).

## 5. Fases
1. **Fase 1 (COMPLETA):** SPEC, entorno, modelos, grafo, E/S, generadores, instancias manuales.
2. **Fase 2:** `DijkstraSolver` con `BinaryMinHeap` propio; `FloydWarshallSolver` con detección parcial exacta de ciclos negativos (solo los pares afectados son `COSTO_NO_ACOTADO`; el resto sigue siendo finito); auditor de rutas; métricas de tiempo y memoria auxiliar.
3. **Fase 3:** CLI unificada, exportador CSV/JSON, visualizador `matplotlib` para red pequeña, suite `pytest` de la matriz mínima de aceptación.
4. **Fase 4:** Protocolo experimental: calentamiento + 5 repeticiones, 3 semillas, timeout 30 s, lotes sub-milisegundo, memoria auxiliar con `tracemalloc`; gráficas reproducibles.
5. **Fase 5:** `README.md`, `docs/guia_uso.md`, plantilla de bitácora, `docs/informe_tecnico.md` con resultados reales medidos.

## 6. Instancias manuales (`data/instances_manual/`)
| Archivo | Contenido y resultado verificable |
|---|---|
| `red_ejemplo_dirigida.json/.csv` | A→B=4, A→C=1, C→B=2, B→D=1, C→D=5, nodo aislado Z. Mínimo A→D = A→C→B→D = 4 km. Z inalcanzable. |
| `red_empates.json` | A→B=2, A→C=2, B→D=3, C→D=3, D→E=1. A→D = 5 por A-B-D y A-C-D (empate); A→E = 6. |
| `red_unidireccional.json` | P→Q=3, Q→R=2, R↔T=1 (bidireccional). P→R=5; Q→P inalcanzable; T→R=1. |
| `red_negativa_valida.json` (min) | A→B=4, A→C=2, C→B=−3, B→D=2, C→D=5, D→E=−1. A→D = A-C-B-D = 1; A→E = 0. Sin ciclos negativos. |
| `red_ciclo_negativo_aislado.json` (min) | Ciclo N1→N2→N3→N1 = 1−3+1 = −1; S→N1=2, N3→T=1: desde S los nodos N1,N2,N3,T son `COSTO_NO_ACOTADO`. Región aparte A→B=3, A→C=1, C→B=1, B→D=2: A→D = 4 (A-C-B-D), independiente del ciclo. |
| `red_casos_especiales.json` | Pesos 0 (A→B, B→C), duplicados A→D=7/4/6 (se conserva 4; 2 simplificadas), lazo positivo C→C=2 (ignorado), lazo negativo en nodo aislado L→L=−1 (ciclo negativo inmediato solo para L). A→C = 0; A→D = min(4, 0+1)=1; A→E = 4. |
