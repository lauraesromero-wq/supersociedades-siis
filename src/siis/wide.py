"""Base ancha reproducible: consume exclusivamente un estado longitudinal completo."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import json, sqlite3, tempfile, shutil, hashlib, uuid
import pandas as pd
import numpy as np
from .config import cargar_config, ErrorDatos
from .inventory import sha
from .export import exportar, diccionario
from .wide_pdf import generar_pdf_ancha
from .salidas import estado_actual,bloqueo_salidas
from .seleccion import leer_seleccion,filtrar_columnas

PERIMETROS=('Empresas','Consolidados')
ANUALES=['marco_niif','tipo_reporte','fecha_corte','control_activos_cuadra','control_ganancia_cuadra']
CONTROLES=ANUALES[-2:]
BASE=['nit','razon_social','razon_social_original','razon_social_limpia','anio_referencia_razon_social',
      'anio_primer_reporte','anio_ultimo_reporte','numero_anios_reportados','anios_reportados',
      'caratula_multianio','caratula_con_datos_anteriores']

def no_vacio(s):
    # No convierte 0 ni False en vacío. No modifica el texto no vacío.
    return s.notna() & ~s.map(lambda x:isinstance(x,str) and not x.strip())

def iguales(a,b):
    return ((a.isna()&b.isna()) | a.eq(b).fillna(False)).fillna(False)

def _validar_fuente(d,per,cifras,car):
    requeridas={'nit','anio','razon_social','razon_social_original','razon_social_limpia','anio_referencia_razon_social',*ANUALES,*cifras,*car}
    if not d.columns.is_unique or set(d.columns)!=requeridas:
        raise ErrorDatos('Esquema longitudinal distinto del contrato; revise configuración y ejecución longitudinal.')
    if d.empty or not d.nit.map(lambda x:isinstance(x,str) and len(x)==9 and x.isascii() and x.isdigit()).all():
        raise ErrorDatos('Fuente vacía o NIT inválido')
    if not d.anio.map(lambda x:isinstance(x,(int,np.integer)) and 1000<=x<=9999).all():
        raise ErrorDatos('Año inválido')
    if d.duplicated(['nit','anio']).any() or not d.fecha_corte.eq(d.anio.astype(str)+'-12-31').all():
        raise ErrorDatos('Fuente con duplicados o corte diferente a diciembre')
    if not d.tipo_reporte.isin(['consolidado'] if per=='Consolidados' else ['individual','separado']).all():
        raise ErrorDatos('Perímetro mezclado')
    if not d.marco_niif.isin(['Plenas','Pymes']).all():
        raise ErrorDatos('Marco NIIF no reconocido')
    for c in cifras:
        if not pd.api.types.is_numeric_dtype(d[c]) and d[c].notna().any():
            raise ErrorDatos(f'Cuenta no numérica: {c}')
        if not np.isfinite(d[c].dropna().astype(float)).all():raise ErrorDatos(f'Cuenta no finita: {c}')
    for c in CONTROLES:
        if not d[c].dropna().isin([True,False]).all():raise ErrorDatos(f'Control no booleano: {c}')

def construir_ancha(d,cfg,per,inicio=None,fin=None):
    cifras=[x['columna'] for x in cfg['cuentas']]
    car=['CAR_'+v for v in cfg['alias'].values()]
    _validar_fuente(d,per,cifras,car)
    miny,maxy=int(d.anio.min()),int(d.anio.max())
    inicio=miny if inicio is None else inicio; fin=maxy if fin is None else fin
    if not isinstance(inicio,int) or not isinstance(fin,int) or not 1000<=inicio<=miny<=maxy<=fin<=9999:
        raise ErrorDatos('El rango debe incluir todos los años observados; no se descartan registros.')
    years=list(range(inicio,fin+1))
    if len(BASE)+len(car)+(1+len(ANUALES)+len(cifras))*len(years)>16384:
        raise ErrorDatos('El rango excede las 16.384 columnas de Excel; no se trunca.')
    asc=d.sort_values(['nit','anio'],kind='stable')
    desc=asc.iloc[::-1]
    ids=pd.Index(asc.nit.unique(),name='nit')
    g=asc.groupby('nit',sort=False)
    out={}
    out['razon_social']=g.razon_social.last().reindex(ids)
    name_year=g.anio_referencia_razon_social.last().reindex(ids).astype('Int64')
    # Original y limpio corresponden al año del nombre homologado, no a otro año.
    ref=asc[['nit','anio','razon_social_original','razon_social_limpia']].merge(
        name_year.rename('anio_ref').reset_index(),on='nit',validate='many_to_one')
    ref=ref.loc[ref.anio.eq(ref.anio_ref).fillna(False)].set_index('nit')
    out['razon_social_original']=ref.razon_social_original.reindex(ids)
    out['razon_social_limpia']=ref.razon_social_limpia.reindex(ids)
    out['anio_referencia_razon_social']=name_year
    out['anio_primer_reporte']=g.anio.min().reindex(ids)
    out['anio_ultimo_reporte']=g.anio.max().reindex(ids)
    out['numero_anios_reportados']=g.anio.size().reindex(ids)
    out['anios_reportados']=g.anio.agg(lambda s:', '.join(map(str,s))).reindex(ids)
    origins={}
    for c in car:
        x=desc.loc[no_vacio(desc[c]),['nit','anio',c]].drop_duplicates('nit').set_index('nit')
        out[c]=x[c].reindex(ids)
        origins[c]=x.anio.reindex(ids).astype('Int64')
        out['anio_origen__'+c]=origins[c]
    oy=pd.DataFrame(origins,index=ids)
    out['caratula_multianio']=oy.nunique(axis=1).gt(1)
    out['caratula_con_datos_anteriores']=oy.lt(out['anio_ultimo_reporte'],axis=0).fillna(False).any(axis=1)
    indexed=asc.set_index(['nit','anio'])
    for y in years:
        x=indexed.xs(y,level='anio') if y in indexed.index.levels[1] else indexed.iloc[:0].droplevel('anio')
        out[f'presente_{y}']=pd.Series(ids.isin(x.index),index=ids)
        for c in ANUALES+cifras:
            v=x[c].reindex(ids)
            out[f'{c}_{y}']=v.astype('boolean') if c in CONTROLES else v
    a=pd.DataFrame(out,index=ids).reset_index()
    orden=BASE+[x for c in car for x in (c,'anio_origen__'+c)]+[f'{c}_{y}' for y in years for c in ['presente']+ANUALES+cifras]
    a=a[orden]
    stats=validar_ancha(asc,a,cifras,car,years)
    # Los años de procedencia solo se usan en la validación; no se exportan.
    a=a.drop(columns=[c for c in a if c.startswith("anio_origen__CAR_")])
    stats["columnas"]=len(a.columns)
    return a,stats

def validar_ancha(d,a,cifras,car,years):
    """Contraste independiente: recupera los bloques anuales; ultima CAR por orden ascendente."""
    if a.nit.duplicated().any() or set(a.nit)!=set(d.nit):
        raise ErrorDatos('NIT perdidos, adicionales o duplicados en ancha')
    w=a.set_index('nit')
    checks=[]; fincells=0; carcells=0; nonnull=0; nulls=0; zeros=0
    for y in years:
        src=d.loc[d.anio.eq(y)].set_index('nit')
        if set(w.index[w[f'presente_{y}']])!=set(src.index):raise ErrorDatos(f'Presencia no reversible {y}')
        for c in ANUALES+cifras:
            z=w[f'{c}_{y}']; v=src[c].reindex(w.index)
            if not iguales(z,v).all():raise ErrorDatos(f'Contraste no reversible {c}/{y}')
        fincells+=len(src)*len(cifras)
        v=src[cifras]; nn=int(v.notna().sum().sum()); nz=int(v.eq(0).sum().sum())
        nonnull+=nn; nulls+=int(v.isna().sum().sum()); zeros+=nz
        checks.append(dict(anio=y,reportes=len(src),sin_reporte=len(w)-len(src),nulos_en_reportes=int(v.isna().sum().sum()),ceros=nz,
            plenas=int(src.marco_niif.eq('Plenas').sum()),pymes=int(src.marco_niif.eq('Pymes').sum()),
            activos=[int(src[CONTROLES[0]].eq(True).sum()),int(src[CONTROLES[0]].eq(False).sum()),int(src[CONTROLES[0]].isna().sum())],
            ganancia=[int(src[CONTROLES[1]].eq(True).sum()),int(src[CONTROLES[1]].eq(False).sum()),int(src[CONTROLES[1]].isna().sum())]))
    sort=d.sort_values(['nit','anio'])
    g=sort.groupby('nit',sort=False)
    fields=[]
    for c in car:
        valid=sort.loc[no_vacio(sort[c]),['nit','anio',c]]
        v=valid.groupby('nit')[c].last().reindex(w.index)
        y=valid.groupby('nit').anio.max().reindex(w.index).astype('Int64')
        if not iguales(w[c],v).all() or not iguales(w['anio_origen__'+c],y).all():
            raise ErrorDatos(f'Procedencia o valor CAR incorrecto: {c}')
        carcells+=len(w)
        fields.append(dict(campo=c,disponibles=int(v.notna().sum()),sin_valor=int(v.isna().sum()),
                           anterior=int(y.lt(w.anio_ultimo_reporte).fillna(False).sum())))
    # Nombre: reconstruir de forma independiente con la fila válida más reciente.
    names=sort.loc[no_vacio(sort.razon_social_limpia)]
    last=names.groupby('nit').tail(1).set_index('nit')
    for c in ['razon_social_original','razon_social_limpia']:
        if not iguales(w[c],last[c].reindex(w.index)).all():raise ErrorDatos(f'Nombre de referencia inválido: {c}')
    if not iguales(w.razon_social,last.razon_social_limpia.str.upper().reindex(w.index)).all() or not iguales(w.anio_referencia_razon_social,last.anio.reindex(w.index)).all():
        raise ErrorDatos('Homologación o año de referencia no reversible')
    for c,exp in [('anio_primer_reporte',g.anio.min()),('anio_ultimo_reporte',g.anio.max()),('numero_anios_reportados',g.size()),('anios_reportados',g.anio.agg(lambda s:', '.join(map(str,s))))]:
        if not iguales(w[c],exp.reindex(w.index)).all():raise ErrorDatos(f'Cobertura histórica incorrecta: {c}')
    # Campos relacionados: diferencias de año de origen, solo cuando hay al menos dos valores.
    origin_cols=['anio_origen__'+c for c in car]
    o=w[origin_cols]
    multi=o.nunique(axis=1).gt(1); stale=o.lt(w.anio_ultimo_reporte,axis=0).fillna(False).any(axis=1)
    if not w.caratula_multianio.eq(multi).all() or not w.caratula_con_datos_anteriores.eq(stale).all():raise ErrorDatos('Bandera CAR incorrecta')
    relaciones=[]
    for etiqueta,terminos in [('Domicilio',['Dirección del domicilio','Departamento de la dirección del domicilio','Ciudad de la dirección del domicilio']),
        ('Notificación judicial',['Dirección de notificación judicial registrada en Cámara de Comercio','Departamento de la dirección de notificación judicial','Ciudad de la dirección de notificación judicial']),
        ('Notificación física',['Dirección de notificación física','Departamento de notificación física','Ciudad (Municipio) de notificación física']),
        ('Casa matriz extranjera',['Domicilio casa matriz sucursal de sociedad extranjera','País del domicilio casa matriz sucursal de sociedad extranjera'])]:
        cols=['anio_origen__CAR_'+x for x in terminos if 'CAR_'+x in car]
        if len(cols)>1:relaciones.append(dict(grupo=etiqueta,nit=int(o[cols].nunique(axis=1).gt(1).sum())))
    return dict(nit=len(w),registros=len(d),columnas=len(a.columns),anios=years,anual=checks,
                posiciones_financieras=fincells,numericas=nonnull,nulos=nulls,ceros=zeros,
                posiciones_car=carcells,diferencias=0,campos_car=fields,
                nit_multianio=int(multi.sum()),nit_car_anterior=int(stale.sum()),
                nit_sin_car=int(o.isna().all(axis=1).sum()),nit_sin_nombre=int(w.razon_social.isna().sum()),
                nit_cambio_marco=int(g.marco_niif.nunique().gt(1).sum()),nit_cambio_tipo=int(g.tipo_reporte.nunique().gt(1).sum()),
                nit_huecos=int((w.anio_ultimo_reporte-w.anio_primer_reporte+1>w.numero_anios_reportados).sum()),
                nit_panel_completo=int(w.numero_anios_reportados.eq(len(years)).sum()),relaciones=relaciones)

def diccionario_ancha(a,cfg,years):
    base=diccionario(pd.DataFrame(columns=['nit','razon_social','razon_social_original','razon_social_limpia','anio_referencia_razon_social']+ANUALES+[x['columna'] for x in cfg['cuentas']]+['CAR_'+v for v in cfg['alias'].values()]),cfg).set_index('columna')
    meta={
        'anio_primer_reporte':('Primer año aceptado del NIT','entero'),
        'anio_ultimo_reporte':('Último año aceptado del NIT','entero'),
        'numero_anios_reportados':('Cantidad de años con reporte aceptado','entero'),
        'anios_reportados':('Lista de años con reporte aceptado','texto'),
        'caratula_multianio':('Verdadero si los campos CAR disponibles proceden de dos o más años','booleano'),
        'caratula_con_datos_anteriores':('Verdadero si algún valor CAR procede de un año anterior al último reporte','booleano')}
    rows=[]
    for c in a:
        y=None; campo=c
        if c.startswith('anio_origen__'):
            campo=c.removeprefix('anio_origen__'); info=base.loc[campo].to_dict()
            info.update(descripcion='Año del valor seleccionado de '+campo,origen='Carátula longitudinal',tipo='entero',unidad='año',codigo_xbrl='',nulo='Sin valor histórico no vacío')
        elif c in meta:
            desc,t=meta[c]; info=dict(descripcion=desc,origen='Longitudinal / cálculo',tipo=t,codigo_xbrl='',unidad='',nulo='No aplica')
        elif c in base.index:
            info=base.loc[c].to_dict()
            if c.startswith('CAR_'):info.update(descripcion=info['descripcion']+' (último valor no vacío disponible)',origen='Carátula longitudinal',nulo='Sin valor histórico no vacío')
            elif c in ['razon_social_original','razon_social_limpia']:info.update(descripcion=info['descripcion']+' del año de referencia del nombre homologado')
        else:
            campo,sy=c.rsplit('_',1); y=int(sy)
            if campo=='presente':info=dict(descripcion='Existe reporte anual aceptado del NIT',origen='Longitudinal',tipo='booleano',unidad='',codigo_xbrl='',nulo='Nunca nulo; falso = sin reporte aceptado')
            else:
                info=base.loc[campo].to_dict();info.update(nulo='Sin reporte anual o valor no disponible/no calculable'+('; ver presente_'+sy if 'presente_'+sy in a.columns else ''))
        info.setdefault('fuente','https://siis.ia.supersociedades.gov.co/#/massivereports')
        rows.append(dict(columna=c,**info,anio=y,campo_origen=campo))
    return pd.DataFrame(rows,columns=['columna','descripcion','origen','codigo_xbrl','unidad','tipo','nulo','fuente','anio','campo_origen'])

def ejecuciones_disponibles(staging,processed):
    try:
        return [estado_actual(staging,processed)]
    except ErrorDatos:
        return []

def ejecutar_ancha(estado,output,config_dir,inicio=None,fin=None):
    estado,output=Path(estado).resolve(),Path(output).resolve()
    with bloqueo_salidas(estado.parent):
        rid,_=estado_actual(estado.parent,output.parent)
        if output.name!='output' or estado.name!=rid:
            raise ErrorDatos('La base ancha debe usar el estado longitudinal vigente de output.')
        return _ejecutar_ancha(estado,output,config_dir,inicio,fin)

def _ejecutar_ancha(estado,output,config_dir,inicio=None,fin=None):
    estado=Path(estado).resolve(); output=Path(output).resolve(); cfg=cargar_config(config_dir)
    m=json.loads((estado/'manifiesto.json').read_text(encoding='utf-8')); rid=m['id']
    if estado.name!=rid or output.name!='output' or not all((output/p/'base_longitudinal.xlsx').is_file() for p in PERIMETROS):
        raise ErrorDatos('Seleccione el estado longitudinal vigente de output.')
    for f in ['cuentas_financieras.csv','alias_caratula.csv']:
        if m['config'].get(f)!=sha(Path(config_dir)/f):raise ErrorDatos(f'Configuración {f} distinta del estado longitudinal; ejecute nuevamente el notebook 01.')
    seleccion=leer_seleccion(config_dir,cfg)
    if m.get('seleccion_salida')!=seleccion:
        raise ErrorDatos('La selección de columnas cambió o procede de una versión anterior; ejecute nuevamente el notebook 01 antes del 02.')
    nombres=['base_ancha.xlsx','informe_auditoria_base_ancha.pdf']
    paths=[output/p/f for p in PERIMETROS for f in nombres]
    lock=estado/'ancha.lock'
    try:
        handle=lock.open('x');handle.close()
    except FileExistsError:raise ErrorDatos('Ejecución ancha en curso o interrumpida; revise ancha.lock antes de continuar.')
    temp=None; moved=[]
    try:
        if any(p.exists() for p in paths):raise ErrorDatos('Ya existe una salida ancha. Conserve esa ejecución; use una nueva ejecución longitudinal para regenerar.')
        temp=Path(tempfile.mkdtemp(prefix='.ancha_',dir=output))
        summary={}; fecha=datetime.now(timezone(timedelta(hours=-5))).isoformat(timespec='seconds')
        db=estado/'estado.sqlite'
        with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as con:
            meta=pd.read_sql_query('SELECT * FROM ejecucion',con)
            if len(meta)!=1 or meta.iloc[0]['id']!=rid:raise ErrorDatos('ID de SQLite no coincide con manifiesto')
            for per in PERIMETROS:
                print('Transformando',per,flush=True)
                d=pd.read_sql_query('SELECT * FROM '+per,con)
                expected=m['resumen'][per]
                if len(d)!=expected['filas'] or d.nit.nunique()!=expected['nit'] or {str(k):v for k,v in d.groupby('anio').size().to_dict().items()}!=expected['anios']:
                    raise ErrorDatos('Conteos SQLite no coinciden con el manifiesto')
                ancha,s=construir_ancha(d,cfg,per,inicio,fin)
                exc=pd.read_csv(estado/f'{per}_exclusiones.csv',dtype={'nit':str},encoding='utf-8-sig')
                revpath=estado/f'{per}_revisiones.json'
                rev=json.loads(revpath.read_text(encoding='utf-8')) if revpath.exists() else None
                dest=temp/per;dest.mkdir()
                print(per,ancha.shape,'validada; exportando',flush=True)
                visible=filtrar_columnas(ancha,seleccion,ancha=True)
                s['columnas_internas']=len(ancha.columns)
                s['columnas']=len(visible.columns)
                exportar(visible,dest/nombres[0],cfg,diccionario_override=diccionario_ancha(visible,cfg,s['anios']))
                generar_pdf_ancha(dest/nombres[1],per,s,exc,m,fecha,rev)
                summary[per]=s
                del d,ancha
        record=dict(id=rid,fecha=fecha,estado_sha256=sha(db),config={f:sha(Path(config_dir)/f) for f in ['cuentas_financieras.csv','alias_caratula.csv','columnas_salida.csv']},seleccion_salida=seleccion,codigo={f:sha(Path(__file__).parent/f) for f in ['wide.py','wide_pdf.py','export.py']},resumen=summary)
        # Publicar solo tras completar ambos perímetros. No sobrescribir archivos existentes.
        if any(p.exists() for p in paths):raise ErrorDatos('Destino cambió durante la ejecución')
        for per in PERIMETROS:
            for f in nombres:
                dest=output/per/f; (temp/per/f).rename(dest); moved.append(dest)
        tmpmanifest=estado/('manifiesto_ancha_'+uuid.uuid4().hex+'.tmp')
        tmpmanifest.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        tmpmanifest.replace(estado/'manifiesto_ancha.json')
        return output,record
    except Exception:
        for p in moved:p.unlink()
        raise
    finally:
        if temp is not None:shutil.rmtree(temp,ignore_errors=True)
        lock.unlink(missing_ok=True)
