"""
SEPA Scraper — descarga el ZIP diario de precios del SEPA,
filtra comercios del GBA y escribe los precios en Google Sheets.

Corre diariamente via GitHub Actions.
"""

import os
import io
import csv
import json
import zipfile
import requests
import datetime
import gspread
from google.oauth2.service_account import Credentials

# ── Configuración ────────────────────────────────────────────────────────────

SHEET_ID = os.environ["SHEET_ID"]           # ID del Google Sheet
GOOGLE_CREDS = json.loads(os.environ["GOOGLE_CREDS"])  # JSON de service account

# Provincias/localidades del GBA a incluir
# El SEPA usa códigos de provincia: 02 = CABA, 06 = Buenos Aires
PROVINCIAS_GBA = {"02", "06"}

# Localidades del GBA (parcial — agregar más según necesidad)
# Si está vacío, incluye toda la provincia de Buenos Aires
LOCALIDADES_GBA = set()  # vacío = todas las localidades de las provincias seleccionadas

# Canasta de productos por EAN (código de barras)
# Formato: { "EAN": "Nombre producto en tu canasta" }
# Estos EANs los sacás del ZIP del SEPA — ver README
CANASTA_EAN = {
    # Lácteos
    "7793940000264": "Leche entera sachet La Serenisima 1l",
    "7790580389829": "Yogur entero Danone 190g",
    "7793331000091": "Queso cremoso La Serenisima 1kg",
    # Carnes (el SEPA no siempre tiene EAN para carnes frescas)
    # Almacén
    "7793387008440": "Arroz largo fino Dos Hermanos 1kg",
    "7790070061180": "Fideos spaghetti Lucchetti 500g",
    "7792500000349": "Aceite girasol Natura 1.5l",
    "7792222003093": "Azúcar Ledesma 1kg",
    "7790580459820": "Yerba mate Taragui 500g",
    "7790580007034": "Sal fina Celusal 500g",
    "7790070010539": "Mayonesa Hellmanns 237g",
    "7792500024437": "Dulce de leche Ilolay 400g",
    # Bebidas
    "7790895001001": "Coca Cola original 1.75l",
    "7790544001112": "Agua mineral sin gas Villa del Sur 2l",
    # Limpieza
    "7792710002035": "Lavandina Ayudin 1l",
    "7790250000268": "Jabón en polvo Skip 800g",
    "7790250001174": "Detergente Magistral 750ml",
    "7790580149114": "Papel higiénico Higienol 4x30m",
    # Higiene
    "7509546056698": "Shampoo Dove 400ml",
    "7501007438904": "Pasta dental Colgate 90g",
    "7898930301041": "Pañales Pampers M 48u",
}

# Hoja de destino en el Sheet
HOJA_SEPA = "SEPA Relevamientos"

# ── Funciones ─────────────────────────────────────────────────────────────────

def get_sepa_zip_url():
    """Obtiene la URL del ZIP más reciente del SEPA."""
    # El SEPA publica por día de semana — usamos el día de ayer
    yesterday = datetime.date.today() - datetime.timedelta(days=1)
    dias = {0: "lunes", 1: "martes", 2: "miercoles", 3: "jueves",
            4: "viernes", 5: "sabado", 6: "domingo"}
    dia_nombre = dias[yesterday.weekday()]

    # Intentar construir la URL directa
    # Formato observado: sepa_precios_YYYY-MM-DD.zip
    fecha_str = yesterday.strftime("%Y-%m-%d")

    urls_a_probar = [
        f"https://datos.produccion.gob.ar/dataset/sepa-precios/archivo/sepa_precios_{fecha_str}.zip",
        f"https://datos.produccion.gob.ar/dataset/sepa-precios/archivo/sepa-precios-{dia_nombre}.zip",
        f"https://datos.produccion.gob.ar/dataset/sepa-precios/archivo/{dia_nombre}.zip",
    ]
    return urls_a_probar, fecha_str


