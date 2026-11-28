# Guía de Uso — Sistema de Consulta y Optimización de Rutas

Esta guía presenta:
- **Sección 0:** Un tutorial **desde cero absoluto** pensado para cualquier compañero o usuario que nunca haya usado una terminal ni ejecutado un programa en Python.
- **Secciones 1 a 3:** Un recorrido técnico de principio a fin con `data/instances_manual/red_ejemplo_dirigida.json`, las salidas reales en consola y CSV, la visualización en PNG, los 4 estados obligatorios (`QueryStatus`) y el catálogo completo de mensajes de error de validación.

---

## 0. Guía paso a paso desde cero (para personas sin experiencia previa)

### Paso A: Cómo abrir la ventana donde se escriben los comandos

1. Abre tu **Explorador de archivos de Windows** (la carpetita amarilla de la barra de tareas) y entra a la carpeta del proyecto.
2. Dentro de esa carpeta, **haz clic derecho en un espacio vacío** (donde no haya ningún archivo).
3. En el menú que aparece, haz clic en **"Abrir en Terminal"** (o **"Abrir ventana de PowerShell aquí"**).
4. Se abrirá una ventana negra o azul con letras y el nombre de la carpeta al final, seguido de `>`.
   * **Regla de oro:** Para usar cualquiera de los pasos de abajo, solo tienes que **copiar** la línea del recuadro gris, hacer **clic derecho** dentro de esa ventana negra/azul (para pegarla) y presionar la tecla **Enter**.
5. **Solo la primera vez en una computadora recién descargada**, pega estos dos comandos para preparar el entorno `.venv`:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

---

### Paso B: Modo Conversación / Interactivo (la forma más sencilla)

1. **Enciende el programa:**
   ```powershell
   .\.venv\Scripts\python.exe -m src.cli --interactive
   ```
   Aparecerá `Modo interactivo. Escriba 'ayuda' para ver los comandos.` y el símbolo `>`.
2. **Carga el mapa de ejemplo:**
   ```text
   cargar data/instances_manual/red_ejemplo_dirigida.json
   ```
3. **Pregunta la mejor ruta entre dos puntos (por ejemplo de A a D):**
   ```text
   consulta A D
   ```
   *(Te dirá `OPTIMA_FINITA`, `Ruta: A -> C -> B -> D` y `Costo total: 4 km`).*
4. **Pregunta cómo llegar desde A hacia TODOS los puntos del mapa:**
   ```text
   todos A
   ```
5. **Guarda el dibujo del mapa y la ruta en una imagen PNG:**
   ```text
   imagen results/mi_dibujo.png
   ```
6. **Guarda tus resultados en una tabla para Excel (CSV):**
   ```text
   exportar csv results/mi_tabla.csv
   ```
7. **Cambia de algoritmo (para mapas con números negativos):**
   ```text
   metodo floyd_warshall
   ```
8. **Sal del programa:**
   ```text
   salir
   ```

---

### Paso C: Comandos directos de una sola línea (fuera del modo interactivo)

- **Calcular ruta y crear imagen de inmediato:**
  ```powershell
  .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A -d D --image results\ejemplo_ruta.png
  ```
- **Probar un mapa con costos negativos (comparando Dijkstra vs. Floyd-Warshall):**
  ```powershell
  .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_negativa_valida.json -m dijkstra -o A -d D
  .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_negativa_valida.json -m floyd_warshall -o A -d D
  ```
- **Probar un mapa con ciclo negativo aislado (`S:T` no acotado vs. `A:D` finito):**
  ```powershell
  .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ciclo_negativo_aislado.json -m floyd_warshall -q S:T -q A:D
  ```
