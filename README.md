# Consulta y Optimización de Rutas en una Red de Transporte

Sistema modular en Python para el modelado, validación estricta, consulta y evaluación experimental de rutas de costo mínimo en redes de transporte ponderadas (dirigidas, no dirigidas o mixtas). Implementa desde cero —sin librerías externas de grafos— dos enfoques algorítmicos complementarios:

1. **Dijkstra con cola de prioridad binaria propia (`BinaryMinHeap`) y caché por origen** (`src/algorithms.py`): óptimo para costos no negativos ($\ge 0$), consultas puntuales $(s, t)$, consultas de un origen a todos los destinos $(s \to V)$ y lotes moderados de consultas sobre redes dispersas o densas.
2. **Floyd-Warshall con programación dinámica matricial y detección parcial exacta de ciclos negativos** (`src/algorithms.py`): resuelve todos los pares $(V \times V)$, admite pesos negativos (bonificaciones, subsidios o recuperación energética) y discrimina mediante máscaras de bits qué pares específicos $(u, v)$ tienen costo no acotado ($-\infty$, estado `COSTO_NO_ACOTADO`) sin invalidar las rutas finitas óptimas (`OPTIMA_FINITA`) en regiones independientes de la misma red.

---

## 0. Guía Rápida Paso a Paso (Para quienes empiezan desde cero)

Si nunca has usado una terminal o un programa en Python, sigue estos pasos para ejecutar el proyecto en tu computadora:

### Parte A: Cómo abrir la ventana donde se escriben los comandos (y preparar el programa la primera vez)

1. Descarga o clona este repositorio en tu computadora y abre la carpeta del proyecto en el **Explorador de archivos de Windows**.
2. Dentro de la carpeta del proyecto, **haz clic derecho en un espacio vacío** (donde no haya ningún archivo).
3. En el menú que aparece, haz clic en **"Abrir en Terminal"** (o **"Abrir ventana de PowerShell aquí"**).
4. Se abrirá una ventana negra o azul con letras y el nombre de la carpeta al final, seguido de `>`.
   * **Regla de oro:** Para usar cualquiera de los pasos de abajo, solo tienes que **copiar** la línea del recuadro gris, hacer **clic derecho** dentro de esa ventana negra/azul (para pegarla) y presionar la tecla **Enter**.
5. **Solo la primera vez que descargues el repositorio en una computadora nueva**, copia y pega estos dos comandos para preparar el programa (crea la carpeta `.venv` e instala las librerías necesarias):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

---

### Parte B: La forma más fácil de usar el programa (Modo Conversación / Interactivo)

En este modo el programa te va esperando y tú le vas pidiendo cosas una por una.

#### 1. Enciende el programa
Copia, pega en la ventana de la terminal y presiona **Enter**:
```powershell
.\.venv\Scripts\python.exe -m src.cli --interactive
```
Verás que aparece este mensaje:
`Modo interactivo. Escriba 'ayuda' para ver los comandos.`
`>`

A partir de aquí, escribe una por una las siguientes órdenes (presionando **Enter** después de cada una):

#### 2. Carga un mapa (red de transporte)
```text
cargar data/instances_manual/red_ejemplo_dirigida.json
```
*¿Qué hace?* Abre el mapa de ejemplo, revisa que no tenga errores y te dice cuántas estaciones (nodos) y caminos (aristas) tiene.

#### 3. Pregunta cuál es la ruta más barata o corta entre dos puntos
Por ejemplo, para ir del punto **A** al punto **D**:
```text
consulta A D
```
*¿Qué te responde?*
- Te dice `estado: OPTIMA_FINITA` (significa que sí encontró la mejor ruta).
- Te muestra el camino paso a paso: `Ruta: A -> C -> B -> D`.
- Te muestra cuánto mide cada tramo y el total: `Costo total: 4 km`.

#### 4. Pregunta cómo llegar desde A hacia TODOS los puntos del mapa
```text
todos A
```
*¿Qué te responde?* Una lista con el camino más corto desde `A` hacia `A`, `B`, `C`, `D` y `Z` (te dirá que `Z` es `INALCANZABLE` porque es un punto desconectado).

#### 5. Guarda el dibujo del mapa y la ruta en una imagen
```text
imagen results/mi_dibujo.png
```
*¿Qué hace?* Crea una imagen llamada `mi_dibujo.png` dentro de la carpeta `results`. Si vas a tu carpeta `results` y le das doble clic a `mi_dibujo.png`, verás los circulitos de las estaciones y la mejor ruta pintada con flechas rojas.

#### 6. Guarda los resultados en un archivo para Excel (CSV)
```text
exportar csv results/mi_tabla.csv
```
*¿Qué hace?* Crea el archivo `mi_tabla.csv` en la carpeta `results`, que puedes abrir con Excel para ver todas tus consultas acomodadas en columnas.

