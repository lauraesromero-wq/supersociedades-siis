import re,unicodedata
import pandas as pd
def limpiar_nombre(name):
    if pd.isna(name):return None
    s=unicodedata.normalize('NFC',str(name))
    s=''.join(' ' if x.isspace() else x for x in s if unicodedata.category(x) not in ('Cf','Cc') or x.isspace())
    s=re.sub(r'\s+',' ',s).strip().strip('|').strip()
    # repeat strips if multiple spaced separators at edges
    while s.startswith('|') or s.endswith('|'):s=s.strip('|').strip()
    return s or None
def homologar(d):
    d=d.copy()
    original='CAR_Razón social de la sociedad'
    d['razon_social_original']=d[original] if original in d else None
    d['razon_social_limpia']=d.razon_social_original.map(limpiar_nombre)
    r=d[d.razon_social_limpia.notna()].sort_values(['nit','anio']).drop_duplicates('nit',keep='last').set_index('nit')
    d['razon_social']=d.nit.map(r.razon_social_limpia).str.upper()
    d['anio_referencia_razon_social']=d.nit.map(r.anio).astype('Int64')
    return d
