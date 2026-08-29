"""Explorador automático de datos: aplicación Streamlit para EDA de archivos cargados."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Explorador automático de datos",
    page_icon="📊",
    layout="wide",
)

TIPOS_CATEGORICOS = ["Categórica", "Texto", "Booleana"]
PALABRAS_FECHA = ("fecha", "date")


@st.cache_data(show_spinner=False)
def leer_dataset(contenido: bytes, nombre_archivo: str) -> pd.DataFrame:
    """Lee un archivo cargado, limpia encabezados e intenta reconocer fechas."""
    extension = nombre_archivo.lower().rsplit(".", maxsplit=1)[-1]
    buffer = BytesIO(contenido)

    if extension == "csv":
        try:
            df = pd.read_csv(buffer, sep=None, engine="python")
        except UnicodeDecodeError:
            buffer.seek(0)
            df = pd.read_csv(buffer, sep=None, engine="python", encoding="latin-1")
    elif extension == "xlsx":
        df = pd.read_excel(buffer, engine="openpyxl")
    elif extension == "xls":
        df = pd.read_excel(buffer, engine="xlrd")
    else:
        raise ValueError("Formato no admitido. Use CSV, XLSX o XLS.")

    df.columns = [str(columna).strip() for columna in df.columns]
    for columna in df.columns:
        nombre = columna.lower()
        if any(palabra in nombre for palabra in PALABRAS_FECHA):
            try:
                convertida = pd.to_datetime(df[columna], errors="coerce")
                no_nulos_originales = int(df[columna].notna().sum())
                reconocidos = int(convertida.notna().sum())
                if no_nulos_originales == 0 or reconocidos / no_nulos_originales >= 0.6:
                    df[columna] = convertida
            except (TypeError, ValueError, OverflowError):
                pass
    return df


def tipo_analitico(serie: pd.Series) -> str:
    """Interpreta el tipo analítico sin modificar los datos."""
    if pd.api.types.is_bool_dtype(serie):
        return "Booleana"
    if pd.api.types.is_datetime64_any_dtype(serie):
        return "Fecha/hora"
    if pd.api.types.is_numeric_dtype(serie):
        return "Numérica"
    no_nulos = serie.dropna()
    if no_nulos.empty:
        return "Categórica"
    unicos = int(no_nulos.nunique(dropna=True))
    proporcion = unicos / len(no_nulos)
    return "Texto" if proporcion > 0.5 and unicos > 20 else "Categórica"


def clasificar_columnas(df: pd.DataFrame) -> dict[str, list[str]]:
    """Agrupa nombres de columnas por tipo analítico."""
    grupos = {tipo: [] for tipo in ["Numérica", "Categórica", "Texto", "Booleana", "Fecha/hora"]}
    for columna in df.columns:
        grupos[tipo_analitico(df[columna])].append(columna)
    return grupos


def resumen_tipos(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Variable": df.columns,
            "Tipo Pandas": [str(df[c].dtype) for c in df.columns],
            "Tipo analítico": [tipo_analitico(df[c]) for c in df.columns],
            "Valores no nulos": [int(df[c].notna().sum()) for c in df.columns],
            "Valores únicos": [int(df[c].nunique(dropna=True)) for c in df.columns],
        }
    )


def a_csv_bom(df: pd.DataFrame) -> bytes:
    """Genera un CSV en memoria, sin índice y con BOM UTF-8."""
    return df.to_csv(index=False).encode("utf-8-sig")


def aplicar_filtros(df: pd.DataFrame, tipos: dict[str, list[str]]) -> pd.DataFrame:
    """Construye los filtros laterales y devuelve una copia filtrada."""
    filtrado = df.copy()
    st.sidebar.header("Filtros interactivos")

    for columna in tipos["Fecha/hora"]:
        serie = pd.to_datetime(df[columna], errors="coerce")
        validas = serie.dropna()
        if validas.empty:
            st.sidebar.caption(f"{columna}: sin fechas válidas")
            continue
        inicio, fin = st.sidebar.date_input(
            f"Rango de {columna}",
            value=(validas.min().date(), validas.max().date()),
            min_value=validas.min().date(),
            max_value=validas.max().date(),
            key=f"fecha_{columna}",
        )
        fechas_actuales = pd.to_datetime(filtrado[columna], errors="coerce")
        mascara = fechas_actuales.isna() | fechas_actuales.dt.date.between(inicio, fin)
        filtrado = filtrado.loc[mascara]

    candidatas_cat = tipos["Categórica"] + tipos["Texto"] + tipos["Booleana"]
    filtros_cat = st.sidebar.multiselect("Variables categóricas para filtrar", candidatas_cat)
    for columna in filtros_cat:
        opciones = df[columna].astype("string").fillna("(Faltante)").unique().tolist()
        seleccion = st.sidebar.multiselect(
            f"Categorías de {columna}", sorted(opciones), default=sorted(opciones), key=f"cat_{columna}"
        )
        if seleccion:
            valores = filtrado[columna].astype("string").fillna("(Faltante)")
            filtrado = filtrado.loc[valores.isin(seleccion)]
        else:
            filtrado = filtrado.iloc[0:0]

    filtros_num = st.sidebar.multiselect("Variables numéricas para filtrar", tipos["Numérica"])
    for columna in filtros_num:
        serie = pd.to_numeric(df[columna], errors="coerce")
        validos = serie.dropna()
        if validos.empty:
            st.sidebar.caption(f"{columna}: sin valores numéricos válidos")
            continue
        minimo, maximo = float(validos.min()), float(validos.max())
        if minimo == maximo:
            st.sidebar.caption(f"{columna}: valor constante {minimo:g}")
            continue
        paso = max((maximo - minimo) / 100.0, np.finfo(float).eps)
        inferior, superior = st.sidebar.slider(
            f"Rango de {columna}", minimo, maximo, (minimo, maximo), step=paso, key=f"num_{columna}"
        )
        actual = pd.to_numeric(filtrado[columna], errors="coerce")
        filtrado = filtrado.loc[actual.isna() | actual.between(inferior, superior)]

    st.sidebar.metric("Registros después de filtros", len(filtrado))
    return filtrado


def detectar_atipicos(df: pd.DataFrame, columnas: list[str], factor: float) -> pd.DataFrame:
    """Devuelve una fila por combinación registro-variable detectada mediante IQR."""
    hallazgos: list[pd.DataFrame] = []
    for columna in columnas:
        serie = pd.to_numeric(df[columna], errors="coerce")
        q1, q3 = serie.quantile([0.25, 0.75])
        if pd.isna(q1) or pd.isna(q3):
            continue
        iqr = q3 - q1
        inferior, superior = q1 - factor * iqr, q3 + factor * iqr
        mascara = serie.notna() & ((serie < inferior) | (serie > superior))
        if mascara.any():
            bloque = df.loc[mascara].copy()
            bloque.insert(0, "Fila original", df.index[mascara])
            bloque.insert(1, "Variable atípica", columna)
            bloque.insert(2, "Valor atípico", serie.loc[mascara].to_numpy())
            bloque.insert(3, "Límite inferior", inferior)
            bloque.insert(4, "Límite superior", superior)
            hallazgos.append(bloque)
    if not hallazgos:
        return pd.DataFrame(columns=["Fila original", "Variable atípica", "Valor atípico", "Límite inferior", "Límite superior"])
    return pd.concat(hallazgos, ignore_index=True)


def mostrar_bienvenida() -> None:
    st.info("Cargue un archivo desde la barra lateral para comenzar. Los datos no se guardan permanentemente.")
    c1, c2, c3 = st.columns(3)
    c1.subheader("1. Cargar")
    c1.write("Seleccione un archivo CSV, XLSX o XLS.")
    c2.subheader("2. Explorar")
    c2.write("Use filtros, resúmenes, gráficos, correlaciones y detección IQR.")
    c3.subheader("3. Descargar")
    c3.write("Exporte los datos filtrados y los valores atípicos en CSV.")
    st.subheader("Análisis disponibles")
    st.markdown(
        "- Dimensiones y tipos de variables\n- Duplicados y valores faltantes\n"
        "- Estadísticas descriptivas y distribuciones\n- Correlaciones\n"
        "- Valores atípicos mediante IQR\n- Tabla interactiva y descargas"
    )


st.title("📊 Explorador automático de datos")
st.write(
    "Cargue un conjunto de datos propio para obtener un análisis exploratorio automático, "
    "aplicar filtros y descargar resultados sin modificar el archivo original."
)
st.sidebar.header("Carga del dataset")
archivo = st.sidebar.file_uploader("Seleccione un archivo", type=["csv", "xlsx", "xls"])

if archivo is None:
    mostrar_bienvenida()
    st.stop()

try:
    df_original = leer_dataset(archivo.getvalue(), archivo.name)
except Exception as error:
    st.error(f"No fue posible procesar el archivo. Verifique el formato y su integridad. Detalle: {error}")
    st.stop()

if df_original.empty or len(df_original.columns) == 0:
    st.warning("El archivo está vacío o no contiene una tabla con columnas y registros.")
    st.stop()

st.sidebar.success(f"Archivo cargado: {archivo.name}")
tipos_originales = clasificar_columnas(df_original)
df = aplicar_filtros(df_original, tipos_originales)
if df.empty:
    st.warning("Los filtros no producen registros. Ajuste los filtros de la barra lateral para continuar.")
    st.stop()

tipos = clasificar_columnas(df)
numericas = tipos["Numérica"]
categoricas = tipos["Categórica"] + tipos["Texto"] + tipos["Booleana"]

st.caption(f"Archivo: **{archivo.name}** | Dimensiones actuales: **{df.shape[0]} filas × {df.shape[1]} columnas**")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Filas", df.shape[0])
m2.metric("Columnas", df.shape[1])
m3.metric("Registros duplicados", int(df.duplicated().sum()))
m4.metric("Celdas faltantes", int(df.isna().sum().sum()))

st.download_button(
    "Descargar datos filtrados", a_csv_bom(df), "datos_filtrados.csv", "text/csv", type="primary"
)

pestanas = st.tabs([
    "Resumen y tipos", "Calidad de datos", "Estadísticas", "Distribuciones",
    "Correlaciones", "Valores atípicos", "Tabla ordenable"
])

with pestanas[0]:
    st.subheader("Dimensiones del dataset")
    st.write(f"**Archivo:** {archivo.name}")
    st.write(f"**Filas:** {df.shape[0]} | **Columnas:** {df.shape[1]}")
    st.subheader("Tipos de variables")
    st.dataframe(resumen_tipos(df), use_container_width=True, hide_index=True)

with pestanas[1]:
    st.subheader("Registros duplicados")
    duplicados = df.loc[df.duplicated(keep=False)]
    if duplicados.empty:
        st.success("No se encontraron registros completamente duplicados.")
    else:
        st.warning(f"Se encontraron {int(df.duplicated().sum())} duplicados adicionales y {len(duplicados)} filas involucradas.")
        st.dataframe(duplicados, use_container_width=True)

    st.subheader("Valores faltantes")
    faltantes = pd.DataFrame({
        "Variable": df.columns,
        "Valores faltantes": df.isna().sum().to_numpy(),
        "Porcentaje faltante": (df.isna().mean().mul(100)).to_numpy(),
    }).sort_values("Valores faltantes", ascending=False)
    st.dataframe(faltantes, use_container_width=True, hide_index=True)
    fig = px.bar(
        faltantes, x="Variable", y="Porcentaje faltante", title="Porcentaje de valores faltantes por variable"
    )
    fig.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)

with pestanas[2]:
    st.subheader("Estadísticas descriptivas")
    alcance = st.radio("Variables a resumir", ["Todas las variables", "Solo variables numéricas", "Solo variables categóricas"], horizontal=True)
    try:
        if alcance in ("Todas las variables", "Solo variables numéricas"):
            st.markdown("#### Variables numéricas")
            if not numericas:
                st.info("El dataset filtrado no contiene variables numéricas.")
            else:
                num = df[numericas].describe(percentiles=[0.25, 0.5, 0.75]).T.reset_index()
                num.columns = ["Variable", "Conteo", "Media", "Desviación estándar", "Mínimo", "Primer cuartil", "Mediana", "Tercer cuartil", "Máximo"]
                st.dataframe(num, use_container_width=True, hide_index=True)
        if alcance in ("Todas las variables", "Solo variables categóricas"):
            st.markdown("#### Variables categóricas")
            if not categoricas:
                st.info("El dataset filtrado no contiene variables categóricas, de texto o booleanas.")
            else:
                cat = df[categoricas].describe(include="all").T[["count", "unique", "top", "freq"]].reset_index()
                cat.columns = ["Variable", "Conteo", "Valores únicos", "Categoría más frecuente", "Frecuencia dominante"]
                st.dataframe(cat, use_container_width=True, hide_index=True)
    except (TypeError, ValueError, KeyError) as error:
        st.warning(f"No fue posible calcular el resumen seleccionado: {error}")

with pestanas[3]:
    st.subheader("Distribuciones")
    variable = st.selectbox("Seleccione una variable", df.columns)
    if variable in numericas:
        intervalos = st.slider("Número de intervalos", 5, 100, 30)
        st.plotly_chart(px.histogram(df, x=variable, nbins=intervalos, title=f"Histograma de {variable}"), use_container_width=True)
        agrupadora = st.selectbox("Agrupar diagrama de caja", ["Sin agrupación"] + categoricas)
        color = None if agrupadora == "Sin agrupación" else agrupadora
        fig_box = px.box(df, x=color, y=variable, points="outliers", title=f"Diagrama de caja de {variable}")
        st.plotly_chart(fig_box, use_container_width=True)
    else:
        valores = df[variable].astype("string").fillna("(Faltante)")
        frecuencias = valores.value_counts(dropna=False).head(30).rename_axis("Categoría").reset_index(name="Frecuencia")
        if valores.nunique(dropna=False) > 30:
            st.info("Se muestran las 30 categorías más frecuentes.")
        st.plotly_chart(px.bar(frecuencias, x="Categoría", y="Frecuencia", title=f"Frecuencias de {variable}"), use_container_width=True)

with pestanas[4]:
    st.subheader("Correlaciones")
    if len(numericas) < 2:
        st.info("Se requieren al menos dos variables numéricas para calcular correlaciones.")
    else:
        seleccion = st.multiselect("Variables incluidas", numericas, default=numericas)
        metodo_visible = st.selectbox("Método", ["Pearson", "Spearman", "Kendall"])
        if len(seleccion) < 2:
            st.warning("Seleccione al menos dos variables numéricas.")
        else:
            matriz = df[seleccion].corr(method=metodo_visible.lower())
            heatmap = go.Figure(go.Heatmap(
                z=matriz.values, x=matriz.columns, y=matriz.index, zmin=-1, zmax=1,
                colorscale="RdBu", reversescale=True, text=np.round(matriz.values, 2),
                texttemplate="%{text}", hovertemplate="%{y} / %{x}: %{z:.3f}<extra></extra>"
            ))
            heatmap.update_layout(title=f"Correlación de {metodo_visible}")
            st.plotly_chart(heatmap, use_container_width=True)
            st.dataframe(matriz.style.format("{:.3f}"), use_container_width=True)
    st.caption("Recuerde: una correlación no implica causalidad.")

with pestanas[5]:
    st.subheader("Valores atípicos mediante rango intercuartílico")
    if not numericas:
        st.info("No hay variables numéricas para analizar.")
        atipicos = detectar_atipicos(df, [], 1.5)
    else:
        columnas_iqr = st.multiselect("Variables numéricas", numericas, default=numericas)
        factor = st.slider("Factor IQR", 1.0, 3.0, 1.5, 0.1)
        atipicos = detectar_atipicos(df, columnas_iqr, factor)
        st.metric("Detecciones", len(atipicos))
        if atipicos.empty:
            st.success("No se detectaron valores atípicos con la configuración actual.")
        else:
            conteo = atipicos["Variable atípica"].value_counts().rename_axis("Variable").reset_index(name="Atípicos")
            st.plotly_chart(px.bar(conteo, x="Variable", y="Atípicos", title="Atípicos detectados por variable"), use_container_width=True)
            st.dataframe(atipicos, use_container_width=True, hide_index=True)
    st.download_button("Descargar valores atípicos", a_csv_bom(atipicos), "valores_atipicos.csv", "text/csv")
    st.caption("Un valor atípico no necesariamente representa un error; requiere evaluación en su contexto.")

with pestanas[6]:
    st.subheader("Tabla interactiva y ordenable")
    visibles = st.multiselect("Columnas visibles", df.columns, default=list(df.columns))
    if not visibles:
        st.info("Seleccione al menos una columna para visualizar la tabla.")
    else:
        st.dataframe(df[visibles], use_container_width=True, hide_index=True, height=520)

st.divider()
st.warning(
    "Tratamiento responsable: los datos se procesan durante la sesión. Evite cargar información personal, "
    "confidencial o sensible. Este análisis exploratorio no reemplaza la interpretación experta. "
    "Una correlación no implica causalidad y un valor atípico no necesariamente es un error."
)
