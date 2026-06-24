# Mundial 2026 — Modelo Dual Poisson

Este proyecto es una aplicación **FastAPI** diseñada para el análisis y recomendación de apuestas en los partidos del Mundial de la FIFA 2026. Emplea un **Modelo de Poisson Dual**, calculando el valor esperado (EV) y tamaño de la apuesta (Kelly Criterion) tanto para el mercado clásico de **Ganador (1X2)** como para **Líneas de Goles (Over/Under)**.

## Arquitectura de Datos 100% Real
El sistema se nutre **exclusivamente** de datos verificados en tiempo real mediante integraciones directas a APIs oficiales:
- **football-data.org**: Provee los *fixtures* y resultados oficiales de los partidos del mundial.
- **The Odds API**: Provee los mercados de cuotas en vivo de las principales casas de apuestas (H2H y Totales).

> **Nota importante:** El sistema NO depende de _scraping_ ni utiliza datos ficticios, mocks o semillas de CSV. Todo cálculo estadístico es fruto exclusivo de cruzar resultados confirmados con cuotas en línea reales.

---

## Metodología Matemática del Modelo

El motor estadístico (`model.py`) calcula las probabilidades de los partidos y las recomendaciones de apuestas utilizando el siguiente marco matemático:

### 1. Cálculo de Ratings de Equipos
A partir del histórico de partidos reales obtenidos de la API, calculamos los índices de fuerza ofensiva y defensiva de cada selección:
*   **Fuerza de Ataque ($Att_T$)**: Goles a favor promedio anotados por el equipo $T$.
    $$Att_T = \frac{\text{Goles Favor}_T}{\text{Partidos Jugados}_T}$$
*   **Fuerza de Defensa ($Def_T$)**: Goles en contra promedio recibidos por el equipo $T$.
    $$Def_T = \frac{\text{Goles Contra}_T}{\text{Partidos Jugados}_T}$$

*Nota: Se aplica un límite mínimo o piso ($\text{LAMBDA\_FLOOR} = 0.05$) para evitar indeterminaciones. Si un equipo tiene menos de 3 partidos jugados, la interfaz marcará una advertencia de "Muestra Limitada" y el sistema aplicará políticas estrictas de control de riesgo.*

### 2. Cálculo de Goles Esperados ($\lambda$)
Para un enfrentamiento entre el **Equipo Local (Home)** y el **Equipo Visitante (Away)**, estimamos la cantidad de goles promedio esperados para cada uno ($\lambda_h, \lambda_a$):
1.  **Cálculo Base**:
    $$\lambda_{h,\text{base}} = Att_h \times Def_a \times \text{Factor Casa}$$
    $$\lambda_{a,\text{base}} = Att_a \times Def_h$$
    *El factor de casa se establece en $1.10$ (+10% de ventaja para el local).*

2.  **Normalización**:
    Para asegurar que la proyección agregada sea coherente con la tendencia actual del fútbol de selecciones, escalamos las lambdas contra la media global de goles por partido ($\text{Media Global} = 2.50$):
    $$\text{Escala} = \frac{\text{Media Global}}{\frac{\lambda_{h,\text{base}} + \lambda_{a,\text{base}}}{2}}$$
    $$\lambda_h = \max(\lambda_{h,\text{base}} \times \text{Escala}, \text{Piso})$$
    $$\lambda_a = \max(\lambda_{a,\text{base}} \times \text{Escala}, \text{Piso})$$

### 3. Matriz de Probabilidades de Marcador Correcto
Asumiendo la independencia entre los goles anotados por ambos equipos (distribución de Poisson bivariada simple), la probabilidad de que el partido termine con un marcador exacto de $i$ goles para el local y $j$ goles para el visitante se calcula como:
$$P(H = i, A = j) = \frac{\lambda_h^i e^{-\lambda_h}}{i!} \times \frac{\lambda_a^j e^{-\lambda_a}}{j!}$$

Construimos una matriz de probabilidad conjunta de dimensiones $11 \times 11$ (desde $0$ hasta $10$ goles por equipo) para derivar el resto de los mercados.

### 4. Derivación de Mercados de Apuestas
A partir de la matriz de probabilidad conjunta $P$, calculamos las probabilidades teóricas para los mercados de interés:

