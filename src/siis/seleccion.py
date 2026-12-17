"""Selección de columnas visibles, independiente de la base interna y sus controles."""
import csv
from pathlib import Path
from .config import ErrorDatos

METADATOS = (
    'nit','anio','razon_social','razon_social_original','razon_social_limpia',
    'anio_referencia_razon_social','marco_niif','tipo_reporte','fecha_corte',
    'control_activos_cuadra','control_ganancia_cuadra','anio_primer_reporte',
    'anio_ultimo_reporte','numero_anios_reportados','anios_reportados',
    'caratula_multianio','caratula_con_datos_anteriores','presente'
)
OBLIGATORIAS = {'nit','anio'}
ANUALES = {'marco_niif','tipo_reporte','fecha_corte','control_activos_cuadra',
           'control_ganancia_cuadra','presente'}


def campos_configurados(cfg):
    return set(METADATOS) | {'CAR_'+v for v in cfg['alias'].values()} | {
        x['columna'] for x in cfg['cuentas']}


def leer_seleccion(config_dir, cfg):
    """Acepta CSV de Excel con punto y coma o coma, con o sin BOM."""
    path = Path(config_dir) / 'columnas_salida.csv'
    if not path.is_file():
        raise ErrorDatos('Falta config/columnas_salida.csv; restaure el archivo del proyecto.')
    permitidos = campos_configurados(cfg)
    salida = {}
    with path.open(encoding='utf-8-sig', newline='') as f:
        primera = f.readline()
        f.seek(0)
        separador = ';' if ';' in primera else ','
        reader = csv.DictReader(f, delimiter=separador)
        if reader.fieldnames != ['grupo','variable','incluir']:
            raise ErrorDatos('columnas_salida.csv debe tener las columnas grupo, variable, incluir.')
        for n, row in enumerate(reader, 2):
            if None in row or any(v is None for v in row.values()):
                raise ErrorDatos(f'columnas_salida.csv: fila {n} con formato inválido.')
            variable = row['variable'].strip()
            valor = row['incluir'].strip()
            if not variable and not valor and not row['grupo'].strip():
                continue
            if variable not in permitidos:
                raise ErrorDatos(f'columnas_salida.csv: fila {n}, variable no reconocida: {variable}')
            if variable in salida:
                raise ErrorDatos(f'columnas_salida.csv: variable repetida: {variable}')
            if valor not in ('0','1'):
                raise ErrorDatos(f'columnas_salida.csv: fila {n}, incluir debe ser 0 o 1.')
            if variable in OBLIGATORIAS and valor != '1':
                raise ErrorDatos(f'{variable} es una llave obligatoria; debe tener incluir=1.')
            salida[variable] = int(valor)
    # Una variable nueva, configurada explícitamente en las cuentas o aliases, se incluye
    # por defecto; su fila puede añadirse a columnas_salida.csv para ocultarla.
    faltantes = permitidos - salida.keys()
    if faltantes:
        print(f'Columnas sin fila de selección: {len(faltantes)}; se incluyen por defecto.')
    return {v:salida.get(v,1) for v in sorted(permitidos)}


def filtrar_columnas(d, seleccion, ancha=False):
    """Una marca para todos los años de una cuenta; conserva el orden original."""
    permitidas = []
    for c in d.columns:
        campo = c
        if ancha and c not in seleccion:
            base, sep, year = c.rpartition('_')
            if sep and len(year)==4 and year.isdigit() and base in seleccion:
                campo = base
        if campo not in seleccion:
            raise ErrorDatos(f'Columna de salida no contemplada: {c}')
        if campo in OBLIGATORIAS or seleccion[campo]:
            permitidas.append(c)
    return d.loc[:,permitidas]