#### 7. Cambia de algoritmo (si tu mapa tiene descuentos o costos negativos)
El programa tiene dos "motores" (algoritmos):
- **Dijkstra** (el que viene puesto al inicio: muy rápido, pero no acepta números negativos).
- **Floyd-Warshall** (acepta números negativos y detecta trampas o ciclos infinitos).

Para cambiar a Floyd-Warshall, escribe:
```text
metodo floyd_warshall
```

#### 8. Sal del programa
Cuando termines, escribe:
```text
salir
```

---

### Parte C: Comandos directos (para hacerlo todo en un solo paso sin entrar al modo conversación)

Desde la ventana normal de la terminal (fuera de `salir`), puedes pegar cualquiera de estos comandos listos para usar:

#### Opción 1: Calcular una ruta y crear su imagen de inmediato
```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A -d D --image results\ejemplo_ruta.png
```
*(Aquí `-o A` significa "origen A", `-d D` significa "destino D", y `--image` guarda el dibujo).*

#### Opción 2: Probar un mapa con costos negativos (para mostrar en clase)
1. Si lo intentas con **Dijkstra**, el programa te avisa que ese método no sirve para números negativos (`ENFOQUE_INCOMPATIBLE`):
   ```powershell
   .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_negativa_valida.json -m dijkstra -o A -d D
   ```
2. Si lo pides con **Floyd-Warshall** (`-m floyd_warshall`), sí lo resuelve (`Costo total: 1 min`):
   ```powershell
   .\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_negativa_valida.json -m floyd_warshall -o A -d D
   ```

#### Opción 3: Probar qué pasa cuando hay un "ciclo negativo" (un bucle donde el costo baja infinitamente)
```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ciclo_negativo_aislado.json -m floyd_warshall -q S:T -q A:D
```
- Para ir de **S a T** (`S:T`), el camino pasa por un bucle negativo, así que el programa te avisa `COSTO_NO_ACOTADO`.
- Para ir de **A a D** (`A:D`) en ese mismo mapa, como esa zona está lejos del bucle negativo, sí te calcula la ruta normal (`OPTIMA_FINITA`, `4 min`).

---

### Parte D: Tres comandos de verificación (por si el profesor los pide)

1. **Para comprobar que las 101 pruebas automáticas del sistema pasan sin errores:**
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -v
   ```
   *(Al final verás en letras verdes: `101 passed`).*

2. **Para volver a crear las 3 gráficas del informe técnico (tarda 2 segundos):**
   ```powershell
   .\.venv\Scripts\python.exe experiments\plot_results.py
   ```
   *(Las gráficas están en la carpeta `results`: `grafica_tamano_conectividad.png`, `grafica_consultas_repetidas.png` y `grafica_memoria_auxiliar.png`).*

3. **Para volver a correr todos los experimentos desde cero (tarda ~2 minutos):**
   ```powershell
   .\.venv\Scripts\python.exe experiments\benchmark.py
   ```

---

### Parte E: ¿Dónde está cada documento para leer o entregar?

- **`README.md`**: Portada y guía general del proyecto.
- **Carpeta `docs/`**:
  - **[`docs/guia_uso.md`](docs/guia_uso.md)**: Manual detallado con ejemplos desde cero y explicación de todos los mensajes de error.
  - **[`docs/informe_tecnico.md`](docs/informe_tecnico.md)**: El reporte escrito completo con teoría, tablas y explicación de las gráficas.
  - **[`docs/bitacora_equipo.md`](docs/bitacora_equipo.md)**: La bitácora donde solo deben poner los nombres y números de cuenta de los 4 integrantes, y donde viene el guion de qué decir en la exposición.
- **Carpeta `results/`**: Todas las imágenes `.png` (las 3 gráficas y el dibujo de ejemplo) y las tablas `.csv` de los experimentos.

---

## 1. Requisitos y versiones exactas

El proyecto utiliza exclusivamente la librería estándar de Python más `pytest` (pruebas automatizadas) y `matplotlib` (visualización de redes de hasta 20 nodos y generación de gráficas experimentales). **Está prohibido y verificado que no se utiliza `networkx`, `igraph`, `scipy` ni ninguna librería externa de grafos o rutas.**

Entorno de referencia verificado (`results/experiment_metadata.json`):

| Componente | Versión / Especificación verificada |
|---|---|
| **Python** | `3.14.5` (compatible con Python `3.11+`, CPython 64 bits) |
| **Sistema Operativo** | Windows 11 (`Windows-11-10.0.26200-SP0`, AMD64) |
| **Procesador de referencia** | Intel(R) Core(TM) Ultra 5 235U (14 núcleos lógicos) |
| **`pytest`** | `9.2.0` (`iniconfig 2.3.1`, `pluggy 1.7.0`, `Pygments 2.21.0`, `colorama 0.4.6`) |
| **`matplotlib`** | `3.11.2` (`numpy 2.5.5`, `pillow 13.0.0`, `contourpy 1.4.0`, `cycler 0.12.1`, `fonttools 4.69.1`, `kiwisolver 1.5.1`, `pyparsing 3.3.3`, `python-dateutil 4.0.0`) |
| **`pip` / `packaging`** | `pip 26.1.1` / `packaging 26.4` |

---

## 2. Instalación paso a paso

Ejecute los siguientes comandos desde la raíz del repositorio:

### En Windows (PowerShell)
```powershell
# 1. Crear el entorno virtual local (si no existe)
python -m venv .venv