#### Mercado 1X2 (Ganador)
*   **Victoria Local ($P_{\text{Home}}$)**: Suma de la diagonal inferior (marcadores donde $i > j$).
    $$P_{\text{Home}} = \sum_{i > j} P(H=i, A=j)$$
*   **Empate ($P_{\text{Draw}}$)**: Suma de la diagonal principal (marcadores donde $i = j$).
    $$P_{\text{Draw}} = \sum_{i = j} P(H=i, A=j)$$
*   **Victoria Visitante ($P_{\text{Away}}$)**: Suma de la diagonal superior (marcadores donde $i < j$).
    $$P_{\text{Away}} = \sum_{i < j} P(H=i, A=j)$$

#### Mercado Over/Under (Líneas de Goles)
Para una línea de goles con límite $L$ (por ejemplo, $2.5$ goles):
*   **Probabilidad de Under ($P_{\text{Under } L}$)**: Suma de probabilidades donde el total de goles es menor que $L$.
    $$P_{\text{Under } L} = \sum_{i+j < L} P(H=i, A=j)$$
*   **Probabilidad de Over ($P_{\text{Over } L}$)**: Probabilidad complementaria.
    $$P_{\text{Over } L} = 1 - P_{\text{Under } L}$$

### 5. Valor Esperado (EV) y Criterio de Kelly
Una vez obtenidas las probabilidades estimadas por el modelo ($P_{\text{modelo}}$), las contrastamos con las cuotas reales del mercado ofrecidas por las casas de apuestas ($O_{\text{casa}}$):

1.  **Valor Esperado ($EV$)**:
    $$EV = (P_{\text{modelo}} \times O_{\text{casa}}) - 1$$
    *El sistema solo sugiere una apuesta si $EV \ge 0.05$ (+5% de valor esperado).*

2.  **Gestión de Banca (Criterio de Kelly)**:
    Para optimizar el crecimiento de la banca minimizando el riesgo de ruina, empleamos la fórmula de Kelly:
    $$f^* = \frac{EV}{O_{\text{casa}} - 1}$$
    Donde $f^*$ es la fracción teórica de la banca a arriesgar.

3.  **Kelly Fraccionario y Control de Riesgo**:
    Para amortiguar la volatilidad inherente al modelo, se aplica un factor de Kelly Fraccionario ($\text{Fracción} = 0.15$) y un límite de apuesta máximo ($\text{Stake Máximo} = 5\%$ de la banca):
    $$\text{Stake Final} = \min(f^* \times 0.15 \times \text{Banca}, 0.05 \times \text{Banca})$$

---

## Configuración y Dependencias

Es obligatorio configurar las llaves de API reales para que la aplicación funcione. El sistema alertará y fallará elegantemente con el estado "NO BET" si no tiene datos reales con qué operar.

1. Instala las dependencias:
   ```bash
   pip install -r requirements.txt
   ```

2. Crea el archivo `.env` tomando como base `.env.example`:
   ```bash
   cp .env.example .env
   ```

3. Modifica tu `.env` con tus credenciales:
   ```env
   ODDSAPIKEY=tu_llave_de_the_odds_api
   ODDSAPIBASEURL=https://api.the-odds-api.com/v4/
   
   APIFOOTBALLKEY=cb9a05c905fd4c959524b305070e6682
   APIFOOTBALLBASEURL=https://api.football-data.org/v4/
   ```

## Iniciar la Aplicación

Para lanzar la aplicación, usa Uvicorn directamente:
```bash
python main.py
```
O bien:
```bash
uvicorn main:app --reload
```

## Flujo de Trabajo
1. Al arrancar, el servidor contactará a las APIs oficiales para mapear los partidos y cuotas, construyendo el *Bank* y las probabilidades.
2. Si por temas de conectividad alguna API falla, el sistema usará su propio caché interno explícito, alertando en la interfaz.
3. Puedes ver los diagnósticos de conexión directamente accediendo a `http://localhost:8000/api/status`.
4. El sistema incluye endpoints integrados (`/api/bank/init`, `/api/bank/deposit`, etc.) para simular/administrar tu saldo y testear las recomendaciones.
