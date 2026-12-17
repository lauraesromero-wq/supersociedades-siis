"""Reader of SIIS XLSX. XML streaming selects only required columns; preserves text."""
from pathlib import Path
import zipfile,posixpath,re, datetime as dt
from lxml import etree as E
import pandas as pd
from openpyxl.styles.numbers import BUILTIN_FORMATS,is_date_format
from openpyxl.utils.datetime import from_excel,WINDOWS_EPOCH,MAC_EPOCH
from .config import ID,TIPOS,clave,clave_car,ErrorDatos
NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
REL='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
def _xml(z,p):return E.fromstring(z.read(p))
def _rows(p, index=0):
    with zipfile.ZipFile(p) as z:
        w=_xml(z,'xl/workbook.xml')
        rel={x.get('Id'):x.get('Target') for x in _xml(z,'xl/_rels/workbook.xml.rels')}
        sheets=w.find(NS+'sheets'); sheet=sheets[index]
        target=rel[sheet.get(REL+'id')]
        path=target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join('xl',target))
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            strings=[''.join(x.text or '' for x in si.iter(NS+'t')) for si in _xml(z,'xl/sharedStrings.xml')]
        dates=set()
        if 'xl/styles.xml' in z.namelist():
            st=_xml(z,'xl/styles.xml'); custom={int(x.get('numFmtId')):x.get('formatCode') for x in (st.find(NS+'numFmts') if st.find(NS+'numFmts') is not None else [])}
            for i,x in enumerate(st.find(NS+'cellXfs')):
                num=int(x.get('numFmtId','0'))
                if is_date_format(custom.get(num,BUILTIN_FORMATS.get(num,''))):dates.add(i)
        prop=w.find(NS+'workbookPr')
        epoch=MAC_EPOCH if prop is not None and prop.get('date1904') in ('1','true') else WINDOWS_EPOCH
        def val(c):
            t=c.get('t'); v=c.findtext(NS+'v')
            if t=='inlineStr':return ''.join(x.text or '' for x in c.iter(NS+'t'))
            if v is None:return None
            if t=='s':return strings[int(v)]
            if t=='e':raise ErrorDatos(f'Celda con error {p.name}:{c.get("r")} {v}')
            if t=='b':return 'TRUE' if v=='1' else 'FALSE'
            if int(c.get('s','0')) in dates and t in (None,'n'):
                return str(from_excel(float(v),epoch))
            return v
        yield (sheet.get('name'),len(sheets))
        with z.open(path) as f:
            for _,row in E.iterparse(f,events=('end',),tag=NS+'row'):
                yield (int(row.get('r')),row,val)
                row.clear()
                while row.getprevious() is not None:del row.getparent()[0]

def identificar(nombre):
    n=clave(nombre)
    if 'caratula' in n:return 'CAR'
    if 'situacion financiera' in n:return 'ESF'
    if 'flujo' in n:return 'EFE'
    if 'resultado' in n and 'ori' not in n.split() and 'componentes' not in n:return 'ERI'
    return None

def _code(s):
    m=re.search(r'\(([^\s()]+)\)\s*$',s)
    return m.group(1) if m else ''
def _label(s):return re.sub(r'\s*\([^\s()]+\)\s*$','',s)
def _date(v):
    if not v:raise ErrorDatos('Fecha vacía')
    # strings ISO or ISO datetime only; no locale guessing
    try:return dt.date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError:raise ErrorDatos(f'Fecha no ISO: {v!r}')

def _indices(headers,form,cfg):
    names=list(headers.values()); selected={a:h for a,h in headers.items() if h in ID or h=='Periodo'}
    if not set(ID)<=set(names):raise ErrorDatos(f'Faltan identificadores: {set(ID)-set(names)}')
    aliases=[]
    if form=='CAR':
        for a,h in headers.items():
            if h in ID:continue
            key=clave_car(h)
            if key not in cfg['alias']:raise ErrorDatos(f'Carátula: encabezado nuevo, configure alias explícito: {h}')
            selected[a]='CAR_'+cfg['alias'][key]
    else:
        for account in [x for x in cfg['cuentas'] if x['formulario']==form]:
            code=account['codigo']; label=account['nombre']
            cand=[(a,h) for a,h in headers.items() if _code(h)==code]
            if len(cand)>1:cand=[(a,h) for a,h in cand if clave(_label(h))==clave(label)]
            if not cand:
                cand=[(a,h) for a,h in headers.items() if _code(h) in account['alias'].split(';') and _code(h) and clave(_label(h))==clave(label)]
                if len(cand)==1:aliases.append((code,cand[0][1]))
            if len(cand)!=1:raise ErrorDatos(f'{form}: cuenta inexistente/ambigua {code} {label}')
            if cand[0][0] in selected:raise ErrorDatos(f'{form}: una columna mapeada más de una vez: {cand[0][1]}')
            selected[cand[0][0]]=account['columna']
    return selected,aliases

