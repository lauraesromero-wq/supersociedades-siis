from pathlib import Path
from functools import reduce
import numpy as np,pandas as pd
from .config import TIPOS,CLAVES,ErrorDatos
from .ingestion import leer_formulario
from .inventory import sha
KEY=['nit','fecha_corte']
def procesar_paquete(tipo,year,files,cfg):
    forms={}; manifest=[]
    for f,p in files.items():
        d,info=leer_formulario(p,tipo,year,f,cfg)
        manifest.append(dict(tipo=tipo,anio=year,formulario=f,archivo=str(p.relative_to(p.parents[2])),sha256=sha(p),**info))
        forms[f]=d
    parts=[]
    for f,d in forms.items():
        x=d[d.periodo.eq('periodo actual')].drop(columns='periodo').rename(columns={'_fila':f'_fila_{f}'})
        x[f'_presente_{f}']=True;parts.append(x)
    allrows=reduce(lambda a,b:a.merge(b,on=KEY,how='outer',validate='one_to_one'),parts)
    allrows['tipo']=tipo;allrows['anio']=year
    allrows['marco_niif'],allrows['tipo_reporte']=TIPOS[tipo]
    for f in ('ESF','ERI'):
        d=forms[f]; cols=[c for c in CLAVES if c.startswith(f+'_')]
        ant=d[d.periodo.eq('periodo anterior')][KEY+cols].rename(columns={c:'ANT_'+c for c in cols})
        allrows=allrows.merge(ant,on=KEY,how='left',validate='one_to_one')
    # union key includes non-Dec for exclusion audit
    no=allrows[~allrows.fecha_corte.str.endswith('-12-31')][['nit','anio','fecha_corte','tipo','CAR_Razón social de la sociedad']].copy()
    anual=allrows[allrows.fecha_corte.str.endswith('-12-31')].copy()
    return anual,no,manifest

def seleccionar(cand,cifras,umbral=0.05,consolidado=False):
    if cand.empty:return cand.copy(),[]
    cand=cand.reset_index(drop=True)
    selected=[]; decisions=[]
    groups=cand.groupby(['nit','anio'],sort=True).groups
    chosen={k:idx[0] for k,idx in groups.items() if len(idx)==1}
    for nit,year in sorted((k for k,idx in groups.items() if len(idx)>1),key=lambda x:(-x[1],x[0])):
        g=cand.loc[groups[nit,year]]; pool=g.copy(); criterion=''; dist={}
        sig=cand.loc[chosen[nit,year+1]] if (nit,year+1) in chosen and not consolidado else None
        prev=groups.get((nit,year-1))
        ant=cand.loc[prev[0]] if prev is not None and len(prev)==1 and not consolidado else None
        if sig is not None:
            common=[c for c in CLAVES if pd.notna(sig['ANT_'+c]) and pool[c].notna().all()]
            if common:
                ref=np.array([sig['ANT_'+c] for c in common],dtype=float)
                den=max(abs(ref).sum(),1.)
                dist={i:float(abs(r[common].astype(float).to_numpy()-ref).sum()/den) for i,r in pool.iterrows()}
                best=min(dist.values());pool=pool.loc[[i for i,v in dist.items() if abs(v-best)<=1e-9]]
                if len(pool)==1:criterion='D3 comparativo del año siguiente'
        if len(pool)>1 and not consolidado and (sig is not None or ant is not None):
            ref=sig if sig is not None else ant
            pts=(pool.marco_niif==ref.marco_niif).astype(int)+(pool.tipo_reporte==ref.tipo_reporte).astype(int)
            pool=pool.loc[pts[pts==pts.max()].index]
            if len(pool)==1:criterion='D4 mismo marco/tipo año '+('siguiente' if sig is not None else 'anterior')
        if len(pool)>1:
            pts=pool[cifras].notna().sum(axis=1);pool=pool.loc[pts[pts==pts.max()].index]
            if len(pool)==1:criterion='D5 más cifras llenas'
        if len(pool)>1:
            relevant=cifras+[c for c in pool if c.startswith('CAR_')]
            if len(pool[relevant].drop_duplicates())!=1:
                raise ErrorDatos(f'D6 conflicto no resuelto para NIT {nit}, año {year}, tipos {list(pool.tipo)}')
            pool=pool.sort_values('tipo').iloc[:1];criterion='D6 equivalentes, orden fijo'
        i=pool.index[0];chosen[nit,year]=i
        for j,r in g.iterrows():
            decisions.append(dict(nit=nit,anio=int(year),tipo=r.tipo,elegido=j==i,criterio=criterion,distancia=dist.get(j),alerta=(j==i and dist.get(j,0)>umbral)))
    for k,i in chosen.items():selected.append(i)
    d=cand.loc[selected].copy().sort_values(['nit','anio']).reset_index(drop=True)
    if d.duplicated(['nit','anio']).any():raise ErrorDatos('Duplicado después de selección')
    return d,decisions
