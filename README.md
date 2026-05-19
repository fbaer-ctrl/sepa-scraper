# SEPA Scraper

Descarga automática del ZIP diario del SEPA (Precios Claros) y volcado en Google Sheets.

## Setup — paso a paso

### 1. Crear el repositorio en GitHub
1. Andá a github.com y creá una cuenta si no tenés
2. Creá un nuevo repositorio (New repository) → nombre: `sepa-scraper` → Public → Create
3. Subí estos archivos:
   - `sepa_scraper.py`
   - `requirements.txt`
   - `.github/workflows/sepa_daily.yml`

### 2. Crear Google Service Account
1. Andá a console.cloud.google.com
2. Creá un proyecto nuevo (o usá uno existente)
3. Habilitá la API de Google Sheets: APIs & Services → Enable APIs → buscar "Google Sheets API" → Enable
4. Habilitá la API de Google Drive: igual que arriba pero "Google Drive API"
5. Creá una Service Account: IAM & Admin → Service Accounts → Create Service Account
   - Nombre: `sepa-scraper`
   - Role: Editor
6. Creá una clave JSON: click en la service account → Keys → Add Key → JSON → Create
   - Te descarga un archivo `.json` — **guardalo, lo necesitás**

### 3. Dar acceso al Sheet
1. Abrí el archivo JSON descargado y copiá el campo `client_email` (algo como `sepa-scraper@proyecto.iam.gserviceaccount.com`)
2. Abrí tu Google Sheet → Compartir → pegá ese email → Editor → Enviar

### 4. Configurar los Secrets en GitHub
En tu repositorio de GitHub → Settings → Secrets and variables → Actions → New repository secret:

**Secret 1: SHEET_ID**
- Name: `SHEET_ID`
- Value: el ID de tu Google Sheet (es el string largo en la URL: `docs.google.com/spreadsheets/d/[ESTE_ES_EL_ID]/edit`)

**Secret 2: GOOGLE_CREDS**
- Name: `GOOGLE_CREDS`
- Value: el contenido completo del archivo JSON de la service account (abrís el archivo con el bloc de notas y copiás todo)

### 5. Actualizar los EANs de tu canasta
En `sepa_scraper.py`, el diccionario `CANASTA_EAN` tiene los códigos de barras (EAN) de tus productos.

Para encontrar los EANs correctos:
1. Descargá manualmente un ZIP del SEPA desde datos.produccion.gob.ar/dataset/sepa-precios
2. Abrí el CSV dentro del ZIP
3. Buscá tus productos por nombre y copiá el EAN de la columna correspondiente

### 6. Probar manualmente
En GitHub → Actions → SEPA Daily Scraper → Run workflow → Run workflow

Si todo está bien, va a aparecer una hoja nueva "SEPA Relevamientos" en tu Google Sheet con los precios del día anterior.

## Estructura del Sheet resultante

La hoja "SEPA Relevamientos" tiene estas columnas:
- **Fecha**: fecha del relevamiento
- **Producto**: nombre del producto en tu canasta
- **EAN**: código de barras
- **Precio ($)**: precio reportado al SEPA
- **Comercio**: nombre del comercio
- **Localidad**: ciudad/partido
- **Provincia**: código de provincia (02=CABA, 06=PBA)
- **Fuente**: siempre "SEPA"

## Notas

- El script corre automáticamente todos los días a las 10 AM hora Argentina
- Solo incluye comercios de CABA (02) y Buenos Aires (06)
- Si el ZIP del día no está disponible, el script falla silenciosamente — podés ver el log en GitHub Actions
- Los datos se acumulan día a día sin duplicados