- **Ejecutar las 101 pruebas automáticas, regenerar las 3 gráficas o correr el benchmark:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  .\.venv\Scripts\python.exe experiments\plot_results.py
  .\.venv\Scripts\python.exe experiments\benchmark.py
  ```

---

## 1. Ejemplo completo de principio a fin

### 1.1 Archivo de entrada real (`data/instances_manual/red_ejemplo_dirigida.json`)

La red `red_ejemplo_dirigida` modela una red dirigida en kilómetros (`km`) con 5 nodos (`A`, `B`, `C`, `D` y el nodo aislado `Z`) y 5 aristas dirigidas ($A \to B = 4$, $A \to C = 1$, $C \to B = 2$, $B \to D = 1$, $C \to D = 5$).

Contenido exacto de `data/instances_manual/red_ejemplo_dirigida.json`:

```json
{
    "name":  "red_ejemplo_dirigida",
    "unit":  "km",
    "directed":  true,
    "nodes":  [
                  {
                      "id":  "A",
                      "name":  "Nodo A"
                  },
                  {
                      "id":  "B",
                      "name":  "Nodo B"
                  },
                  {
                      "id":  "C",
                      "name":  "Nodo C"
                  },
                  {
                      "id":  "D",
                      "name":  "Nodo D"
                  },
                  {
                      "id":  "Z",
                      "name":  "Nodo Z"
                  }
              ],
    "edges":  [
                  {
                      "source":  "A",
                      "target":  "B",
                      "weight":  4,
                      "bidirectional":  false
                  },
                  {
                      "source":  "A",
                      "target":  "C",
                      "weight":  1,
                      "bidirectional":  false
                  },
                  {
                      "source":  "C",
                      "target":  "B",
                      "weight":  2,
                      "bidirectional":  false
                  },
                  {
                      "source":  "B",
                      "target":  "D",
                      "weight":  1,
                      "bidirectional":  false
                  },
                  {
                      "source":  "C",
                      "target":  "D",
                      "weight":  5,
                      "bidirectional":  false
                  }
              ]
}
```

> **Equivalencia en CSV:** El repositorio incluye exactamente la misma red en `data/instances_manual/red_ejemplo_dirigida.csv` usando cabeceras `# name:`, `# unit:`, `# directed:` y la tabla `record,id,name,source,target,weight,bidirectional`.

---

### 1.2 Comando exacto ejecutado

Para consultar la ruta óptima principal `A -> D`, verificar adicionalmente en el mismo lote el nodo aislado `A -> Z` y el tramo intermedio `C -> B`, exportar los resultados a CSV y generar la visualización de la ruta en `results/ejemplo_ruta.png`:

```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A -d D -q A:Z -q C:B --export-csv results\ejemplo_consultas.csv --image results\ejemplo_ruta.png
```

Si únicamente se desea la consulta individual `A -> D` con su imagen:

```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A -d D --image results\ejemplo_ruta.png
```

---

### 1.3 Salida real en consola

Al ejecutar el comando sobre `red_ejemplo_dirigida.json`, la salida estándar muestra primero el resumen de validación e integridad estructural del grafo, seguido del resultado detallado de cada consulta con desglose de tramos, tiempos separados de preparación y consulta, operaciones, memoria auxiliar y veredicto del auditor de rutas:

```text
Red: red_ejemplo_dirigida
  Unidad de medida: km
  Tipo: dirigida
  Nodos |V| = 5; aristas |E| = 5 (originales: 5, duplicados simplificados: 0, lazos: 0)
  Pesos negativos: no
  Nodos aislados: Z
  Validación: OK (IDs únicos, aristas con nodos existentes, pesos finitos, unidad única)
Método: dijkstra | preparación: 0.0320 ms
[A -> D] estado: OPTIMA_FINITA
  Ruta: A -> C -> B -> D
  Tramos: A -> C (1 km); C -> B (2 km); B -> D (1 km)
  Costo total: 4 km
  Método: Dijkstra
  Tiempo de preparación: 0.0320 ms (una sola vez) | Tiempo de consulta: 0.0444 ms
  Operaciones: 26 | Memoria auxiliar: 840 B | Auditoría de ruta: válida
  Mensaje: Ruta de costo mínimo.
[A -> Z] estado: INALCANZABLE
  Costo total: —
  Explicación: INALCANZABLE: no existe ningún camino dirigido del origen al destino (nodo aislado o sentido de las aristas incompatible).
  Método: Dijkstra
  Tiempo de preparación: 0.0320 ms (una sola vez) | Tiempo de consulta: 0.0195 ms
  Operaciones: 1 | Memoria auxiliar: 1120 B | Auditoría de ruta: no aplica / inválida
  Mensaje: No existe ruta dirigida del origen al destino. (desde caché)
[C -> B] estado: OPTIMA_FINITA
  Ruta: C -> B
  Tramos: C -> B (2 km)
  Costo total: 2 km
  Método: Dijkstra
  Tiempo de preparación: 0.0320 ms (una sola vez) | Tiempo de consulta: 0.1383 ms
  Operaciones: 14 | Memoria auxiliar: 736 B | Auditoría de ruta: válida
  Mensaje: Ruta de costo mínimo.
Exportado: results\ejemplo_consultas.csv
Imagen generada: results\ejemplo_ruta.png
```

