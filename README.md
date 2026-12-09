# invest-ia-senales

Simulación educativa **sin dinero real**. No es una recomendación de inversión ni se conecta a ningún broker.

Cada día hábil, GitHub Actions descarga precios ajustados (yfinance), calcula indicadores de un universo de ETF y las señales de dos reglas en prueba hacia adelante, y publica `senales.json`.

- **Referencia:** SPY comprar y mantener.
- **A1 y D1:** se publican como prueba hacia adelante desde 2026-11-30. **No son reglas ganadoras.** En una prueba histórica previa con criterio pre-registrado, ninguna regla superó a SPY. D1 se marca como contaminada para el período ya visto.
- **Reglas mensuales:** la señal oficial se toma solo con el cierre del último día hábil real del mes (calendario NYSE) y se ejecuta al cierre siguiente. Los indicadores diarios usan el último cierre.

- **Cartera:** `cartera.txt` lista acciones individuales (hoy GOOGL y META), una por línea. Sus indicadores aparecen en `universo` con grupo `Cartera`, con los mismos campos que los ETF. Para agregar o quitar una, edita ese archivo; no hay que tocar el código.
- Si una corrida ocurre con la sesión de Nueva York aún abierta, se descarta el precio del día y se usa el cierre anterior.

Archivos: `senales.py` (cálculo), `cartera.txt` (acciones adicionales), `.github/workflows/senales.yml` (horario: lunes a viernes 21:23, 21:53 y 22:23 UTC), `senales.json` (salida).