# 2. Actualizar pip e instalar las únicas dos dependencias externas (pytest y matplotlib)
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Verificar versiones instaladas
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pytest --version
```

### En Linux / macOS (Bash)
```bash
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt
```

> **Nota para Windows:** Todos los comandos siguientes se ejecutan desde la raíz del repositorio invocando directamente `.\.venv\Scripts\python.exe` para garantizar el uso del entorno virtual `.venv` sin depender de la política de ejecución de scripts de PowerShell.

---

## 3. Estructura del proyecto

```text
.
├── SPEC.md                          # Especificación técnica y contrato de arquitectura
├── README.md                        # Este documento (instalación, estructura y comandos)
├── requirements.txt                 # Dependencias externas permitidas (pytest, matplotlib)
├── pytest.ini                       # Configuración de ejecución de pruebas
├── src/                             # Código fuente principal (sin librerías de grafos)
│   ├── __init__.py                  # Exportación pública del paquete src
│   ├── models.py                    # Enums (QueryStatus, UnitType) y dataclasses (Node, Edge, Network, RouteLeg, QueryResult)
│   ├── graph.py                     # TransportGraph, GraphError, simplificación de duplicados y separación de lazos
│   ├── data_io.py                   # Carga/guardado JSON y CSV con validación estricta (DataFormatError)
│   ├── generators.py                # Generadores deterministas con semilla (no negativas y negativas con/sin ciclo)
│   ├── algorithms.py                # BinaryMinHeap propio, DijkstraSolver, FloydWarshallSolver y auditor verify_route
│   ├── exporter.py                  # Exportación tabular y estructurada (CSV/JSON) de QueryResult
│   ├── visualizer.py                # Dibujo de redes pequeñas (<= 20 nodos) con matplotlib puro
│   └── cli.py                       # Interfaz de línea de comandos (argumentos y modo interactivo)
├── data/
│   ├── instances_manual/            # 6 redes manuales diseñadas para casos normales, fronteras y patológicos (JSON y CSV)
│   ├── instances_generated/         # 36 instancias generadas por defecto (semillas 1, 2, 3) + manifest.json
│   └── instances_exp/               # 42 instancias experimentales exactas (semillas 42, 137, 2026 + manuales) y lotes de consultas
├── experiments/
│   ├── benchmark.py                 # Protocolo experimental completo (4 bloques, subprocesos con timeout, perf_counter_ns y tracemalloc)
│   └── plot_results.py              # Generación reproducible de gráficas desde results/summary_measurements.csv
├── results/
│   ├── experiment_metadata.json     # Metadatos del entorno, hardware, reloj, protocolo y conteo de ejecuciones
│   ├── raw_measurements.csv         # 1,500 filas crudas (250 configuraciones x [1 calentamiento + 5 repeticiones])
│   ├── summary_measurements.csv     # 322 filas agregadas por instancia y a través de todas las semillas (mediana, mín, máx)
│   ├── ejemplo_ruta.png             # Visualización de la ruta óptima A -> C -> B -> D (4 km) en red_ejemplo_dirigida
│   ├── grafica_tamano_conectividad.png
│   ├── grafica_consultas_repetidas.png
│   └── grafica_memoria_auxiliar.png
├── scripts/
│   └── verificar_fase1.py           # Script de verificación rápida de carga, grafo y generadores
├── tests/
│   ├── test_validation.py           # Pruebas de validación de formato, errores descriptivos, duplicados y lazos
│   ├── test_algorithms.py           # Equivalencia Dijkstra vs Floyd-Warshall en 60 grafos aleatorios, caché y auditoría
│   └── test_acceptance.py           # Matriz mínima de aceptación, exportación CSV/JSON, visualización PNG y CLI
└── docs/
    ├── guia_uso.md                  # Guía de uso paso a paso con salidas reales, estados y catálogo de errores
    ├── bitacora_equipo.md           # Bitácora del equipo (4 integrantes), sesiones, PRs y guion de defensa
    └── informe_tecnico.md           # Informe técnico completo con análisis teórico y resultados experimentales reales