Observaciones clave de la ejecución:
1. **Optimalidad no trivial:** Aunque existe la arista directa $A \to B$ de costo $4\text{ km}$ (que daría $A \to B \to D = 5\text{ km}$) y la arista $C \to D$ de costo $5\text{ km}$ (que daría $A \to C \to D = 6\text{ km}$), el sistema encuentra la ruta indirecta de 3 tramos $A \to C \to B \to D$ con costo total mínimo de **$4\text{ km}$** ($1 + 2 + 1$).
2. **Reutilización de caché por origen:** En la segunda consulta (`A -> Z`), como el árbol de caminos mínimos desde el origen `A` ya fue calculado durante `A -> D`, Dijkstra responde directamente desde caché con `1` operación lógica (`Mensaje: No existe ruta dirigida del origen al destino. (desde caché)`).

---

### 1.4 Salida exportada en CSV

El archivo CSV exportado contiene exactamente las 14 columnas del contrato `EXPORT_FIELDS` definidas en `src/exporter.py`, con una fila por consulta:

```csv
origin,destination,status,path,legs_detail,total_cost,unit,method,prep_time_ms,query_time_ms,operations,aux_memory_bytes,is_valid,message
A,D,OPTIMA_FINITA,A -> C -> B -> D,A->C:1 | C->B:2 | B->D:1,4.0,km,Dijkstra,0.032,0.0444,26,840,true,Ruta de costo mínimo.
A,Z,INALCANZABLE,,,,km,Dijkstra,0.032,0.0195,1,1120,false,No existe ruta dirigida del origen al destino. (desde caché)
C,B,OPTIMA_FINITA,C -> B,C->B:2,2.0,km,Dijkstra,0.032,0.1383,14,736,true,Ruta de costo mínimo.
```

> **Regla de contrato verificada:** Solo las filas con estado `OPTIMA_FINITA` contienen valores en `path`, `legs_detail` y `total_cost`, además de `is_valid = true`. En cualquier otro estado (`INALCANZABLE`, `COSTO_NO_ACOTADO`, `ENFOQUE_INCOMPATIBLE`), los campos `path`, `legs_detail` y `total_cost` se exportan vacíos (`""` en CSV, `""`/`null` en JSON) y `is_valid` es `false`.

---

### 1.5 Visualización generada (`results/ejemplo_ruta.png`)

El archivo [`results/ejemplo_ruta.png`](../results/ejemplo_ruta.png) generado por `src/visualizer.py` muestra la disposición circular de los 5 nodos:
- **Título informativo:** `Ruta óptima A → D | costo = 4 km | Dijkstra`.
- **Ruta óptima resaltada:** Los nodos `A`, `C`, `B`, `D` aparecen con relleno rosado (`#f5b7b1`) y borde rojo intenso (`#d62728`), conectados por flechas gruesas rojas sobre los tramos `A -> C` (peso `1`), `C -> B` (peso `2`) y `B -> D` (peso `1`).
- **Aristas no utilizadas:** Los tramos subóptimos `A -> B` (`4`) y `C -> D` (`5`) se dibujan en gris (`#7f8c8d`) con trazo delgado.
- **Nodo aislado:** El nodo `Z` se distingue en gris claro (`#e5e7e9`) con contorno punteado (`--`), facilitando la inspección visual de desconexiones.

![Visualización de ejemplo: Ruta óptima A -> D en red_ejemplo_dirigida](../results/ejemplo_ruta.png)

---

## 2. Los 4 estados obligatorios de consulta (`QueryStatus`)

Toda consulta devuelve una instancia de `QueryResult` clasificada en uno de los 4 estados exhaustivos y mutuamente excluyentes definidos en `src/models.py`:

| Estado (`QueryStatus`) | Condición matemática y algorítmica | Valores en `QueryResult` (`path`, `legs`, `total_cost`, `is_valid`) | Explicación en CLI (`src/cli.py`) y ejemplo reproducible |
|---|---|---|---|
| **`OPTIMA_FINITA`** | Existe al menos un camino dirigido de `origin` a `destination` y ningún camino entre ellos puede pasar por un ciclo de costo total negativo. Incluye el caso `origin == destination` (costo `0.0`, 0 tramos) cuando el nodo no alcanza ni pertenece a un ciclo negativo que regrese a él. | `path`: `list[str]` no vacía (`[origin, ..., destination]`)<br>`legs`: `list[RouteLeg]` (vacía solo si `origin == destination`)<br>`total_cost`: `float` finito<br>`is_valid`: `True` (verificado por `verify_route`) | Muestra ruta completa, desglose de tramos y costo con unidad.<br>**Ejemplo:** `python -m src.cli data/instances_manual/red_ejemplo_dirigida.json -o A -d D` $\to$ `A -> C -> B -> D` (`4 km`). |
| **`INALCANZABLE`** | No existe ningún camino dirigido desde `origin` hasta `destination` en el grafo (por ejemplo, hacia/desde un nodo aislado o en contra del sentido de aristas unidireccionales). | `path`: `None` (exportado como `""`)<br>`legs`: `[]`<br>`total_cost`: `None`<br>`is_valid`: `False` | `INALCANZABLE: no existe ningún camino dirigido del origen al destino (nodo aislado o sentido de las aristas incompatible).`<br>**Ejemplo:** `python -m src.cli data/instances_manual/red_ejemplo_dirigida.json -o A -d Z`. |
| **`COSTO_NO_ACOTADO`** | Existe al menos un nodo $k$ con ciclo negativo ($D[k][k] < -10^{-12}$) tal que `origin` puede alcanzar a $k$ ($D[\text{origin}][k] < \infty$) y $k$ puede alcanzar a `destination` ($D[k][\text{destination}] < \infty$). El costo mínimo tiende a $-\infty$. | `path`: `None` (exportado como `""`)<br>`legs`: `[]`<br>`total_cost`: `None`<br>`is_valid`: `False` | `COSTO_NO_ACOTADO: el destino se alcanza pasando por un ciclo de costo total negativo; recorrerlo repetidamente reduce el costo sin límite (−∞), por lo que no hay mínimo finito.`<br>**Ejemplo:** `python -m src.cli data/instances_manual/red_ciclo_negativo_aislado.json -m floyd_warshall -o S -d T` (mientras que `-o A -d D` en esa misma red devuelve `OPTIMA_FINITA` con costo `4 min`). |
| **`ENFOQUE_INCOMPATIBLE`** | El algoritmo seleccionado no cumple las precondiciones teóricas de la instancia: se invocó `DijkstraSolver` sobre una red que contiene al menos una arista o lazo con peso negativo ($w < 0$). | `path`: `None` (exportado como `""`)<br>`legs`: `[]`<br>`total_cost`: `None`<br>`is_valid`: `False` | `ENFOQUE_INCOMPATIBLE: Dijkstra solo es correcto con pesos no negativos y esta red tiene pesos negativos. Cambie a --method floyd_warshall.`<br>**Ejemplo:** `python -m src.cli data/instances_manual/red_negativa_valida.json -m dijkstra -o A -d D`. |

---

## 3. Catálogo completo de mensajes de error de validación y ejecución

El sistema aplica validación defensiva en tres capas: **Entrada/Salida (`DataFormatError` en `src/data_io.py`)**, **Estructura del Grafo (`GraphError` en `src/graph.py`)** y **Parámetros de Uso/CLI (`ValueError` en `src/cli.py` y `src/visualizer.py`)**. Cuando ocurre cualquiera de estos errores en la CLI, el programa imprime `Error: <mensaje>` en `stderr` y termina con código de salida `2`.

### 3.1 Errores de validación de archivos e instancias (`DataFormatError`)

