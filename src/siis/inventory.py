from pathlib import Path
import hashlib,re
from .config import TIPOS,FORMAS,ErrorDatos
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def inventario(raw,cfg):
    raw=Path(raw); grupos={}; avisos=[]
    for tipo in TIPOS:
        for d in sorted((raw/tipo).glob('*')):
            if not d.is_dir() or not re.fullmatch(r'\d{4}',d.name):continue
            year=int(d.name); files={}
            for p in sorted(d.glob('*.xlsx')):
                if p.name.startswith('~$'):continue
                m=re.match(r'(10000|210030|310030|520000)(?:_|\b)',p.name)
                if not m:raise ErrorDatos(f'Archivo no reconocido: {p}')
                f=FORMAS[m.group(1)]
                if f in files:raise ErrorDatos(f'Formulario duplicado: {p}')
                files[f]=p
            if set(files)!=set(FORMAS.values()):raise ErrorDatos(f'Paquete incompleto {tipo}/{year}: {set(FORMAS.values())-set(files)}')
            grupos[tipo,year]=files
    if not grupos:raise ErrorDatos('No hay paquetes SIIS en la ruta indicada')
    for year in sorted({a for t,a in grupos}):
        for t in TIPOS:
            if (t,year) not in grupos:
                estado=cfg['cobertura'].get((t,year))
                if estado!='ausente_justificado_zip' and estado!='ausente_confirmado':
                    raise ErrorDatos(f'Cobertura sin justificar: {t}/{year}. Actualice cobertura_esperada.csv tras verificar origen.')
                avisos.append((t,year,estado))
    return grupos,avisos