```

---

## 4. Comandos exactos de ejecución

### 4.1 Ejecutar la CLI (`src.cli`)

#### A) Consulta individual (origen a destino)
Calcula la ruta óptima de `A` a `D` en `red_ejemplo_dirigida.json` con Dijkstra (método por defecto) o Floyd-Warshall:
```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A -d D
```
Con Floyd-Warshall:
```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -m floyd_warshall -o A -d D
```

#### B) Consulta 1-a-todos (un origen hacia todos los nodos de la red)
Si se especifica `-o` (`--origin`) y se omite `-d` (`--destination`), calcula y muestra las rutas desde ese origen hacia todos los nodos $v \in V$:
```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A
```

#### C) Consulta por lote (múltiples pares sobre la misma red cargada una sola vez) y exportación
Permite encadenar múltiples banderas `-q ORIGEN:DESTINO` (también acepta `A->D` o `A,D`) y exportar todas las consultas a CSV y/o JSON:
```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -q A:D -q A:Z -q C:B --export-csv results\lote_ejemplo.csv --export-json results\lote_ejemplo.json
```

#### D) Visualización gráfica de la red y la ruta óptima (`<= 20` nodos)
Genera el diagrama PNG de la red resaltando en rojo los nodos y aristas de la ruta óptima, y distinguiendo con borde punteado gris los nodos aislados:
```powershell
.\.venv\Scripts\python.exe -m src.cli data\instances_manual\red_ejemplo_dirigida.json -o A -d D --image results\ejemplo_ruta.png
```

#### E) Modo interactivo (sesión persistente en consola)
Permite cargar archivos `.json` o `.csv`, alternar entre `dijkstra` y `floyd_warshall`, lanzar consultas individuales (`consulta A D`), de un origen a todos (`todos A`), por lote (`multiple A:D C:B`), exportar resultados y generar imágenes sin recargar el archivo:
```powershell
.\.venv\Scripts\python.exe -m src.cli --interactive
```

---

### 4.2 Ejecutar la suite de pruebas (`pytest -v`)

Ejecuta las **101 pruebas automatizadas** que cubren validación de entrada, preservación de aristas originales, simplificación de duplicados, manejo de lazos, equivalencia entre algoritmos en 60 grafos aleatorios, matriz de aceptación, auditoría de rutas, exportación y CLI:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

### 4.3 Generar instancias sintéticas deterministas

Regenera el conjunto de instancias sintéticas en `data/instances_generated/` con su `manifest.json`:
```powershell
.\.venv\Scripts\python.exe -m src.generators --output data/instances_generated --seeds 1 2 3
```

---

### 4.4 Correr los experimentos (Benchmark completo de Fase 4)

Ejecuta los 4 bloques experimentales (`tamano_conectividad`, `consultas_repetidas`, `costos_negativos`, `casos_especiales`) con las semillas `42, 137, 2026`, 1 corrida de calentamiento + 5 repeticiones cronometradas con `time.perf_counter_ns`, lotes automáticos para ejecuciones $< 1\text{ ms}$, medición dedicada de memoria auxiliar con `tracemalloc` y límite de `30 s` por proceso hijo. Actualiza `data/instances_exp/`, `results/experiment_metadata.json`, `results/raw_measurements.csv` y `results/summary_measurements.csv`:
```powershell
.\.venv\Scripts\python.exe experiments\benchmark.py
```

Para ejecutar únicamente bloques específicos o ajustar el límite de tiempo:
```powershell
.\.venv\Scripts\python.exe experiments\benchmark.py --blocks tamano_conectividad consultas_repetidas --timeout 30
```

---

### 4.5 Regenerar las gráficas experimentales

Lee exclusivamente los datos reales de `results/summary_measurements.csv` y regenera en `results/` las tres gráficas del estudio (`grafica_tamano_conectividad.png`, `grafica_consultas_repetidas.png` y `grafica_memoria_auxiliar.png`), reportando en consola los puntos exactos de cruce entre Dijkstra y Floyd-Warshall:
```powershell
.\.venv\Scripts\python.exe experiments\plot_results.py
```

---

## 5. Documentación complementaria

- **[Guía de uso detallada (`docs/guia_uso.md`)](docs/guia_uso.md)**: ejemplo completo de principio a fin, formatos de entrada JSON/CSV, interpretación de los 4 estados de consulta y tabla exhaustiva de errores de validación.
- **[Informe técnico (`docs/informe_tecnico.md`)](docs/informe_tecnico.md)**: formulación del problema, estudio de alternativas, diseño e invariantes, protocolo experimental, análisis crítico de resultados y limitaciones medidas.
- **[Bitácora del equipo (`docs/bitacora_equipo.md`)](docs/bitacora_equipo.md)**: plantilla de distribución de responsabilidades para 4 integrantes, registro de sesiones, revisiones cruzadas y guion de defensa.
