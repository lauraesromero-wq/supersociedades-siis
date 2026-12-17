from pathlib import Path
import csv, re, unicodedata, tomllib
TIPOS={f'{m}_{t}':(m.capitalize(),{'individuales':'individual','separados':'separado','consolidados':'consolidado'}[t]) for m in ('plenas','pymes') for t in ('individuales','separados','consolidados')}
FORMAS={'10000':'CAR','210030':'ESF','310030':'ERI','520000':'EFE'}
ID=['Punto de Entrada','Nombre Formulario','NIT','Fecha de Corte']
CLAVES=['ESF_Total de activos','ESF_Total pasivos','ESF_Patrimonio total','ERI_Ingresos de actividades ordinarias','ERI_Ganancia (pérdida)']
class ErrorDatos(ValueError): pass
def clave(s):
    return re.sub('[^a-z0-9]+',' ',unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower()).strip()
def clave_car(s):
    return re.sub(r'^(estos|los) estados financieros presentan','estados financieros presentan',clave(s).replace(' ciiu','').replace('finacieros','financieros'))
def cargar_config(root):
    p=Path(root)
    def leer(n):
        with (p/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    cuentas=leer('cuentas_financieras.csv')
    for x in cuentas:x['columna']=x['formulario']+'_'+x['nombre']
    assert len({x['columna'] for x in cuentas})==len(cuentas)
    return dict(cuentas=cuentas, alias={x['clave_normalizada']:x['nombre_canonico'] for x in leer('alias_caratula.csv')}, cobertura={(x['tipo'],int(x['anio'])):x['estado'] for x in leer('cobertura_esperada.csv')},**tomllib.loads((p/'parametros.toml').read_text())['procesamiento'])
