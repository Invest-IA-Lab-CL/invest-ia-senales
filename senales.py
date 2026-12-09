"""Señales diarias para una simulación educativa de inversión (sin dinero real).

Descarga precios ajustados (yfinance), calcula indicadores del universo y las señales de dos reglas
en prueba hacia adelante (A1 y D1), y escribe senales.json.

Convención (corrección M5 de la auditoría):
- Señales MENSUALES: solo con el cierre del último día hábil real del mes (calendario NYSE).
  Entre fines de mes se mantiene la última señal oficial.
- Indicadores DIARIOS (volatilidad de 21 días, etc.): con el último cierre disponible.
- Una señal decidida al cierre del día t se ejecuta al cierre del día hábil siguiente.
"""
import json
import math
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay,
                                    USMartinLutherKingJr, USMemorialDay, USPresidentsDay,
                                    USThanksgivingDay, nearest_workday, sunday_to_monday)

UNIVERSO = {
    "EEUU": ["SPY", "QQQ", "IWM", "RSP"],
    "Sectores": ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB"],
    "Mundo": ["EFA", "EEM", "EWJ", "EWZ", "ECH", "FXI"],
    "Bonos": ["SHY", "IEF", "TLT", "AGG", "LQD", "HYG", "TIP"],
    "Reales": ["GLD", "SLV", "DBC", "USO", "VNQ"],
    "Cripto": ["BTC-USD"],
}
TICKERS = [t for g in UNIVERSO.values() for t in g]
CARTERA_TXT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cartera.txt")
INICIO_PRUEBA = "2026-11-30"
ESTADO = "prueba hacia adelante desde 2026-11-30, no ganadora"


def leer_cartera(ruta=CARTERA_TXT):
    """Tickers de cartera.txt: uno por línea, # inicia comentario, sin repetidos ni los que ya están en UNIVERSO."""
    if not os.path.exists(ruta):
        return []
    vistos, out = set(TICKERS), []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            t = linea.split("#", 1)[0].strip().upper()
            if t and t not in vistos:
                vistos.add(t)
                out.append(t)
    return out


def universo_completo(cartera=None):
    """UNIVERSO de ETF más el grupo "Cartera" (si cartera.txt trae tickers)."""
    cartera = leer_cartera() if cartera is None else cartera
    return {**UNIVERSO, **({"Cartera": list(cartera)} if cartera else {})}


# --------------------------------------------------------------------------- calendario NYSE

class CalendarioNYSE(AbstractHolidayCalendar):
    """Feriados regulares de la NYSE. No incluye cierres extraordinarios (luto nacional, huracanes)."""
    rules = [
        Holiday("Año Nuevo", month=1, day=1, observance=sunday_to_monday),  # sábado: la NYSE no cierra el viernes 31
        USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
        Holiday("Independencia", month=7, day=4, observance=nearest_workday),
        USLaborDay, USThanksgivingDay,
        Holiday("Navidad", month=12, day=25, observance=nearest_workday),
    ]


def dias_habiles(inicio, fin):
    fer = CalendarioNYSE().holidays(pd.Timestamp(inicio) - pd.Timedelta(days=7), pd.Timestamp(fin) + pd.Timedelta(days=7))
    return pd.bdate_range(inicio, fin, freq="C", holidays=fer)


def es_ultimo_habil_del_mes(fecha):
    fecha = pd.Timestamp(fecha).normalize()
    fin_mes = fecha + pd.offsets.MonthEnd(0)
    dh = dias_habiles(fecha, fin_mes)
    return len(dh) > 0 and dh[-1] == fecha


def siguiente_habil(fecha):
    fecha = pd.Timestamp(fecha).normalize()
    return dias_habiles(fecha + pd.Timedelta(days=1), fecha + pd.Timedelta(days=15))[0]


def fines_de_mes_oficiales(indice):
    """Fechas del índice que son el último cierre de su mes, excluyendo el mes en curso si aún no termina."""
    s = pd.Series(indice, index=indice)
    ult = pd.DatetimeIndex(s.groupby(indice.to_period("M")).max().values)
    if len(ult) and not es_ultimo_habil_del_mes(ult[-1]):
        ult = ult[:-1]
    return ult


