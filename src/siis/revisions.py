"""Persist local state without exposing it as deliverable."""
from pathlib import Path
import sqlite3,pandas as pd
def guardar_estado(path,tables,metadata):
    with sqlite3.connect(path) as con:
        for t,d in tables.items():d.to_sql(t,con,index=False,if_exists='fail')
        pd.DataFrame([metadata]).to_sql('ejecucion',con,index=False)
def revisar(d,path,tabla):
    if path is None:return dict(mensaje='Primera ejecución sin estado anterior para comparar revisiones.',cambios=[])
    with sqlite3.connect(path) as con:
        ant=pd.read_sql_query(f'SELECT * FROM {tabla}',con)
    k=['nit','anio']; a=d.set_index(k);b=ant.set_index(k)
    changes=[]
    for nit,year in sorted(set(a.index)-set(b.index)):changes.append(dict(nit=nit,anio=year,campo='registro',anterior=None,nuevo='incorporado',motivo='Nueva llave en ejecución'))
    for nit,year in sorted(set(b.index)-set(a.index)):changes.append(dict(nit=nit,anio=year,campo='registro',anterior='presente',nuevo=None,motivo='Llave no presente; causa específica VACÍO'))
    common=a.index.intersection(b.index)
    for c in sorted(set(a.columns)|set(b.columns)):
        x=a.reindex(common)[c] if c in a else pd.Series(None,index=common,dtype=object)
        y=b.reindex(common)[c] if c in b else pd.Series(None,index=common,dtype=object)
        eq=(x.eq(y)| (x.isna()&y.isna())).fillna(False)
        for nit,year in eq.index[~eq]:
            reason='Cambio de nombre de referencia' if c.startswith('razon_social') or c=='anio_referencia_razon_social' else 'VACÍO: revisar insumo y selección'
            changes.append(dict(nit=nit,anio=year,campo=c,anterior=y.loc[nit,year],nuevo=x.loc[nit,year],motivo=reason))
    return dict(mensaje=f'Baseline: {Path(path).name}; {len(changes)} cambios de llave/campo.',cambios=changes)
