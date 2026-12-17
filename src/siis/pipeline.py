from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timezone,timedelta
import hashlib,json,re,uuid,shutil
import pandas as pd
from .config import cargar_config,ErrorDatos
from .inventory import inventario,sha
from .consolidation import procesar_paquete,seleccionar
from .homologation import homologar
from .validation import controles,comparar
from .export import exportar
from .audit_pdf import generar_pdf
from .revisions import guardar_estado,revisar
from .ingestion import _rows,NS
from .salidas import publicar_longitudinal,bloqueo_salidas,estado_actual
from .seleccion import leer_seleccion,filtrar_columnas

def _job(args):return procesar_paquete(*args)
def leer_referencia(path,index,cifras):
    keys=['nit','anio','marco_niif','tipo_reporte','fecha_corte']+cifras
    it=_rows(path,index);next(it);rn,row,val=next(it)
    hm={re.sub(r'\d+$','',c.get('r')):val(c) for c in row if c.tag==NS+'c'}
    select={a:k for a,k in hm.items() if k in keys}
    if set(select.values())!=set(keys):raise ErrorDatos('Referencia no contiene columnas previstas')
    rows=[]
    for rn,row,val in it:
        r={}
        for c in row:
            if c.tag!=NS+'c':continue
            a=re.sub(r'\d+$','',c.get('r'))
            if a in select:r[select[a]]=val(c)
        if r.get('nit'):rows.append(r)
    return pd.DataFrame(rows,columns=keys)
def _serial(x):
    if pd.isna(x):return None
    if hasattr(x,'item'):return x.item()
    return str(x)
