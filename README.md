# Generador de plantillas Payhawk → Prinex

Aplicación web hecha con [Streamlit](https://streamlit.io/) que convierte el Excel de gastos exportado desde **Payhawk** en los dos ficheros CSV necesarios para importar los asientos contables en **Prinex**:

1. `plantilla_diario_prinex.csv`: los apuntes del diario contable.
2. `plantilla_centro_coste.csv`: el reparto de cada apunte por centro de coste.

Link para verlo: https://app-payhawk-desarrollosalas.streamlit.app

## Contexto

Payhawk es la herramienta de gestión de gastos y tarjetas corporativas. Cada gasto se exporta como **dos líneas contables** (cargo y abono). Prinex, el ERP contable, no acepta ese Excel tal cual: necesita un formato concreto de columnas, fechas `dd/mm/aaaa`, la cuenta separada de la subcuenta, números de documento correlativos y un fichero aparte con los centros de coste.

Esta aplicación automatiza esa transformación, que antes se hacía a mano.

La aplicación se usa para tres empresas del grupo, que tratan el centro de coste de forma distinta:

| Empresa | Centro de coste, línea 1 de cada documento | Centro de coste, línea 2 |
|---|---|---|
| **Salas Plushabit** | Valor que trae Payhawk en la columna `CENTRO DE COSTE` (p. ej. `DESP15`). Si viene vacío, se queda vacío. | `SP999` |
| **Salas Support** | Siempre `DESP11`, en **todas** las líneas 1, aunque Payhawk lo traiga vacío o con otro valor. | `SP999` |
| **Fundació Privada Nou Lloc** | `DESP16` en **todas** las líneas 1, **excepto** los gastos de *Jordi Purra Clara* y *Lydia Granados Gómez*, que llevan `DESP22`. La persona se identifica por su ID de Payhawk, que se lee de la columna `ID EMPLEADO` del Excel. | `SP999` |

> **Cuentas fijas en Fundació:** en la plantilla de diario, Fundació lleva siempre estas cuentas según el signo, exporte lo que exporte Payhawk:
>
> | Signo | CUENTA | SUBCUENTA |
> |---|---|---|
> | `D` (Debe) | `6292` | `0000100` |
> | `H` (Haber) | `5720` | `0000500` |

> **Requisito para Fundació:** la plantilla de exportación de Payhawk de Fundació debe incluir una columna `ID EMPLEADO` con el ID de la persona del gasto. Tiene que ir **al final**, después de las columnas actuales, porque la aplicación lee las primeras columnas por posición. El ID se compara sin distinguir mayúsculas ni espacios.

### Alcance: solución temporal

Esta aplicación es una **solución puente**. A propósito, **no se va a construir un motor genérico de reglas** (configuración de empresas o centros de coste desde base de datos, reglas parametrizables, etc.): cuando **Business Central** esté operativo, este proceso se migrará allí.

Por eso las reglas de cada empresa están escritas directamente en el código, como constantes en [app.py](app.py). Así la herramienta sigue siendo simple y fácil de mantener mientras se usa. Los cambios futuros deberían ser mínimos y limitarse a lo imprescindible hasta la migración.

## Uso

1. Abre la aplicación (ver [Ejecución](#ejecución)).
2. **Paso 1. Seleccionar empresa**: elige *Salas Plushabit*, *Salas Support* o *Fundació Privada Nou Lloc*.
3. **Paso 2. Cargar archivo**: sube el `.xlsx` exportado de Payhawk.
4. **Paso 3. Generar plantillas**: pulsa **✨ Generar Plantillas**. La aplicación va mostrando cada paso del proceso y cuántas filas ha descartado.
5. Descarga los dos CSV y revisa la vista previa en los desplegables.

> Si cambias de empresa después de generar, los botones de descarga desaparecen y hay que volver a pulsar *Generar Plantillas*. Así no se descargan ficheros generados con la empresa equivocada.

## Qué hace el proceso, paso a paso

Toda la lógica está en la función `procesar_datos()` de [app.py](app.py).

### 0. Limpieza inicial
- Elimina las filas con `CUENTA` vacía.
- Elimina las filas en las que `CODIGO SOCIEDAD`, `EJERCICIO` y `DIARIO` están vacías a la vez.

### 1. Validación
- Comprueba que el Excel contiene la columna `CODIGO SOCIEDAD`. Si no la tiene, se da por hecho que no es un fichero de Payhawk válido y se muestra un error.

### 2. Transformación de datos
- **Fechas**: se convierten a `dd/mm/aaaa`. Payhawk exporta cada fecha con un formato distinto, y la app lee cada una con su formato exacto (constante `FORMATOS_FECHA_PAYHAWK`) para no intercambiar nunca día y mes:
  - `FECHA ASIENTO`: `mm/dd/aaaa` (p. ej. `11/16/2026`).
  - `FECHA LIQUIDACION`: `dd-mm-aaaa` (p. ej. `17-11-2026`).

  Si algún valor no tiene el formato esperado, se deja tal cual y la app muestra un aviso para revisarlo. Si Payhawk cambia el formato de exportación, hay que actualizar `FORMATOS_FECHA_PAYHAWK`.
- **Cuenta / subcuenta**: `CUENTA` viene como `6290-001`. Se separa en `CUENTA = 6290` y `SUBCUENTA = 001`. Si la cuenta no lleva guion (p. ej. `57200000500`, como en Fundació), se deja entera en `CUENTA` y `SUBCUENTA` queda vacía.
- **Cuentas fijas (solo Fundació)**: según el `SIGNO`, `D` pasa a `6292` / `0000100` y `H` a `5720` / `0000500` (constante `CUENTAS_FUNDACIO`).
- **Comprobación de parejas**: si después de la limpieza las líneas no van en parejas 1-2, la app avisa, porque los asientos quedarían descuadrados.
- **Número de documento**: se numera de dos en dos (1, 1, 2, 2, 3, 3…), porque cada gasto son dos líneas.

### 3. Plantilla de diario Prinex
- Se crea con las cabeceras de `CABEZALES_PRINEX` y se rellena con las 13 primeras columnas del Excel de Payhawk.
- `FECHA ASIENTO` se sustituye por `FECHA LIQUIDACION`.
- `FECHA VALOR` se deja vacía.
- Los códigos numéricos (`CODIGO SOCIEDAD`, `EJERCICIO`, `DIARIO`, `NUM LINEA`) se guardan como texto sin decimales (`1`, no `1.0`).
- `IMPORTE` se escribe con **coma decimal**, dos decimales y sin separador de miles (`16.68` → `16,68`, `1234.5` → `1234,50`), porque Prinex interpreta el punto como separador de miles. Esto aplica a las dos plantillas y a todas las empresas. Si Payhawk exporta el importe como texto (p. ej. `16,68`), se deja tal cual.

### 4. Plantilla de centro de coste
- Columnas: `CODIGO SOCIEDAD`, `EJERCICIO`, `CODIGO DIARIO`, `NUMERO DOCUMENTO`, `NÚMERO LINEA`, `CENTRO DE COSTE`, `IMPORTE`, `MONEDA`.
- Se toma el `CENTRO DE COSTE` de Payhawk y se copia a todas las líneas del mismo documento.
- Después se aplica la regla de la empresa seleccionada (ver la tabla de [Contexto](#contexto)):
  - **Salas Support**: todas las líneas que no son la 2 pasan a `DESP11`.
  - **Fundació Privada Nou Lloc**: todas las líneas que no son la 2 pasan a `DESP16`, salvo las de los IDs de `PERSONAS_EXCEPCION_FUNDACIO`, que pasan a `DESP22`.
  - **Todas las empresas**: la línea 2 pasa a `SP999`.

### Formato de salida
- CSV separado por `;`, con codificación `UTF-8 con BOM` (`utf-8-sig`) para que Excel muestre bien las tildes.

## Configuración

Los valores fijos están al principio de [app.py](app.py):

```python
EMPRESA_PLUSHABIT = "Salas Plushabit"
EMPRESA_SUPPORT = "Salas Support"
EMPRESA_FUNDACIO = "Fundació Privada Nou Lloc"

CENTRO_COSTE_SUPPORT = "DESP11"                 # Línea 1 en Salas Support
CENTRO_COSTE_FUNDACIO = "DESP16"                # Línea 1 en Fundació (por defecto)
CENTRO_COSTE_FUNDACIO_EXCEPCION = "DESP22"      # Línea 1 en Fundació para las personas de la lista
PERSONAS_EXCEPCION_FUNDACIO = {                 # ID de Payhawk → nombre (solo informativo)
    "736478d2-9051-7053-5721-2790a373d9d6": "Jordi Purra Clara",
    "53843822-30f1-7044-f920-1de6f1c5cb1d": "Lydia Granados Gómez",
}
COLUMNA_PERSONA = "ID EMPLEADO"                 # Columna de Payhawk con el ID de la persona
CUENTAS_FUNDACIO = {                            # Fundació: (CUENTA, SUBCUENTA) según el signo
    "D": ("6292", "0000100"),                   # Debe
    "H": ("5720", "0000500"),                   # Haber
}
CENTRO_COSTE_CONTRAPARTIDA = "SP999"            # Línea 2 (todas las empresas)
```

Para cambiar un centro de coste basta con editar estas constantes. Para añadir o quitar personas con `DESP22`, edita `PERSONAS_EXCEPCION_FUNDACIO` (lo que cuenta es el ID, el nombre es solo para saber de quién es). Para añadir otra empresa, súmala a la lista `EMPRESAS` y añade su regla en el paso 4 de `procesar_datos()`.

## Ejecución

### Requisitos
- Python 3.10 o superior.
- Las dependencias de [requirements.txt](requirements.txt) (Streamlit, pandas, numpy, openpyxl…).

### En local

```bash
pip install -r requirements.txt
streamlit run app.py
```

La aplicación se abre en `http://localhost:8501`.

### Con Dev Container / Codespaces
El repositorio incluye [.devcontainer/devcontainer.json](.devcontainer/devcontainer.json): al abrirlo en VS Code (Dev Containers) o en GitHub Codespaces, se instalan las dependencias y se arranca Streamlit automáticamente en el puerto 8501.

## Estructura del repositorio

```
.
├── app.py              # Aplicación Streamlit: interfaz y lógica de transformación
├── requirements.txt    # Dependencias de Python
├── .devcontainer/      # Configuración del entorno de desarrollo (Dev Container / Codespaces)
└── README.md
```

## Errores habituales

| Mensaje | Causa | Solución |
|---|---|---|
| `El archivo PAYHAWK no es correcto. No se encontró la columna 'CODIGO SOCIEDAD'` | El Excel no es el export de Payhawk o tiene otras cabeceras. | Exporta de nuevo desde Payhawk con la plantilla contable. |
| `⚠️ Debes cargar el archivo Payhawk…` | Se ha pulsado *Generar* sin subir ningún fichero. | Sube el `.xlsx` primero. |
| `Error: 'CENTRO DE COSTE'` | Falta la columna `CENTRO DE COSTE` en el Excel. | Revisa la exportación de Payhawk. |
| `Para Fundació Privada Nou Lloc el archivo de Payhawk debe tener la columna 'ID EMPLEADO'…` | La plantilla de exportación de Fundació no incluye la columna con el ID de la persona. | Añade al final de la plantilla de Payhawk una columna `ID EMPLEADO` con la variable del ID del empleado, publícala y vuelve a exportar. |
| Todas las líneas 1 de Fundació salen `DESP16`, también las de Jordi o Lydia | La columna `ID EMPLEADO` trae otro identificador (p. ej. el ID externo en lugar del ID de Payhawk) o está vacía. | Comprueba en el Excel que los IDs coinciden con los de `PERSONAS_EXCEPCION_FUNDACIO`. |
| `⚠️ Las líneas no van en parejas 1-2…` | Alguna línea venía con la `CUENTA` vacía desde Payhawk y se ha eliminado en la limpieza, así que el asiento queda descuadrado. | Revisa en Payhawk que todos los tipos de gasto de esa empresa tengan cuenta asignada y vuelve a exportar. |
| `<n> valores de 'FECHA …' no tienen el formato esperado…` | Payhawk ha exportado esa fecha con otro formato. | Revisa esas fechas o actualiza `FORMATOS_FECHA_PAYHAWK`. |
| Prinex carga importes multiplicados (p. ej. `16.68` como `1668`) | El CSV se generó con una versión anterior que escribía el importe con punto decimal. | Vuelve a generar las plantillas: ahora `IMPORTE` sale con coma (`16,68`). |
| `nan` en `CODIGO SOCIEDAD` del CSV | Esa columna viene vacía en el Excel de Payhawk. | Revisa la configuración de la exportación en Payhawk. |