| Categoría / Condición | Origen (`src/data_io.py`) | Mensaje exacto generado | Causa y cómo corregirlo |
|---|---|---|---|
| **Archivo inexistente** | `load_network` | `Archivo no encontrado: <ruta>` | La ruta proporcionada no existe o no es un archivo regular. Verifique la ruta relativa o absoluta. |
| **Extensión no soportada** | `load_network` | `<archivo>: extensión no soportada '<ext>' (use .json o .csv)` | Solo se admiten archivos `.json` y `.csv`. |
| **Sintaxis JSON corrupta** | `load_json` | `<archivo>: JSON inválido (<detalle json.JSONDecodeError>)` | El archivo JSON tiene errores de sintaxis (comas faltantes, llaves sin cerrar o literales inválidos). |
| **Raíz JSON no es objeto** | `load_json` | `<archivo>: la raíz debe ser un objeto JSON` | El JSON raíz debe ser un diccionario `{...}`, no una lista `[...]` ni un escalar. |
| **Unidad faltante o vacía** | `_parse_unit` | `<archivo>: falta la unidad ('unit') de la instancia` | Falta la clave `"unit"` en el JSON o la línea `# unit: <unidad>` en la cabecera del CSV. |
| **Unidad no es texto** | `_parse_unit` | `<archivo>: 'unit' debe ser texto, se recibió <valor>` | El campo `"unit"` en JSON tiene un tipo distinto de `str` (por ejemplo, un número o lista). |
| **Unidad desconocida** | `UnitType.parse` | `<archivo>: Unidad desconocida '<valor>'. Valores válidos: km, min, h, MXN, USD` | Se especificó una unidad fuera del catálogo permitido (`km`, `min`, `h`, `MXN`, `USD`). |
| **Unidades mezcladas en arista** | `load_json` | `<archivo>: arista #<i>: unidad '<u_arista>' distinta de la unidad de la instancia '<u_red>'; no se permiten unidades mezcladas` | Una arista declaró un campo `"unit"` diferente al de la red. Todas las aristas deben compartir la misma unidad global. |
| **Campo booleano inválido** | `_parse_bool` | `<donde>: se esperaba booleano (true/false), se recibió <valor>` | Los campos `directed` o `bidirectional` contienen un valor distinto de `true`/`false`. |
| **Falta lista `nodes`** | `load_json` | `<archivo>: falta la lista 'nodes'` | El objeto JSON no incluye la clave `"nodes"` o su valor no es una lista. |
| **Falta lista `edges`** | `load_json` | `<archivo>: falta la lista 'edges'` | El objeto JSON no incluye la clave `"edges"` o su valor no es una lista. |
| **Elemento de `nodes` no es objeto** | `load_json` | `<archivo>: nodo #<i> debe ser un objeto` | Cada elemento de `"nodes"` debe ser un diccionario `{"id": ..., "name": ...}`. |
| **ID de nodo vacío o no texto** | `_parse_id` | `<donde>: ID de nodo debe ser texto no vacío, se recibió <valor>` | El `id`, `source` o `target` falta, es `null`, no es `str` o solo contiene espacios en blanco. |
| **Nombre de nodo no es texto** | `load_json` | `<archivo>: nodo #<i>: 'name' debe ser texto` | El campo `"name"` de un nodo no es una cadena de texto. |
| **ID de nodo duplicado** | `validate_network` | `<archivo>: ID de nodo duplicado '<id>'` | Dos o más nodos comparten el mismo `id`. Los identificadores de nodos deben ser únicos. |
| **Elemento de `edges` no es objeto** | `load_json` | `<archivo>: arista #<i> debe ser un objeto` | Cada elemento de `"edges"` en JSON debe ser un diccionario. |
| **Campo obligatorio faltante en arista** | `load_json` | `<archivo>: arista #<i>: falta el campo '<source\|target\|weight>'` | Una arista en JSON no tiene `"source"`, `"target"` o `"weight"`. |
| **Arista referencia nodo inexistente** | `validate_network` | `<archivo>: arista #<i> ('<u>'->'<v>') referencia nodo inexistente '<nodo>'` | El nodo `source` o `target` de una arista no fue declarado previamente en la lista de nodos. |
| **Peso booleano** | `_parse_weight` | `<donde>: peso no numérico (booleano <True\|False>)` | En Python `bool` es subclase de `int`; el validador rechaza explícitamente booleanos como pesos. |
| **Peso no numérico** | `_parse_weight` | `<donde>: peso no numérico <valor>` | El peso no puede convertirse a `float` (por ejemplo, `"abc"`, `null` o un objeto). |
| **Peso no finito (`NaN`, `Inf`, `-Inf`)** | `_parse_weight` | `<donde>: peso no finito (<valor>); NaN/Inf no permitidos` | Se rechazó un peso `NaN`, `Infinity` o `-Infinity` (tanto en literal JSON como en texto CSV/JSON). |
| **Campo `metadata` inválido** | `load_json` | `<archivo>: 'metadata' debe ser un objeto` | Si se incluye `"metadata"`, debe ser un diccionario JSON. |
| **CSV vacío** | `load_csv` | `<archivo>: CSV sin cabecera ni filas` | El archivo CSV está vacío o solo contiene comentarios `#`. |
| **Columnas faltantes en CSV** | `load_csv` | `<archivo>: faltan columnas [<lista_columnas>]` | La cabecera del CSV debe incluir `record,id,name,source,target,weight,bidirectional`. |
| **Peso faltante en fila CSV** | `load_csv` | `<archivo>: fila <n>: peso faltante` | Una fila con `record = edge` tiene la columna `weight` vacía. |
| **Tipo de registro CSV inválido** | `load_csv` | `<archivo>: fila <n>: 'record' debe ser 'node' o 'edge', no '<valor>'` | La columna `record` contiene un valor distinto de `node` o `edge`. |