# --------------------------------------------------------------------------- reglas (mismas definiciones del laboratorio)

def vol_anual(serie, n=21):
    r = serie.pct_change(fill_method=None)
    return r.rolling(n, min_periods=n).std(ddof=1) * math.sqrt(252)


def senal_a1(spy, fecha_fm):
    """A1: 100% SPY si el cierre de fin de mes > promedio de los últimos 6 cierres de fin de mes; si no, 100% SHY."""
    pm = spy.loc[fines_de_mes_oficiales(spy.dropna().index)]
    pm = pm[pm.index <= fecha_fm]
    sma6 = pm.rolling(6, min_periods=6).mean()
    sobre = bool(pm.iloc[-1] > sma6.iloc[-1])
    return {"SPY": 1.0, "SHY": 0.0} if sobre else {"SPY": 0.0, "SHY": 1.0}, float(pm.iloc[-1]), float(sma6.iloc[-1])


def peso_d1(vol, objetivo=0.10):
    return float(min(1.0, objetivo / vol))


# --------------------------------------------------------------------------- datos e indicadores

def descargar(universo=None):
    import yfinance as yf
    tickers = [t for g in (universo or universo_completo()).values() for t in g]
    inicio = (pd.Timestamp.today() - pd.DateOffset(years=3)).strftime("%Y-%m-%d")
    df = yf.download(tickers, start=inicio, auto_adjust=True, progress=False)["Close"]
    df = df.dropna(subset=["SPY"]).sort_index()   # días hábiles de EE.UU.; BTC al cierre de esos días
    return df[[t for t in tickers if t in df.columns]]


CIERRE_NY = pd.Timedelta(hours=16, minutes=20)   # 16:00 hora de Nueva York + 20 min de margen para que el dato se asiente


def descartar_sesion_abierta(p, ahora_utc=None):
    """Quita la última fila si es de una sesión que aún no cierra (corrida durante el horario de mercado).

    Usa siempre las 16:00 de Nueva York, también en días de cierre anticipado (13:00): así nunca se publica
    un precio de mitad de sesión; a lo más, una corrida manual entre 13:00 y 16:20 de esos días usa el cierre anterior.
    Devuelve (precios, descartada).
    """
    ahora = pd.Timestamp(ahora_utc or datetime.now(timezone.utc))
    ahora = ahora.tz_localize("UTC") if ahora.tzinfo is None else ahora
    ny = ahora.tz_convert("America/New_York").tz_localize(None)
    hoy = ny.normalize()
    ult = pd.Timestamp(p.index[-1]).normalize()
    if ult > hoy or (ult == hoy and ny < hoy + CIERRE_NY):
        return p.iloc[:-1], True
    return p, False


def r6(x):
    return None if x is None or not np.isfinite(x) else round(float(x), 6)


def indicadores(p, universo=None):
    sma200 = p.rolling(200, min_periods=200).mean().iloc[-1]
    v21 = p.apply(vol_anual).iloc[-1]
    out = {}
    for g, ts in (universo or UNIVERSO).items():
        for t in ts:
            if t not in p.columns or p[t].dropna().empty:
                continue
            s = p[t].dropna()
            ret = lambda n: r6(s.iloc[-1] / s.iloc[-1 - n] - 1) if len(s) > n else None
            out[t] = {"grupo": g, "cierre": r6(s.iloc[-1]), "fecha_cierre": str(s.index[-1].date()),
                      "sma200": r6(sma200[t]), "ret_1m": ret(21), "ret_6m": ret(126), "ret_12m": ret(252),
                      "vol_1m": r6(v21[t]),
                      "tendencia": None if not np.isfinite(sma200[t]) else ("sobre" if s.iloc[-1] > sma200[t] else "bajo")}
    return out


