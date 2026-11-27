# invest-ia-senales

Simulación educativa **sin dinero real**. No es una recomendación de inversión ni se conecta a ningún broker.

Cada día hábil, GitHub Actions descarga precios ajustados (yfinance), calcula indicadores de un universo de ETF y las señales de dos reglas en prueba hacia adelante, y publica `senales.json`.

- **Referencia:** SPY comprar y mantener.
- **A1 y D1:** se publican como prueba hacia adelante desde 2026-11-30. **No son reglas ganadoras.** En una prueba histórica previa con criterio pre-registrado, ninguna regla superó a SPY. D1 se marca como contaminada para el período ya visto.
- **Reglas mensuales:** la señal oficial se toma solo con el cierre del último día hábil real del mes (calendario NYSE) y se ejecuta al cierre siguiente. Los indicadores diarios usan el último cierre.

Archivos: `senales.py` (cálculo), `.github/workflows/senales.yml` (horario: lunes a viernes 21:10 y 22:10 UTC), `senales.json` (salida).
