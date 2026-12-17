import pandas as pd
from .config import ErrorDatos
def controles(d,t):
    x=d.copy()
    a=x['ESF_Total de activos']; b=x['ESF_Total pasivos']+x['ESF_Patrimonio total']
    c=x['ERI_Ganancia (pérdida)']; e=x['EFE_Ganancia (pérdida)']
    for label,left,right in [('control_activos_cuadra',a,b),('control_ganancia_cuadra',c,e)]:
        x[label]=(left-right).abs().le(t).where(left.notna()&right.notna()).astype('boolean')
    if x.duplicated(['nit','anio']).any() or not x.fecha_corte.str.endswith('-12-31').all():raise ErrorDatos('Llave/corte final inválido')
    return x
def comparar(d,base,cifras,tol=0.5):
    """Compare overlapping selected reports; explicit unmatched and null mismatches."""
    keys=['nit','anio','marco_niif','tipo_reporte','fecha_corte']
    a=d[keys+cifras].copy(); b=base[keys+cifras].copy()
    for k in keys:a[k]=a[k].astype(str);b[k]=b[k].astype(str)
    c=a.merge(b,on=keys,how='outer',suffixes=('_nuevo','_anterior'),indicator=True,validate='one_to_one')
    m=c[c._merge=='both']; dif=[]; n=0; nnull=0
    for col in cifras:
        x=pd.to_numeric(m[col+'_nuevo'],errors='raise');y=pd.to_numeric(m[col+'_anterior'],errors='raise')
        n+=int((x.notna()&y.notna()).sum());nnull+=int((x.isna()&y.isna()).sum())
        bad=~((x.isna()&y.isna())|((x-y).abs()<=tol))
        for ix in m.index[bad]:
            dif.append({**{k:m.loc[ix,k] for k in keys},'variable':col,'nuevo':x.loc[ix],'anterior':y.loc[ix]})
    return dict(coincidentes=len(m),solo_nuevo=int(c._merge.eq('left_only').sum()),solo_anterior=int(c._merge.eq('right_only').sum()),posiciones=len(m)*len(cifras),numericas=n,nulos=nnull,diferencias=dif,otras_llaves=c.loc[c._merge!='both',keys+['_merge']].to_dict('records'))