def leer_formulario(p,tipo,year,form,cfg):
    it=_rows(p); sheet,ns=next(it); rn,row,val=next(it)
    heads={re.sub(r'\d+$','',c.get('r')):val(c) for c in row if c.tag==NS+'c'}
    heads={a:str(h) for a,h in heads.items() if h is not None and str(h).strip()}
    mapping,aliases=_indices(heads,form,cfg)
    data=[]; warnings=[]; invalid=[]
    for rn,row,val in it:
        rec={}; anycell=False
        for c in row:
            if c.tag!=NS+'c':continue
            a=re.sub(r'\d+$','',c.get('r'))
            if a not in mapping:continue
            v=val(c)
            if v is None or v=='':continue
            anycell=True; h=mapping[a]
            if h in rec and rec[h]!=v:raise ErrorDatos(f'Alias CAR contradictorios {p.name} fila {rn} {h}')
            rec[h]=v
        if not anycell:continue
        nit=rec.get('NIT',''); date=rec.get('Fecha de Corte')
        try:
            if not re.fullmatch(r'[0-9]{9}',nit):raise ErrorDatos('NIT inválido; se exige 9 dígitos observados')
            date=_date(date)
            if date[:4]!=str(year):raise ErrorDatos('Año de corte diferente de carpeta')
            if clave(rec.get('Punto de Entrada','')).replace(' ','_')!=tipo:raise ErrorDatos('Punto de Entrada diferente')
            if identificar(rec.get('Nombre Formulario',''))!=form:raise ErrorDatos('Formulario diferente')
            if 'Periodo' in mapping.values():
                per=clave(rec.get('Periodo',''))
                if per not in ('periodo actual','periodo anterior'):raise ErrorDatos('Periodo inválido')
            else:
                if form in ('ESF','ERI'):raise ErrorDatos('No hay periodo')
                per='periodo actual'
        except ErrorDatos as e:
            invalid.append((rn,nit,date,str(e)));continue
        r={'nit':nit,'fecha_corte':date,'periodo':per,'_fila':rn}
        for k in set(mapping.values())-set(ID)-{'Periodo'}:
            v=rec.get(k)
            if form!='CAR' and v is not None:
                # SIIS numérico decimal punto; commas accepted only unambiguous grouped thousands
                s=str(v).strip()
                if ',' in s and re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?',s):s=s.replace(',','')
                try:
                    v=float(s)
                    if not __import__('math').isfinite(v):raise ValueError()
                except ValueError:raise ErrorDatos(f'Cifra no numérica {p.name} fila {rn} {k}: {v!r}')
            r[k]=v
        data.append(r)
    if invalid:raise ErrorDatos(f'{p.name}: {len(invalid)} filas inválidas; ejemplos {invalid[:15]}')
    if not data:raise ErrorDatos(f'Formulario vacío {p}')
    d=pd.DataFrame(data); keys=['nit','fecha_corte','periodo']
    dupe=d.duplicated(keys,False)
    # Duplicate exact: ignore only source row in equality; conflict blocks rather than hybrid.
    if dupe.any():
        dd=d.drop(columns='_fila').drop_duplicates()
        if dd.duplicated(keys).any():raise ErrorDatos(f'Reenvíos conflictivos en {p}: {dd.loc[dd.duplicated(keys,False),keys].head(10).to_dict("records")}')
        warnings.append(f'{int(len(d)-len(dd))} reenvíos idénticos eliminados')
        d=d.drop_duplicates(keys)
    return d,dict(hoja=sheet,hojas=ns,filas=len(data),actual=int(d.periodo.eq('periodo actual').sum()),anterior=int(d.periodo.eq('periodo anterior').sum()),alias=aliases,avisos=warnings)
