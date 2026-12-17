from pathlib import Path
import pandas as pd, xlsxwriter
from .config import TIPOS
def diccionario(d,cfg):
    cuentas={x['columna']:x for x in cfg['cuentas']}
    meta={
      'nit':('NIT de la sociedad, texto de nueve dígitos','SIIS; NIT','texto'),
      'anio':('Año del corte anual','Fecha de Corte','entero'),
      'fecha_corte':('Corte anual (31 de diciembre)','SIIS','fecha ISO'),
      'marco_niif':('Marco de información financiera','Punto de Entrada','texto'),
      'tipo_reporte':('Individual, separado o consolidado','Punto de Entrada','texto'),
      'razon_social':('Último nombre limpio válido del NIT en mayúsculas, dentro del perímetro','Carátula histórica','texto'),
      'razon_social_original':('Nombre de la carátula del año, sin transformar','Carátula','texto'),
      'razon_social_limpia':('Nombre del año con espacios y caracteres residuales limpiados','Carátula','texto'),
      'anio_referencia_razon_social':('Año del nombre homologado','Carátula histórica','entero'),
      'control_activos_cuadra':('Activos = pasivos + patrimonio, tolerancia ±1 miles COP','ESF; cálculo','booleano'),
      'control_ganancia_cuadra':('Ganancia ERI = EFE, tolerancia ±1 miles COP','ERI/EFE; cálculo','booleano'),
    }
    rows=[]
    for c in d.columns:
        if c in cuentas:
            a=cuentas[c]; desc,orig,t=a['nombre'],a['formulario'],'numérico'; code=a['codigo'];unit=a['unidad']
        elif c.startswith('CAR_'):
            desc,orig,t=c[4:],'Carátula SIIS','texto de fuente';code='';unit=''
        else:
            desc,orig,t=meta.get(c,(c,'SIIS / cálculo','texto'));code='';unit=''
        rows.append([c,desc,orig,code,unit,t,'Vacío = no disponible / no calculable','https://siis.ia.supersociedades.gov.co/#/massivereports'])
    return pd.DataFrame(rows,columns=['columna','descripcion','origen','codigo_xbrl','unidad','tipo','nulo','fuente'])

def exportar(d,path,cfg,diccionario_override=None):
    # Streaming constant-memory writer, literal text (including formula-like names).
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if len(d)+1>1048576 or len(d.columns)>16384:raise ValueError('Límite XLSX excedido; no truncar')
    with xlsxwriter.Workbook(path,{'constant_memory':True,'strings_to_formulas':False,'strings_to_urls':False}) as w:
        h=w.add_format({'bold':True,'font_name':'Calibri','font_size':10,'font_color':'white','bg_color':'#233B50','text_wrap':True,'valign':'vcenter'})
        text=w.add_format({'font_name':'Calibri','font_size':10,'valign':'vcenter'})
        num=w.add_format({'font_name':'Calibri','font_size':10,'num_format':'#,##0.########','valign':'vcenter'})
        for title,df in [('datos',d),('Diccionario',diccionario(d,cfg) if diccionario_override is None else diccionario_override)]:
            sh=w.add_worksheet(title);sh.hide_gridlines(2);sh.freeze_panes(1,min(2,len(df.columns)) if title=='datos' else 1);sh.set_row(0,72 if diccionario_override is not None and title=='datos' else 42,h)
            sh.autofilter(0,0,len(df),len(df.columns)-1)
            for j,c in enumerate(df.columns):
                width= min(55,max(14,len(c)*0.68)) if title=='datos' else ([40,60,27,37,18,18,36,50,14,45][j] if j<10 else 25)
                sh.set_column(j,j,width,num if c.startswith(('ESF_','ERI_','EFE_')) else text)
                sh.write_string(0,j,c,h)
            for i,rr in enumerate(df.itertuples(index=False,name=None),1):
                for j,v in enumerate(rr):
                    if pd.isna(v):continue
                    if isinstance(v,str):
                        if len(v)>32767:raise ValueError(f'Celda supera límite Excel, fila {i}, columna {j}: no truncada')
                        sh.write_string(i,j,v)
                    else:
                        if hasattr(v,'item'):v=v.item()
                        sh.write(i,j,v)
