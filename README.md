# Explorador automático de datos

Aplicación web creada con Streamlit para cargar archivos tabulares y ejecutar automáticamente un análisis exploratorio de datos, sin depender de conjuntos de datos predeterminados ni rutas fijas.

## Funcionalidades

- Carga de archivos desde el navegador.
- Limpieza de espacios en encabezados e identificación tentativa de fechas.
- Filtros interactivos por fecha, categoría y rango numérico.
- Indicadores de filas, columnas, duplicados y celdas faltantes.
- Clasificación analítica de variables.
- Revisión de duplicados y valores faltantes.
- Estadísticas descriptivas numéricas y categóricas.
- Histogramas, diagramas de caja y gráficos de frecuencia con Plotly.
- Correlaciones de Pearson, Spearman y Kendall.
- Detección de valores atípicos mediante rango intercuartílico.
- Tabla interactiva y selección de columnas visibles.
- Descarga de datos filtrados y valores atípicos en CSV UTF-8 con BOM.

## Formatos admitidos

- CSV
- XLSX, procesado con `openpyxl`
- XLS, procesado con `xlrd`

## Estructura del repositorio

```text
explorador-automatico-datos/
├── app.py
├── requirements.txt
└── README.md
```

El proyecto no incluye datasets.

## Instalación

Se recomienda Python 3.11 o 3.12.

```bash
python -m venv .venv
```

Activación en Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Activación en macOS o Linux:

```bash
source .venv/bin/activate
```

Instale las dependencias:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Ejecución local

```bash
streamlit run app.py
```

Abra `http://localhost:8501` si el navegador no se inicia automáticamente.

## Despliegue en Streamlit Community Cloud

1. Cree un repositorio en GitHub y suba los tres archivos a la raíz.
2. Inicie sesión en [Streamlit Community Cloud](https://share.streamlit.io/).
3. Seleccione **Create app**.
4. Elija el repositorio, la rama y `app.py` como archivo principal.
5. En la configuración avanzada, seleccione una versión compatible de Python, preferiblemente 3.12.
6. Pulse **Deploy**.

La aplicación no utiliza secretos, claves ni archivos de configuración adicionales.

## Privacidad y tratamiento responsable

Los archivos se procesan durante la sesión de la aplicación y este proyecto no los guarda deliberadamente en almacenamiento permanente. Aun así, evite cargar información personal, confidencial o sensible, especialmente en despliegues públicos. El análisis es exploratorio y no sustituye la revisión de una persona experta. Una correlación no implica causalidad. Un valor atípico no necesariamente representa un error.

## Limitaciones conocidas

- La codificación y el separador de archivos CSV se detectan automáticamente, pero archivos especialmente irregulares pueden requerir corrección previa.
- Solo se analiza la primera hoja de un libro de Excel.
- El reconocimiento automático de fechas se limita a columnas cuyo nombre contiene `fecha` o `date` y exige una proporción mínima de conversiones válidas.
- Los archivos muy grandes pueden superar la memoria disponible del equipo o del servicio de despliegue.
- Las variables de texto de alta cardinalidad pueden generar gráficos poco informativos; la visualización se limita a 30 categorías.
- La detección IQR es un criterio estadístico general y debe interpretarse según el dominio.
- Los filtros conservan valores faltantes en fechas y variables numéricas, tal como se indica en la interfaz.
# Data_Explorer
