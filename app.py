import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
import requests
import sqlite3
import io

st.set_page_config(page_title="Dashboard Salud Pública - CDC PLACES", layout="wide")
st.title("🏥 Dashboard de Salud Pública — CDC PLACES API")
st.caption("Proyecto Integrador — Minería de Datos | Fuente: data.cdc.gov (dataset PLACES: Local Data for Better Health)")

API_URL = "https://data.cdc.gov/resource/cwsq-ngmh.json"
DB_PATH = "cdc_places.db"
TABLA = "salud_publica"

# =========================================================
# 1. CARGA DE DATOS (API + SQLite)
# =========================================================
@st.cache_data(show_spinner="Descargando datos desde la API de CDC...")
def cargar_datos_api(limite: int) -> pd.DataFrame:
    params = {"$limit": limite}
    resp = requests.get(API_URL, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    df = pd.json_normalize(data)
    # La API devuelve 'geolocation.coordinates' como lista de Python,
    # lo cual no es "hashable" y rompe duplicated()/drop_duplicates().
    # Se convierte a tupla (sí es hashable) manteniendo el mismo acceso por índice.
    if "geolocation.coordinates" in df.columns:
        df["geolocation.coordinates"] = df["geolocation.coordinates"].apply(
            lambda x: tuple(x) if isinstance(x, list) else x
        )
    return df


def guardar_en_sqlite(df: pd.DataFrame, db_path: str = DB_PATH, tabla: str = TABLA):
    df_sql = df.copy()
    for col in df_sql.columns:
        if df_sql[col].apply(lambda x: isinstance(x, (list, tuple, dict))).any():
            df_sql[col] = df_sql[col].astype(str)
    conn = sqlite3.connect(db_path)
    df_sql.to_sql(tabla, conn, if_exists="replace", index=False)
    conn.close()


def leer_desde_sqlite(db_path: str = DB_PATH, tabla: str = TABLA) -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    df = pd.read_sql(f"SELECT * FROM {tabla}", conn)
    conn.close()
    return df

st.sidebar.title("📌 Menú de Navegación")
menu = st.sidebar.radio(
    "Selecciona una sección",
    [
        "📥 Carga de Datos",
        "📂 Exploración de Datos",
        "🧹 Limpieza de Datos",
        "🔄 Transformación de Datos",
        "📊 Visualización",
        "⬇️ Exportación",
    ],
)

st.sidebar.markdown("---")
limite_registros = st.sidebar.slider(
    "Registros a cargar desde la API", 1000, 30000, 5000, step=1000
)

# Carga base (disponible en todas las secciones)
df_raw = cargar_datos_api(limite_registros)
guardar_en_sqlite(df_raw)

# =========================================================
# RENOMBRADO DE COLUMNAS (inglés -> español)
# =========================================================
RENOMBRES = {
    "year": "Anio",
    "stateabbr": "Estado_Abrev",
    "statedesc": "Estado",
    "countyname": "Condado",
    "countyfips": "FIPS_Condado",
    "locationname": "ID_Ubicacion",
    "datasource": "Fuente_Dato",
    "category": "Categoria",
    "measure": "Medida",
    "data_value_unit": "Unidad",
    "data_value_type": "Tipo_Valor",
    "data_value": "Valor",
    "low_confidence_limit": "Limite_Inferior",
    "high_confidence_limit": "Limite_Superior",
    "totalpopulation": "Poblacion_Total",
    "totalpop18plus": "Poblacion_18mas",
    "locationid": "ID_Localidad",
    "categoryid": "ID_Categoria",
    "measureid": "ID_Medida",
    "datavaluetypeid": "ID_Tipo_Valor",
    "short_question_text": "Pregunta_Corta",
}

# =========================================================
# 📥 CARGA DE DATOS
# =========================================================
if menu == "📥 Carga de Datos":

    st.header("Carga de Datos desde API + SQLite")
    st.markdown(f"""
    **Fuente:** `{API_URL}`  
    **Dataset:** PLACES: Local Data for Better Health (CDC) — indicadores de salud a nivel de censo/condado.  
    **Almacenamiento:** guardado en base de datos SQLite (`{DB_PATH}`, tabla `{TABLA}`).
    """)
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Número de registros", df_raw.shape[0])
    with col2:
        st.metric("Número de columnas", df_raw.shape[1])

    st.subheader("Vista previa (desde la API)")
    st.dataframe(df_raw.head(20))

    st.subheader("Verificación: lectura desde SQLite")
    df_sql = leer_desde_sqlite()
    st.write(f"Registros leídos desde SQLite: **{df_sql.shape[0]}** | Columnas: **{df_sql.shape[1]}**")
    st.dataframe(df_sql.head(10))

# =========================================================
# 📂 EXPLORACIÓN DE DATOS
# =========================================================
elif menu == "📂 Exploración de Datos":

    st.header("Exploración de Datos")
    df = df_raw.copy()
    st.subheader("Primeros registros")
    st.dataframe(df.head())

    st.subheader("Últimos registros")
    st.dataframe(df.tail())

    st.subheader("Información general del DataFrame")
    buffer = io.StringIO()
    df.info(buf=buffer)
    st.text(buffer.getvalue())

    st.subheader("Tipos de datos")
    st.dataframe(df.dtypes.astype(str))

    st.subheader("Estadísticas descriptivas")
    st.dataframe(df.describe(include="all").transpose())

    col1, col2, col3 = st.columns(3)
    with col1:
        st.subheader("Valores nulos")
        st.write(df.isnull().sum())
    with col2:
        st.subheader("Duplicados")
        st.write(f"{df.duplicated().sum()} filas duplicadas")
    with col3:
        st.subheader("Valores únicos por columna")
        st.write(df.nunique())

# =========================================================
# 🧹 LIMPIEZA DE DATOS  (≥4 técnicas)
# =========================================================
elif menu == "🧹 Limpieza de Datos":

    st.header("Limpieza de Datos")

    df = df_raw.copy()
    st.write(f"Antes de limpiar → Filas: {df.shape[0]} | Nulos totales: {df.isnull().sum().sum()}")

    # 1) Renombrar columnas
    df_clean = df.rename(columns=RENOMBRES)

    # 2) Corregir tipos de datos (columnas numéricas venían como texto desde la API)
    columnas_numericas = ["Anio", "Valor", "Limite_Inferior", "Limite_Superior",
                           "Poblacion_Total", "Poblacion_18mas"]
    for c in columnas_numericas:
        if c in df_clean.columns:
            df_clean[c] = pd.to_numeric(df_clean[c], errors="coerce")

    # 3) Eliminar nulos en la columna clave (Valor) y rellenar nulos en columnas secundarias
    df_clean = df_clean.dropna(subset=["Valor"])
    if "Poblacion_18mas" in df_clean.columns:
        df_clean["Poblacion_18mas"] = df_clean["Poblacion_18mas"].fillna(df_clean["Poblacion_18mas"].median())

    # 4) Eliminar duplicados
    filas_antes = df_clean.shape[0]
    df_clean = df_clean.drop_duplicates()
    duplicados_eliminados = filas_antes - df_clean.shape[0]

    # 5) Eliminar outliers de la columna Valor usando rango intercuartílico (IQR)
    q1 = df_clean["Valor"].quantile(0.25)
    q3 = df_clean["Valor"].quantile(0.75)
    iqr = q3 - q1
    lim_inf, lim_sup = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    filas_antes_out = df_clean.shape[0]
    df_clean = df_clean[(df_clean["Valor"] >= lim_inf) & (df_clean["Valor"] <= lim_sup)]
    outliers_eliminados = filas_antes_out - df_clean.shape[0]

    st.success("Técnicas aplicadas: renombrado de columnas, corrección de tipos, "
               "tratamiento de nulos, eliminación de duplicados y eliminación de outliers (IQR).")

    col1, col2, col3 = st.columns(3)
    col1.metric("Filas finales", df_clean.shape[0])
    col2.metric("Duplicados eliminados", duplicados_eliminados)
    col3.metric("Outliers eliminados", outliers_eliminados)

    st.subheader("Datos después de la limpieza")
    st.dataframe(df_clean.head(30))

    st.subheader("Verificación de nulos post-limpieza")
    st.write(df_clean.isnull().sum())

    st.session_state["df_clean"] = df_clean

# =========================================================
# 🔄 TRANSFORMACIÓN DE DATOS  (≥3 técnicas)
# =========================================================
elif menu == "🔄 Transformación de Datos":

    st.header("Transformación de Datos")

    df_t = df_raw.rename(columns=RENOMBRES).copy()
    for c in ["Anio", "Valor", "Limite_Inferior", "Limite_Superior", "Poblacion_Total", "Poblacion_18mas"]:
        if c in df_t.columns:
            df_t[c] = pd.to_numeric(df_t[c], errors="coerce")
    df_t = df_t.dropna(subset=["Valor"]).drop_duplicates()

    # 1) Extraer Latitud / Longitud desde la columna geolocation.coordinates
    if "geolocation.coordinates" in df_t.columns:
        df_t["Longitud"] = df_t["geolocation.coordinates"].apply(
            lambda x: x[0] if isinstance(x, (list, tuple)) and len(x) == 2 else np.nan)
        df_t["Latitud"] = df_t["geolocation.coordinates"].apply(
            lambda x: x[1] if isinstance(x, (list, tuple)) and len(x) == 2 else np.nan)

    # 2) Crear nueva columna: Nivel de riesgo según percentiles de Valor (binning)
    df_t["Nivel_Riesgo"] = pd.qcut(
        df_t["Valor"], q=[0, 0.33, 0.66, 1.0],
        labels=["Bajo", "Medio", "Alto"]
    )

    # 3) Crear columna de proporción de población adulta sobre población total
    df_t["Proporcion_Adultos"] = (df_t["Poblacion_18mas"] / df_t["Poblacion_Total"]).round(3)

    # 4) Agrupar datos: promedio de Valor por Estado y Categoría
    df_agrupado = (
        df_t.groupby(["Estado", "Categoria"], observed=True)["Valor"]
        .mean()
        .reset_index()
        .rename(columns={"Valor": "Valor_Promedio"})
    )

    # 5) Filtrar y ordenar registros: top 20 condados con mayor prevalencia
    df_top20 = df_t.sort_values("Valor", ascending=False).loc[:, [
        "Estado", "Condado", "Categoria", "Medida", "Valor"
    ]].head(20)

    st.success("Transformaciones aplicadas: extracción de coordenadas, binning (Nivel_Riesgo), "
               "columna calculada (Proporcion_Adultos), agrupación (groupby) y filtrado/ordenado (sort_values).")

    st.subheader("Datos transformados (muestra)")
    st.dataframe(df_t.head(20))

    st.subheader("Promedio de Valor por Estado y Categoría")
    st.dataframe(df_agrupado)

    st.subheader("Top 20 registros con mayor prevalencia")
    st.dataframe(df_top20)

    st.session_state["df_transformado"] = df_t

# =========================================================
# 📊 VISUALIZACIÓN  (≥4 gráficos + filtros + KPIs)
# =========================================================
elif menu == "📊 Visualización":

    st.header("Visualización Interactiva de Datos")

    df_v = df_raw.rename(columns=RENOMBRES).copy()
    for c in ["Anio", "Valor", "Poblacion_Total", "Poblacion_18mas"]:
        if c in df_v.columns:
            df_v[c] = pd.to_numeric(df_v[c], errors="coerce")
    df_v = df_v.dropna(subset=["Valor"]).drop_duplicates()

    if "geolocation.coordinates" in df_v.columns:
        df_v["Longitud"] = df_v["geolocation.coordinates"].apply(
            lambda x: x[0] if isinstance(x, (list, tuple)) and len(x) == 2 else np.nan)
        df_v["Latitud"] = df_v["geolocation.coordinates"].apply(
            lambda x: x[1] if isinstance(x, (list, tuple)) and len(x) == 2 else np.nan)

    # -------- FILTROS --------
    st.sidebar.subheader("🎛️ Filtros de Visualización")
    estados = st.sidebar.multiselect(
        "Estado", options=sorted(df_v["Estado"].dropna().unique()),
        default=sorted(df_v["Estado"].dropna().unique())[:5]
    )
    categorias = st.sidebar.multiselect(
        "Categoría", options=sorted(df_v["Categoria"].dropna().unique()),
        default=list(sorted(df_v["Categoria"].dropna().unique()))
    )

    df_f = df_v[df_v["Estado"].isin(estados) & df_v["Categoria"].isin(categorias)]

    # -------- KPIs --------
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Registros filtrados", len(df_f))
    k2.metric("Valor promedio", f"{df_f['Valor'].mean():.1f}" if len(df_f) else "-")
    k3.metric("Estados seleccionados", df_f['Estado'].nunique())
    k4.metric("Condados distintos", df_f['Condado'].nunique())

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Distribución de 'Valor' (histograma)")
        fig = px.histogram(df_f, x="Valor", nbins=30, color="Categoria",
                            title="Distribución del indicador de salud")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("Promedio de 'Valor' por Estado (barras)")
        prom_estado = df_f.groupby("Estado", observed=True)["Valor"].mean().reset_index()
        fig = px.bar(prom_estado.sort_values("Valor", ascending=False),
                     x="Estado", y="Valor", color="Estado",
                     title="Valor promedio por estado")
        st.plotly_chart(fig, use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        st.subheader("Distribución por Categoría (pastel)")
        fig = px.pie(df_f, names="Categoria", title="Proporción de registros por categoría")
        st.plotly_chart(fig, use_container_width=True)

    with col4:
        st.subheader("Valor vs Población Total (dispersión)")
        fig = px.scatter(df_f, x="Poblacion_Total", y="Valor", color="Categoria",
                          hover_data=["Estado", "Condado"],
                          title="Relación entre población y valor del indicador")
        st.plotly_chart(fig, use_container_width=True)

    col5, col6 = st.columns(2)
    with col5:
        st.subheader("Outliers de 'Valor' por Categoría (boxplot)")
        fig = px.box(df_f, x="Categoria", y="Valor", color="Categoria",
                     title="Distribución y outliers por categoría")
        st.plotly_chart(fig, use_container_width=True)

    with col6:
        st.subheader("Top 15 condados con mayor valor (línea)")
        top_condados = df_f.sort_values("Valor", ascending=False).drop_duplicates("Condado").head(15)
        fig = px.line(top_condados, x="Condado", y="Valor", markers=True,
                      title="Top 15 condados con mayor prevalencia")
        fig.update_xaxes(tickangle=45)
        st.plotly_chart(fig, use_container_width=True)

    if "Latitud" in df_f.columns:
        st.subheader("Mapa geográfico de los registros filtrados")
        fig = px.scatter_geo(df_f.dropna(subset=["Latitud", "Longitud"]),
                              lat="Latitud", lon="Longitud", color="Categoria",
                              hover_name="Condado", scope="usa",
                              title="Ubicación geográfica de los indicadores")
        st.plotly_chart(fig, use_container_width=True)

# =========================================================
# ⬇️ EXPORTACIÓN DE DATOS
# =========================================================
elif menu == "⬇️ Exportación":
    st.header("Exportación del Dataset Procesado")
    df_exp = df_raw.rename(columns=RENOMBRES).copy()
    for c in ["Anio", "Valor", "Limite_Inferior", "Limite_Superior", "Poblacion_Total", "Poblacion_18mas"]:
        if c in df_exp.columns:
            df_exp[c] = pd.to_numeric(df_exp[c], errors="coerce")
    df_exp = df_exp.dropna(subset=["Valor"]).drop_duplicates()

    st.dataframe(df_exp.head(30))
    st.write(f"Filas a exportar: **{df_exp.shape[0]}** | Columnas: **{df_exp.shape[1]}**")

    csv = df_exp.to_csv(index=False).encode("utf-8")
    st.download_button(
        "⬇️ Descargar CSV",
        data=csv,
        file_name="cdc_places_procesado.csv",
        mime="text/csv"
    )

    buffer_excel = io.BytesIO()
    with pd.ExcelWriter(buffer_excel, engine="openpyxl") as writer:
        df_exp.to_excel(writer, index=False, sheet_name="datos_procesados")
    st.download_button(
        "⬇️ Descargar Excel",
        data=buffer_excel.getvalue(),
        file_name="cdc_places_procesado.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