---

### 3.2 Errores de construcción y consulta del grafo (`GraphError` y `ValueError`)

| Categoría / Condición | Origen | Mensaje exacto generado | Causa y cómo corregirlo |
|---|---|---|---|
| **Consulta con nodo inexistente** | `ShortestPathSolver._check_nodes` / `TransportGraph.neighbors` | `Nodo inexistente: '<id>'` | El nodo de origen o destino solicitado en la consulta (`-o`, `-d` o `-q`) no existe en la red cargada. |
| **Inserción programática de nodo duplicado** | `TransportGraph.add_node` | `ID de nodo duplicado: '<id>'` | Se intentó insertar dos veces el mismo `node_id` en `TransportGraph`. |
| **Inserción programática de arista con nodo inexistente** | `TransportGraph.add_edge` | `Arista '<u>'->'<v>' referencia nodo inexistente '<endpoint>'` | Se llamó a `add_edge` antes de registrar ambos extremos con `add_node`. |
| **Inserción programática de peso inválido** | `TransportGraph.add_edge` | `Peso no numérico en '<u>'->'<v>': <w>` / `Peso no finito en '<u>'->'<v>': <w>` | Validación directa en `TransportGraph.add_edge`. |
| **Sin archivo ni modo interactivo** | `cli.run` | `Indique un archivo de red o use --interactive.` | Se ejecutó `python -m src.cli` sin argumentos. |
| **Destino sin origen en CLI** | `cli.run` | `--destination requiere --origin.` | Se pasó `-d DESTINO` sin especificar `-o ORIGEN`. |
| **Formato de par inválido en `-q` / `multiple`** | `cli.parse_pair` | `Consulta inválida '<texto>'; use ORIGEN:DESTINO (p. ej. A:D)` | El argumento de `-q` no contiene `:`, `->` ni `,` con ambos extremos no vacíos. |
| **Método desconocido en sesión interactiva** | `Session.set_method` | `Método desconocido '<m>'. Opciones: dijkstra, floyd_warshall` | Se escribió un nombre de algoritmo no válido en el comando `metodo`. |
| **Operación sin red cargada** | `Session._need_solver` / `Session.image` | `No hay red cargada. Cargue un archivo CSV o JSON primero.` / `No hay red cargada.` | En modo interactivo se intentó consultar o graficar antes de ejecutar `cargar <archivo>`. |
| **Exportación sin consultas previas** | `Session.export` | `No hay resultados que exportar; ejecute una consulta primero.` | Se solicitó `--export-csv`/`--export-json` o el comando `exportar` sin haber ejecutado ninguna consulta. |
| **Red vacía al dibujar** | `visualizer.draw_network` | `La red no tiene nodos que dibujar.` | Se intentó dibujar un `TransportGraph` con 0 nodos. |
| **Red supera el límite del visualizador (`> 20` nodos)** | `visualizer.draw_network` / `cli.run` | `La red tiene <N> nodos; el visualizador solo admite hasta 20.` (o en CLI: `Aviso: la red tiene más de 20 nodos; no se genera imagen.`) | El visualizador circular está acotado a $|V| \le 20$ para garantizar legibilidad de etiquetas y flechas. |