def finalizar(stages,coverage,cfg,config_dir,output,staging,baseline=None,referencia=None,seleccion=None):
    seleccion=leer_seleccion(config_dir,cfg) if seleccion is None else seleccion
    manifest=[r for _,_,m in stages for r in m]
    candidates=pd.concat([d for d,_,_ in stages],ignore_index=True)
    no=pd.concat([d for _,d,_ in stages],ignore_index=True)
    cifras=[a['columna'] for a in cfg['cuentas']]
    car=['CAR_'+v for v in cfg['alias'].values()]
    for c in car:
        if c not in candidates:candidates[c]=None
    meta=['nit','anio','razon_social','razon_social_original','razon_social_limpia','anio_referencia_razon_social','marco_niif','tipo_reporte','fecha_corte','control_activos_cuadra','control_ganancia_cuadra']
    config_hashes={p.name:sha(p) for p in sorted(Path(config_dir).glob('*')) if p.is_file()}
    code_hashes={p.name:sha(p) for p in sorted(Path(__file__).parent.glob('*.py'))}
    digest=hashlib.sha256(json.dumps({'inputs':[(r['archivo'],r['sha256']) for r in sorted(manifest,key=lambda x:x['archivo'])],'config':config_hashes,'code':code_hashes},sort_keys=True).encode()).hexdigest()[:16]
    fecha=datetime.now(timezone(timedelta(hours=-5))).isoformat(timespec='seconds')
    runid=digest+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+uuid.uuid4().hex[:6]
    output=Path(output);staging=Path(staging);output.mkdir(parents=True,exist_ok=True);staging.mkdir(parents=True,exist_ok=True)
    temp=output/('.'+runid+'.tmp');temp.mkdir()
    state=staging/runid;state.mkdir()
    tables={};summary={}
    try:
        for index,per in enumerate(['Empresas','Consolidados']):
            iscon=per=='Consolidados';subset=candidates[candidates.tipo_reporte.eq('consolidado')==iscon].copy()
            d,dec=seleccionar(subset,cifras,cfg['umbral_comparativo'],iscon)
            if d.empty:raise ErrorDatos(f'Sin filas anuales en {per}; revisar cobertura')
            d=controles(homologar(d),cfg['tolerancia_contable'])
            keys=set(zip(d.nit,d.anio))
            exc=no[no.tipo.str.endswith('consolidados')==iscon].copy()
            exc['estado']=['Corte intermedio; NIT-año conservado' if (n,y) in keys else 'NIT-año excluido; sin cierre' for n,y in zip(exc.nit,exc.anio)]
            reports=[r for r in manifest if r['tipo'].endswith('consolidados')==iscon]
            # Form presence and exact retained cell values: compare selected keys back to candidate forms.
            presence=[c for c in d if c.startswith('_presente_')]
            if not d[presence].eq(True).all(axis=1).all():
                incomplete=d.loc[~d[presence].eq(True).all(axis=1),['nit','anio','tipo']+presence]
                incomplete.to_csv(state/f'{per}_formularios_incompletos.csv',index=False)
                raise ErrorDatos(f'{per}: {len(incomplete)} llaves con formularios incompletos; ver diagnóstico local')
            export=d[meta+cifras+car].copy()
            rev=revisar(export,baseline,per)
            comp=comparar(export,leer_referencia(referencia,index,cifras),cifras,cfg['tolerancia_contraste']) if referencia else None
            tables[per]=export
            dest=temp/per;dest.mkdir()
            print(f'{per}: {len(export):,} filas; exportando XLSX y PDF',flush=True)
            visible=filtrar_columnas(export,seleccion)
            exportar(visible,dest/'base_longitudinal.xlsx',cfg)
            # Evidence from the unselected annual candidates, independently of the number of decisions.
            other=candidates.loc[candidates.tipo_reporte.eq('consolidado')!=iscon,['nit','anio']].drop_duplicates()
            overlap=export[['nit','anio']].merge(other,on=['nit','anio'],validate='one_to_one').groupby('anio').size().to_dict()
            contexto=dict(columnas_exportadas=len(visible.columns),columnas_internas=len(export.columns),candidatos_anuales=len(subset),formularios_completos=int(d[presence].eq(True).all(axis=1).sum()),coincidencias_por_anio=overlap,tolerancia_contable=cfg['tolerancia_contable'],tolerancia_contraste=cfg['tolerancia_contraste'])
            generar_pdf(dest/'informe_auditoria_base_longitudinal.pdf',per,export,reports,exc,dec,[x for x in coverage if x[0].endswith('consolidados')==iscon],comp,rev,runid,fecha,cifras,contexto)
            (state/f'{per}_revisiones.json').write_text(json.dumps(rev,ensure_ascii=False,default=_serial),encoding='utf-8')
            # Extended audit state; row provenance and decisions preserved separately from outputs.
            provenance=d[['nit','anio','tipo','fecha_corte']+[c for c in d if c.startswith('_fila_')]].copy()
            provenance.to_csv(state/f'{per}_procedencia.csv',index=False,encoding='utf-8-sig')
            exc.to_csv(state/f'{per}_exclusiones.csv',index=False,encoding='utf-8-sig')
            (state/f'{per}_desempates.json').write_text(json.dumps(dec,ensure_ascii=False,default=_serial),encoding='utf-8')
            summary[per]=dict(columnas_exportadas=len(visible.columns),filas=len(export),nit=export.nit.nunique(),excluidos=len(exc.loc[exc.estado.str.startswith('NIT'),['nit','anio']].drop_duplicates()),cortes_intermedios=len(exc),anios=export.groupby('anio').size().to_dict(),comparacion=comp)
        guardar_estado(state/'estado.sqlite',tables,{'id':runid,'fecha':fecha,'digest':digest})
        (state/'manifiesto.json').write_text(json.dumps({'id':runid,'fecha':fecha,'config':config_hashes,'code':code_hashes,'inputs':manifest,'cobertura':coverage,'seleccion_salida':seleccion,'resumen':summary},ensure_ascii=False,default=_serial,indent=2),encoding='utf-8')
        final=publicar_longitudinal(temp,output,staging,runid)
        print(json.dumps(summary,ensure_ascii=False,default=_serial),flush=True)
        return final,state
    except Exception as e:
        (state/'FALLO.txt').write_text(str(e),encoding='utf-8');shutil.rmtree(temp,ignore_errors=True);raise

def ejecutar(raw,output,staging,config_dir,workers=1,baseline=None,referencia=None):
    cfg=cargar_config(config_dir);seleccion=leer_seleccion(config_dir,cfg);grupos,coverage=inventario(raw,cfg)
    jobs=[(t,a,files,cfg) for (t,a),files in sorted(grupos.items())]
    if workers>1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            stages=[]
            for job,r in zip(jobs,ex.map(_job,jobs)):
                print(f'Leído {job[0]}/{job[1]}: {len(r[0]):,} cierres candidatos',flush=True);stages.append(r)
    else:
        stages=[]
        for job in jobs:
            r=_job(job);print(f'Leído {job[0]}/{job[1]}: {len(r[0]):,} cierres candidatos',flush=True);stages.append(r)
    with bloqueo_salidas(staging):
        if baseline is None and (Path(output)/"output").exists():
            prev,_=estado_actual(staging,output)
            baseline=Path(staging)/prev/"estado.sqlite"
        return finalizar(stages,coverage,cfg,config_dir,output,staging,baseline,referencia,seleccion)
