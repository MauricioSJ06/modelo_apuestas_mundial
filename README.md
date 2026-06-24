# Mundial 2026 — Modelo Dual Poisson

Este proyecto es una aplicación **FastAPI** diseñada para el análisis y recomendación de apuestas en los partidos del Mundial de la FIFA 2026. Emplea un **Modelo de Poisson Dual**, calculando el valor esperado (EV) y tamaño de la apuesta (Kelly Criterion) tanto para el mercado clásico de **Ganador (1X2)** como para **Líneas de Goles (Over/Under)**.

## Arquitectura de Datos 100% Real
El sistema se nutre **exclusivamente** de datos verificados en tiempo real mediante integraciones directas a APIs oficiales:
- **API-Football**: Provee los *fixtures* y resultados oficiales de los partidos del mundial.
- **The Odds API**: Provee los mercados de cuotas en vivo de las principales casas de apuestas (H2H y Totales).

> **Nota importante:** El sistema NO depende de _scraping_ ni utiliza datos ficticios, mocks o semillas de CSV. Todo cálculo estadístico es fruto exclusivo de cruzar resultados confirmados con cuotas en línea reales.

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
   
   APIFOOTBALLKEY=tu_llave_de_api_football
   APIFOOTBALLBASEURL=https://v3.football.api-sports.io/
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
