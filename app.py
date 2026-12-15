# IMPORTAR LIBRERÍAS NECESARIAS
import streamlit as st
import pandas as pd
from io import BytesIO
import numpy as np
import time

# CABEZALES DE PRINEX PREDEFINIDOS
CABEZALES_PRINEX = [
    "CODIGO SOCIEDAD", "EJERCICIO", "DIARIO", "NUM DOCUMENTO", "NUM LINEA",
    "FECHA ASIENTO", "CUENTA", "SUBCUENTA", "IMPORTE", "SIGNO", "MONEDA",
    "CONCEPTO", "FECHA VALOR", "CONCEPTO TESORERO", "INSTRUMENTO TESORERO",
    "MÉTODO REPARTO", "CÓDIGO REPARTO"
]

# EMPRESAS DISPONIBLES
EMPRESA_PLUSHABIT = "Salas Plushabit"
EMPRESA_SUPPORT = "Salas Support"
EMPRESA_FUNDACIO = "Fundació Privada Nou Lloc"
EMPRESAS = [EMPRESA_PLUSHABIT, EMPRESA_SUPPORT, EMPRESA_FUNDACIO]

# CENTROS DE COSTE FIJOS
CENTRO_COSTE_SUPPORT = "DESP11"   # Línea 1 de cada documento en Salas Support
CENTRO_COSTE_FUNDACIO = "DESP16"  # Línea 1 de cada documento en Fundació (por defecto)
CENTRO_COSTE_FUNDACIO_EXCEPCION = "DESP22"  # Línea 1 en Fundació para las personas de la lista
# IDs de Payhawk de las personas de Fundació con DESP22 (el nombre es solo informativo)
PERSONAS_EXCEPCION_FUNDACIO = {
    "736478d2-9051-7053-5721-2790a373d9d6": "Jordi Purra Clara",
    "53843822-30f1-7044-f920-1de6f1c5cb1d": "Lydia Granados Gómez",
}
COLUMNA_PERSONA = "ID EMPLEADO"   # Columna del Excel de Payhawk con el ID de la persona
CENTRO_COSTE_CONTRAPARTIDA = "SP999"  # Línea 2 de cada documento (todas las empresas)

# CUENTAS FIJAS DE FUNDACIÓ SEGÚN EL SIGNO: (CUENTA, SUBCUENTA)
CUENTAS_FUNDACIO = {
    "D": ("6292", "0000100"),  # Debe
    "H": ("5720", "0000500"),  # Haber
}

# FORMATO DE LAS FECHAS EN EL EXCEL DE PAYHAWK
FORMATOS_FECHA_PAYHAWK = {
    "FECHA ASIENTO": "%m/%d/%Y",      # p. ej. 11/16/2026 (mes/día/año)
    "FECHA LIQUIDACION": "%d-%m-%Y",  # p. ej. 17-11-2026 (día-mes-año)
}


def formatear_importe(valor):
    """Importe con coma decimal y dos decimales (16.68 → "16,68"), como lo lee Prinex.
    Sin separador de miles: Prinex tomaría el punto como miles. Los textos se dejan tal cual."""
    if pd.isna(valor):
        return ""
    if isinstance(valor, (int, float, np.integer, np.floating)) and not isinstance(valor, bool):
        return f"{valor:.2f}".replace(".", ",")
    return str(valor)


def normalizar_id(valor):
    """Minúsculas y sin espacios, para comparar IDs."""
    if pd.isna(valor):
        return ""
    return str(valor).strip().lower()