def descargar_zip(urls):
    """Descarga el ZIP del SEPA. Prueba varias URLs."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120",
        "Referer": "https://datos.produccion.gob.ar/dataset/sepa-precios",
    }
    for url in urls:
        try:
            print(f"  Intentando: {url}")
            r = requests.get(url, headers=headers, timeout=60, stream=True)
            if r.status_code == 200:
                print(f"  ✓ Descargado desde {url}")
                return io.BytesIO(r.content)
        except Exception as e:
            print(f"  ✗ {url} → {e}")
    raise Exception("No se pudo descargar el ZIP del SEPA")


def procesar_zip(zip_bytes, fecha_str):
    """
    Procesa el ZIP del SEPA y retorna lista de filas filtradas por GBA y canasta.
    
    Formato CSV del SEPA (minoristas):
    id_comercio, tipo_comercio, nombre_comercio, seccion, categoria,
    id_producto, nombre_producto, id_presentacion, presentacion,
    precio_unitario, unidad_medida, ean, provincia, localidad,
    fecha, vigencia_desde, vigencia_hasta
    """
    resultados = []
    
    with zipfile.ZipFile(zip_bytes) as zf:
        # Listar archivos
        nombres = zf.namelist()
        print(f"  Archivos en ZIP: {nombres}")
        
        # Buscar el CSV principal
        csv_file = next((n for n in nombres if n.endswith('.csv')), None)
        if not csv_file:
            raise Exception(f"No se encontró CSV en el ZIP. Archivos: {nombres}")
        
        print(f"  Procesando: {csv_file}")
        
        with zf.open(csv_file) as f:
            # El SEPA usa encoding latin-1
            reader = csv.DictReader(
                io.TextIOWrapper(f, encoding='latin-1'),
                delimiter=','
            )
            
            filas_total = 0
            filas_gba = 0
            filas_canasta = 0
            
            for row in reader:
                filas_total += 1
                
                # Filtrar por provincia GBA
                prov = row.get('id_provincia', row.get('provincia', ''))
                if prov not in PROVINCIAS_GBA:
                    continue
                filas_gba += 1
                
                # Filtrar por localidad si está configurado
                if LOCALIDADES_GBA:
                    localidad = row.get('localidad', '')
                    if localidad not in LOCALIDADES_GBA:
                        continue
                
                # Buscar por EAN en la canasta
                ean = row.get('ean', row.get('id_presentacion', ''))
                if ean not in CANASTA_EAN:
                    continue
                filas_canasta += 1
                
                nombre_producto = CANASTA_EAN[ean]
                precio = row.get('precio_unitario', row.get('precio', ''))
                
                resultados.append({
                    'fecha': fecha_str,
                    'producto': nombre_producto,
                    'ean': ean,
                    'precio': precio,
                    'comercio': row.get('nombre_comercio', ''),
                    'localidad': row.get('localidad', ''),
                    'provincia': prov,
                    'fuente': 'SEPA',
                })
            
            print(f"  Total filas: {filas_total:,} | GBA: {filas_gba:,} | Canasta: {filas_canasta}")
    
    return resultados


def escribir_en_sheet(resultados, fecha_str):
    """Escribe los resultados en la hoja SEPA del Google Sheet."""
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(GOOGLE_CREDS, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open_by_key(SHEET_ID)
    
    # Obtener o crear la hoja
    try:
        ws = sh.worksheet(HOJA_SEPA)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=HOJA_SEPA, rows=10000, cols=10)
        ws.append_row(["Fecha", "Producto", "EAN", "Precio ($)", "Comercio", "Localidad", "Provincia", "Fuente"])
        print(f"  ✓ Hoja '{HOJA_SEPA}' creada")
    
    if not resultados:
        print(f"  Sin resultados para escribir en {fecha_str}")
        return
    
    # Verificar si ya existen datos para esta fecha (evitar duplicados)
    datos_existentes = ws.get_all_values()
    fechas_existentes = {row[0] for row in datos_existentes[1:] if row}
    
    if fecha_str in fechas_existentes:
        print(f"  Ya existen datos para {fecha_str}, saltando...")
        return
    
    # Agregar filas
    filas = [
        [r['fecha'], r['producto'], r['ean'], r['precio'],
         r['comercio'], r['localidad'], r['provincia'], r['fuente']]
        for r in resultados
    ]
    ws.append_rows(filas, value_input_option='RAW')
    print(f"  ✓ {len(filas)} filas escritas en '{HOJA_SEPA}'")


def main():
    print(f"=== SEPA Scraper {datetime.date.today()} ===\n")
    
    # 1. Obtener URL del ZIP
    urls, fecha_str = get_sepa_zip_url()
    print(f"Fecha a procesar: {fecha_str}")
    
    # 2. Descargar ZIP
    print("\nDescargando ZIP...")
    zip_bytes = descargar_zip(urls)
    
    # 3. Procesar
    print("\nProcesando...")
    resultados = procesar_zip(zip_bytes, fecha_str)
    print(f"Productos encontrados: {len(resultados)}")
    
    # 4. Escribir en Sheet
    print("\nEscribiendo en Google Sheets...")
    escribir_en_sheet(resultados, fecha_str)
    
    print("\n✓ Completado")


if __name__ == "__main__":
    main()