def calcular(p, ahora_utc=None, cartera=()):
    spy = p["SPY"].dropna()
    ultimo = spy.index[-1]
    fm = fines_de_mes_oficiales(spy.index)[-1]
    vol_spy = vol_anual(spy)
    pa1, cierre_fm, sma6 = senal_a1(spy, fm)
    vol_fm, vol_hoy = float(vol_spy.loc[fm]), float(vol_spy.iloc[-1])
    d1_of = peso_d1(vol_fm)
    d1_hoy = peso_d1(vol_hoy)
    sma200_spy = float(spy.rolling(200).mean().iloc[-1])
    en_prueba = str(fm.date()) >= INICIO_PRUEBA
    comun = {"fecha_senal_oficial": str(fm.date()), "fecha_ejecucion": str(siguiente_habil(fm).date()),
             "en_prueba_hacia_adelante": en_prueba}
    return {
        "aviso": "Simulación educativa sin dinero real. No es recomendación de inversión.",
        "fecha_ultimo_cierre": str(ultimo.date()),
        "generado_utc": (ahora_utc or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ultimo_cierre_es_fin_de_mes": bool(es_ultimo_habil_del_mes(ultimo)),
        "regimen_spy": {"tendencia": "sobre" if spy.iloc[-1] > sma200_spy else "bajo",
                        "cierre": r6(spy.iloc[-1]), "sma200": r6(sma200_spy), "vol_21d": r6(vol_hoy)},
        "referencia": {"id": "SPY", "descripcion": "SPY comprar y mantener", "pesos_objetivo": {"SPY": 1.0}},
        "reglas_ganadoras": None,
        "nota_reglas": "Ninguna regla pasó el criterio pre-registrado del laboratorio (fase 1). "
                       "A1 y D1 se publican solo como prueba hacia adelante.",
        "reglas_en_prueba": {
            "A1": {"estado": ESTADO, "contaminada": False,
                   "descripcion": "Mensual: 100% SPY si el cierre de fin de mes de SPY > promedio de sus últimos 6 cierres de fin de mes; si no, 100% SHY.",
                   **comun, "pesos_objetivo": pa1,
                   "detalle": {"cierre_fin_de_mes": r6(cierre_fm), "sma6_meses": r6(sma6)}},
            "D1": {"estado": ESTADO, "contaminada": True,
                   "nota_contaminacion": "Elegida después de ver el período 2022-01 a 2026-11-24; ese tramo no cuenta como evidencia.",
                   "descripcion": "Mensual: peso SPY = min(1; 0,10 / vol anualizada de 21 días de SPY al cierre de fin de mes); resto SHY.",
                   **comun,
                   "pesos_objetivo": {"SPY": round(d1_of, 4), "SHY": round(1 - d1_of, 4)},
                   "detalle": {"vol_21d_fin_de_mes": r6(vol_fm),
                               "vol_21d_ultimo_cierre": r6(vol_hoy),
                               "peso_spy_con_ultimo_cierre": round(d1_hoy, 4),
                               "nota": "pesos_objetivo es la señal oficial (fin de mes). peso_spy_con_ultimo_cierre es solo indicativo."}},
        },
        "cartera": {"tickers": list(cartera),
                    "sin_datos": [t for t in cartera if t not in p.columns or p[t].dropna().empty],
                    "nota": "Acciones de cartera.txt; sus indicadores están en universo (grupo Cartera)."},
        "universo": indicadores(p, universo_completo(cartera)),
    }


def main(salida="senales.json"):
    ahora = datetime.now(timezone.utc)
    cartera = leer_cartera()
    p, descartada = descartar_sesion_abierta(descargar(universo_completo(cartera)), ahora)
    if descartada:
        print("Sesión de hoy aún abierta: se usa el cierre anterior.")
    if len(p) < 300:
        sys.exit("Datos insuficientes.")
    out = calcular(p, ahora, cartera)
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(out["fecha_ultimo_cierre"], out["regimen_spy"], {k: v["pesos_objetivo"] for k, v in out["reglas_en_prueba"].items()})


if __name__ == "__main__":
    main(*sys.argv[1:])