def procesar_datos(df_payhawk, df_prinex, empresa=EMPRESA_PLUSHABIT):

    df_payhawk.columns = df_payhawk.columns.str.strip()
    df_prinex.columns = df_prinex.columns.str.strip()

    # -------------------------
    # LIMPIEZA INICIAL DE FILAS
    # -------------------------
    st.write("0. Eliminando filas vacías según reglas...")

    # Filas con CUENTA vacía
    filas_cuenta_vacia = df_payhawk['CUENTA'].isna() | (df_payhawk['CUENTA'] == '')
    num_cuenta_vacia = filas_cuenta_vacia.sum()
    df_payhawk = df_payhawk[~filas_cuenta_vacia]

    # Filas donde CODIGO SOCIEDAD, EJERCICIO y DIARIO estén todas vacías
    columnas_check = ['CODIGO SOCIEDAD', 'EJERCICIO', 'DIARIO']
    columnas_check_existentes = [col for col in columnas_check if col in df_payhawk.columns]

    if columnas_check_existentes:
        filas_todas_vacias = df_payhawk[columnas_check_existentes].isnull().all(axis=1)
        num_todas_vacias = filas_todas_vacias.sum()
        df_payhawk = df_payhawk[~filas_todas_vacias]
    else:
        num_todas_vacias = 0

    filas_restantes = len(df_payhawk)

    # Cada gasto son dos líneas (1 y 2). Si la limpieza ha quitado una de las dos,
    # los asientos quedarían descuadrados y la numeración de documentos se desplazaría.
    if 'NUM LINEA' in df_payhawk.columns and filas_restantes > 0:
        lineas = df_payhawk['NUM LINEA'].astype(str).str.replace(r'\.0$', '', regex=True).tolist()
        patron_esperado = ['1', '2'] * (len(lineas) // 2) + ['1'] * (len(lineas) % 2)
        if lineas != patron_esperado:
            st.warning(
                f"⚠️ Las líneas no van en parejas 1-2 (líneas 1: {lineas.count('1')}, líneas 2: {lineas.count('2')}). "
                "Normalmente es porque alguna línea tenía la CUENTA vacía en Payhawk y se ha eliminado. "
                "Los asientos saldrán descuadrados: revisa la asignación de cuentas en Payhawk antes de cargar en Prinex."
            )

    st.info(f"Filas eliminadas por CUENTA vacía: {num_cuenta_vacia}")
    st.info(f"Filas eliminadas por CODIGO SOCIEDAD, EJERCICIO y DIARIO vacíos: {num_todas_vacias}")
    st.info(f"Filas restantes después de limpieza inicial: {filas_restantes}")

    # -------------------------
    # VALIDACIÓN
    # -------------------------
    st.write("1. Validando archivo Payhawk...")

    if 'CODIGO SOCIEDAD' not in df_payhawk.columns:
        raise ValueError("El archivo PAYHAWK no es correcto. No se encontró la columna 'CODIGO SOCIEDAD'.")

    if empresa == EMPRESA_FUNDACIO and COLUMNA_PERSONA not in df_payhawk.columns:
        raise ValueError(
            f"Para {EMPRESA_FUNDACIO} el archivo de Payhawk debe tener la columna '{COLUMNA_PERSONA}' "
            f"con el ID de la persona, para asignar {CENTRO_COSTE_FUNDACIO_EXCEPCION} a "
            f"{', '.join(PERSONAS_EXCEPCION_FUNDACIO.values())}. Añádela al final de la plantilla de exportación de Payhawk."
        )
    
    st.write("✅ Archivo validado correctamente.")

    # -------------------------
    # PROCESAMIENTO
    # -------------------------
    st.write("2. Procesando y enriqueciendo datos de PAYHAWK...")

    # --- CORRECCIÓN FECHAS ---
    # Payhawk exporta cada fecha con un formato distinto. Se indica el formato exacto
    # para que pandas no tenga que adivinarlo (podría intercambiar día y mes).
    for fecha_col, formato in FORMATOS_FECHA_PAYHAWK.items():
        if fecha_col in df_payhawk.columns:

            fechas = pd.to_datetime(
                df_payhawk[fecha_col],
                errors='coerce',
                format=formato
            )

            # avisar de las fechas que no tienen el formato esperado
            no_convertidas = fechas.isna() & df_payhawk[fecha_col].notna()
            if no_convertidas.any():
                st.warning(
                    f"{no_convertidas.sum()} valores de '{fecha_col}' no tienen el formato esperado "
                    f"({formato}) y se dejan tal cual. Revísalos antes de cargar en Prinex."
                )

            # fallback por si algún valor no convierte (las celdas vacías quedan vacías, no "nan")
            fallback = df_payhawk[fecha_col].astype(str).where(df_payhawk[fecha_col].notna(), '')

            # convertir SIEMPRE a dd/mm/yyyy
            df_payhawk[fecha_col] = fechas.dt.strftime('%d/%m/%Y')
            df_payhawk[fecha_col] = df_payhawk[fecha_col].fillna(fallback)

    # Procesar CUENTA y SUBCUENTA
    if 'CUENTA' in df_payhawk.columns:
        split_data = df_payhawk['CUENTA'].astype(str).str.split('-', n=1, expand=True)
        df_payhawk['CUENTA'] = split_data[0]
        # si ninguna cuenta lleva guion (p. ej. "57200000500"), no hay subcuenta
        if 1 in split_data.columns:
            subcuenta_data = split_data[1].fillna('')
        else:
            subcuenta_data = pd.Series('', index=split_data.index)
        if 'SUBCUENTA' in df_payhawk.columns:
            df_payhawk['SUBCUENTA'] = subcuenta_data
        else:
            pos_cuenta = df_payhawk.columns.get_loc('CUENTA')
            df_payhawk.insert(pos_cuenta + 1, 'SUBCUENTA', subcuenta_data)

    # Numerar documentos
    num_filas = len(df_payhawk)
    if num_filas > 0:
        contador = np.repeat(np.arange(1, (num_filas // 2) + 2), 2)[:num_filas]
        df_payhawk['NUM DOCUMENTO'] = contador

    columna_g_nombre = df_payhawk.columns[6]
    df_payhawk[columna_g_nombre] = df_payhawk[columna_g_nombre].astype(str).str.split('-', n=1, expand=True)[0]

    # Fundació → cuenta y subcuenta fijas según el signo (Debe / Haber)
    if empresa == EMPRESA_FUNDACIO and 'SIGNO' in df_payhawk.columns:
        signo = df_payhawk['SIGNO'].astype(str).str.strip().str.upper()
        for valor_signo, (cuenta, subcuenta) in CUENTAS_FUNDACIO.items():
            filas = signo == valor_signo
            df_payhawk.loc[filas, 'CUENTA'] = cuenta
            df_payhawk.loc[filas, 'SUBCUENTA'] = subcuenta
            st.info(f"Empresa {EMPRESA_FUNDACIO}: {filas.sum()} líneas con SIGNO {valor_signo} → CUENTA {cuenta}, SUBCUENTA {subcuenta}.")

    st.write("✅ Procesamiento completado.")

    # -------------------------
    # GENERACIÓN DE PLANTILLAS
    # -------------------------
    st.write("3. Generando plantilla PRINEX principal...")

    df_prinex_final = pd.DataFrame(columns=df_prinex.columns, index=range(len(df_payhawk)))

    # Asignar columnas principales
    columnas_fuente = df_payhawk.columns[:13]
    columnas_destino = df_prinex_final.columns[:13]
    df_prinex_final[columnas_destino] = df_payhawk[columnas_fuente].values

    # **FECHA ASIENTO = FECHA LIQUIDACION**
    if 'FECHA LIQUIDACION' in df_payhawk.columns:
        df_prinex_final['FECHA ASIENTO'] = df_payhawk['FECHA LIQUIDACION'].values

    df_prinex_final['FECHA VALOR'] = ""

    # asegurar existencia de CÓDIGO REPARTO
    if 'CÓDIGO REPARTO' not in df_prinex_final.columns:
        df_prinex_final['CÓDIGO REPARTO'] = ""

    # convertir columnas críticas a string
    for col in ['CODIGO SOCIEDAD', 'EJERCICIO', 'DIARIO', 'NUM LINEA']:
        if col in df_prinex_final.columns:
            df_prinex_final[col] = df_prinex_final[col].apply(
                lambda x: str(int(x)) if pd.notnull(x) and str(x).replace('.0','').isdigit() else str(x)
            )

    # IMPORTE con coma decimal: Prinex interpreta el punto como separador de miles
    if 'IMPORTE' in df_prinex_final.columns:
        df_prinex_final['IMPORTE'] = df_prinex_final['IMPORTE'].apply(formatear_importe)

    st.write("✅ Plantilla PRINEX generada.")

    # -------------------------
    # PLANTILLA CENTRO DE COSTE
    # -------------------------
    st.write("4. Generando plantilla de Centro de Coste...")

    df_cc = df_prinex_final.copy()

    # Asignar CENTRO DE COSTE desde payhawk
    df_cc['CENTRO DE COSTE'] = df_payhawk['CENTRO DE COSTE'].values

    # Duplicados → mismo centro de coste
    for num_doc in df_cc['NUM DOCUMENTO'].unique():
        mask = df_cc['NUM DOCUMENTO'] == num_doc
        centro_val = df_cc.loc[mask, 'CENTRO DE COSTE'].iloc[0]
        df_cc.loc[mask, 'CENTRO DE COSTE'] = centro_val

    mapa_renombre = {
        'DIARIO': 'CODIGO DIARIO',
        'NUM DOCUMENTO': 'NUMERO DOCUMENTO',
        'NUM LINEA': 'NÚMERO LINEA'
    }
    df_cc = df_cc.rename(columns=mapa_renombre)

    columnas_cc = [
        'CODIGO SOCIEDAD', 'EJERCICIO', 'CODIGO DIARIO',
        'NUMERO DOCUMENTO', 'NÚMERO LINEA', 'CENTRO DE COSTE',
        'IMPORTE', 'MONEDA'
    ]

    df_cc = df_cc[columnas_cc]

    # conversiones a string
    for col in ['CODIGO SOCIEDAD', 'EJERCICIO', 'CODIGO DIARIO', 'NÚMERO LINEA']:
        if col in df_cc.columns:
            df_cc[col] = df_cc[col].apply(
                lambda x: str(int(x)) if pd.notnull(x) and str(x).replace('.0','').isdigit() else str(x)
            )

    # sustituir CENTRO DE COSTE por SP999 cuando NÚMERO LINEA = "2"
    if 'NÚMERO LINEA' in df_cc.columns:
        es_linea_2 = df_cc['NÚMERO LINEA'] == '2'

        # Salas Support → todas las líneas que no son la 2 llevan DESP11
        if empresa == EMPRESA_SUPPORT:
            df_cc.loc[~es_linea_2, 'CENTRO DE COSTE'] = CENTRO_COSTE_SUPPORT
            st.info(f"Empresa {EMPRESA_SUPPORT}: CENTRO DE COSTE = {CENTRO_COSTE_SUPPORT} en {(~es_linea_2).sum()} filas.")

        # Fundació → línea 1 lleva DESP16, salvo las personas de la lista, que llevan DESP22
        elif empresa == EMPRESA_FUNDACIO:
            excepciones = {normalizar_id(i) for i in PERSONAS_EXCEPCION_FUNDACIO}
            es_excepcion = pd.Series(
                [normalizar_id(i) in excepciones for i in df_payhawk[COLUMNA_PERSONA]],
                index=df_cc.index,
            )
            df_cc.loc[~es_linea_2, 'CENTRO DE COSTE'] = CENTRO_COSTE_FUNDACIO
            df_cc.loc[~es_linea_2 & es_excepcion, 'CENTRO DE COSTE'] = CENTRO_COSTE_FUNDACIO_EXCEPCION
            num_excepcion = (~es_linea_2 & es_excepcion).sum()
            st.info(
                f"Empresa {EMPRESA_FUNDACIO}: CENTRO DE COSTE = {CENTRO_COSTE_FUNDACIO} en "
                f"{(~es_linea_2).sum() - num_excepcion} filas y {CENTRO_COSTE_FUNDACIO_EXCEPCION} en {num_excepcion} filas."
            )

        df_cc.loc[es_linea_2, 'CENTRO DE COSTE'] = CENTRO_COSTE_CONTRAPARTIDA

    st.write("✅ Plantilla Centro de Coste generada.")
    return df_prinex_final, df_cc



def convertir_df_a_csv(df):
    return df.to_csv(index=False, sep=';', encoding='utf-8-sig').encode('utf-8-sig')


# -------------------------
# CONFIGURACIÓN DE PÁGINA
# -------------------------
st.set_page_config(page_title="Generador de Plantillas", layout="centered")
st.markdown("<h1 style='text-align: center;'>📄 Generador de plantillas PayHawk - Prinex</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align: center;'>Carga el archivo de Payhawk para generar las plantillas de importación.</p>", unsafe_allow_html=True)

# -------------------------
# VARIABLES DE SESIÓN
# -------------------------
if 'procesado' not in st.session_state:
    st.session_state.procesado = False
    st.session_state.csv_prinex = None
    st.session_state.csv_cc = None
    st.session_state.df_prinex_head = None
    st.session_state.df_cc_head = None

# -------------------------
# SELECCIÓN DE EMPRESA
# -------------------------
st.header("1. Seleccionar Empresa")
empresa = st.radio(
    "¿De qué empresa es el archivo de Payhawk?",
    EMPRESAS,
    horizontal=True,
    key="empresa",
    on_change=lambda: st.session_state.update(procesado=False),
)

st.divider()

# -------------------------
# CARGA DE ARCHIVO PAYHAWK
# -------------------------
st.header("2. Cargar Archivo Payhawk")
archivo_payhawk = st.file_uploader("Selecciona el archivo de Payhawk (.xlsx)", type=['xlsx'], key="payhawk")

st.divider()

# -------------------------
# GENERAR PLANTILLAS
# -------------------------
st.header("3. Generar las Plantillas")

if st.button("✨ Generar Plantillas", type="primary"):

    if archivo_payhawk is not None:
        try:
            tiempo_inicio = time.time()

            df_payhawk = pd.read_excel(archivo_payhawk, engine='openpyxl')
            df_prinex = pd.DataFrame(columns=CABEZALES_PRINEX)

            with st.spinner("Procesando datos..."):
                df_final_prinex, df_final_cc = procesar_datos(df_payhawk, df_prinex, empresa)

            tiempo_fin = time.time()
            st.success(f"¡Proceso completado en {tiempo_fin - tiempo_inicio:.2f} segundos!")

            st.session_state.csv_prinex = convertir_df_a_csv(df_final_prinex)
            st.session_state.csv_cc = convertir_df_a_csv(df_final_cc)
            st.session_state.df_prinex_head = df_final_prinex.head()
            st.session_state.df_cc_head = df_final_cc.head()
            st.session_state.procesado = True

        except Exception as e:
            st.error(f"Error: {e}")
            st.session_state.procesado = False

    else:
        st.warning("⚠️ Debes cargar el archivo Payhawk antes de generar las plantillas.")


# -------------------------
# BOTONES DE DESCARGA
# -------------------------
if st.session_state.procesado:

    st.subheader(f"Descargar Archivos para Prinex ({st.session_state.empresa})")

    st.download_button(
        label="📥 Descargar Plantilla Diario Prinex (.csv)",
        data=st.session_state.csv_prinex,
        file_name="plantilla_diario_prinex.csv",
        mime="text/csv"
    )

    st.download_button(
        label="📥 Descargar Centro de Coste (.csv)",
        data=st.session_state.csv_cc,
        file_name="plantilla_centro_coste.csv",
        mime="text/csv"
    )


# -------------------------
# MOSTRAR TABLAS
# -------------------------
if st.session_state.procesado:

    with st.expander("Plantilla Principal"):
        st.dataframe(st.session_state.df_prinex_head)

    with st.expander("Plantilla Centro de Coste"):
        st.dataframe(st.session_state.df_cc_head)
