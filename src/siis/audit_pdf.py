"""Informe ejecutivo por perímetro; los registros de detalle permanecen en el estado local."""
from pathlib import Path
from collections import Counter
import pandas as pd
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4,landscape
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab import __file__ as rlfile

def txt(x):
    if x is None:return '—'
    try:
        if pd.isna(x):return '—'
    except (ValueError,TypeError):pass
    return str(x)

class Informe:
    def __init__(self,path,perimetro,etapa="longitudinal"):
        fonts=Path(rlfile).parent/'fonts'
        pdfmetrics.registerFont(TTFont('Vera',str(fonts/'Vera.ttf')))
        pdfmetrics.registerFont(TTFont('VeraBold',str(fonts/'VeraBd.ttf')))
        self.c=canvas.Canvas(str(path),pagesize=landscape(A4));self.w,self.h=landscape(A4)
        self.perimetro=perimetro;self.etapa=etapa;self.page=0;self.margin=35;self.new()
    def new(self):
        if self.page:self.c.showPage()
        self.page+=1;self.c.setFillColor(HexColor('#233B50'));self.c.rect(0,self.h-52,self.w,52,fill=1,stroke=0)
        self.c.setFillColor(HexColor('#FFFFFF'));self.c.setFont('VeraBold',15);self.c.drawString(35,self.h-31,'SIIS | Auditoría '+self.etapa+' - '+self.perimetro)
        self.c.setFillColor(HexColor('#52637A'));self.c.setFont('Vera',8);self.c.drawString(35,18,'Fuente: SIIS Superintendencia de Sociedades | https://siis.ia.supersociedades.gov.co/#/massivereports')
        self.c.drawRightString(self.w-35,18,str(self.page));self.y=self.h-75
    def section(self,title):
        if self.y<95:self.new()
        self.c.setFont('VeraBold',13);self.c.setFillColor(HexColor('#233B50'));self.c.drawString(35,self.y,title);self.y-=21
    def p(self,s):
        for line in simpleSplit(str(s),'Vera',9,self.w-70):
            if self.y<45:self.new()
            self.c.setFont('Vera',9);self.c.setFillColor(HexColor('#1E293B'));self.c.drawString(35,self.y,line);self.y-=13
        self.y-=5
    def table(self,headers,rows,widths):
        widths=[w*(self.w-70)/sum(widths) for w in widths]
        def draw(vals,header=False):
            lines=[simpleSplit(txt(v),'VeraBold' if header else 'Vera',8,w-10) or [''] for v,w in zip(vals,widths)]
            # split exceptionally long one-word text (URLs, codes) into width-bounded chunks
            for i,(parts,w) in enumerate(zip(lines,widths)):
                fixed=[]
                for part in parts:
                    while pdfmetrics.stringWidth(part,'Vera',8)>w-10:
                        n=max(1,int(len(part)*(w-12)/pdfmetrics.stringWidth(part,'Vera',8)));fixed.append(part[:n]);part=part[n:]
                    fixed.append(part)
                lines[i]=fixed
            # Long names can span pages; preserve every character.
            off=0; total=max(map(len,lines))
            while off<total:
                room=max(0,int((self.y-38-8)//11))
                if room<1 or (off==0 and room<min(total,3)):
                    self.new()
                    if not header:draw(headers,True)
                    room=max(1,int((self.y-38-8)//11))
                take=min(room,total-off)
                h=take*11+8;y=self.y;x=35
                self.c.setFillColor(HexColor('#233B50' if header else '#F2F5F8'));self.c.rect(x,y-h,self.w-70,h,fill=1,stroke=0)
                self.c.setFont('VeraBold' if header else 'Vera',8);self.c.setFillColor(HexColor('#FFFFFF' if header else '#1E293B'))
                for ls,w in zip(lines,widths):
                    for j,line in enumerate(ls[off:off+take]):self.c.drawString(x+5,y-12-j*11,line)
                    x+=w
                self.y-=h+1;off+=take

        draw(headers,True)
        for r in rows:draw(r)
        self.y-=12
    def save(self):self.c.save()

def n(v):
    return f'{int(v):,}'.replace(',', '.')

def _control(s):
    return (n(s.eq(True).sum()), n(s.eq(False).sum()), n(s.isna().sum()))

def generar_pdf(path,perimetro,d,manifest,exclusiones,decisiones,coverage,comparacion,revision,runid,fecha,cifras,contexto=None):
    """No se enumeran empresas aceptadas, cambios de nombres ni diferencias masivas."""
    contexto=contexto or {}
    p=Informe(path,perimetro)
    elegidos=[r for r in decisiones if r['elegido']]
    descartados=[r for r in decisiones if not r['elegido']]
    excl=exclusiones.loc[exclusiones.estado.str.startswith('NIT')].copy()
    por_anio=d.groupby('anio')
    origen=d.razon_social_original.fillna('')
    limpio=d.razon_social_limpia.fillna('')
    hom=d.razon_social.fillna('')
    p.section('1. Resumen de la consolidación')
    p.p(f'Fecha de ejecución: {fecha} | ID: {runid}')
    p.p('HECHO: una fila por NIT y año dentro del perímetro. Corte exclusivo 31 de diciembre; cifras en miles COP, periodo actual. No se sustituyen nulos por ceros. Coinciden: NIT-año en ambos perímetros de los insumos.')
    p.table(['NIT únicos','Registros NIT-año','Años con datos','Cuentas financieras','Archivos leídos'],[[n(d.nit.nunique()),n(len(d)),n(d.anio.nunique()),n(len(cifras)),n(len(manifest))]],[1,1,1,1,1])
    if 'columnas_exportadas' in contexto:
        p.p(f'Columnas visibles en Excel: {n(contexto["columnas_exportadas"])} de {n(contexto["columnas_internas"])}. Los controles usan todas las variables internas configuradas.')
    p.section('Distribución anual de registros aceptados')
    filas=[]
    overlap=contexto.get('coincidencias_por_anio')
    for a,s in por_anio:
        filas.append([a,n(len(s)),n(s.marco_niif.eq('Plenas').sum()),n(s.marco_niif.eq('Pymes').sum()),n(s.tipo_reporte.eq('individual').sum()),n(s.tipo_reporte.eq('separado').sum()),n(s.tipo_reporte.eq('consolidado').sum()),n(s.fecha_corte.str.endswith('-12-31').sum()),n(sum(r['anio']==a for r in elegidos)),n(overlap.get(a,0)) if overlap is not None else 'N/D'])
    p.table(['Año','NIT-año','Plenas','Pymes','Individual','Separado','Consolidado','31-dic','Desempates','Coinciden en insumos'],filas,[.75,1,1,1,1,1,1.1,.8,1.1,1.5])
    p.section('Controles contables y de unicidad')
    p.p('Activos = pasivos + patrimonio; ganancia del ERI = ganancia del EFE. Tolerancia: ±'+str(contexto.get('tolerancia_contable',1))+' miles COP. N/C: no calculable por valores faltantes.')
    p.table(['Año','Activos: cumple','No cumple','N/C','Ganancia: cumple','No cumple','N/C'],[(a,*_control(s.control_activos_cuadra),*_control(s.control_ganancia_cuadra)) for a,s in por_anio]+[('Total',*_control(d.control_activos_cuadra),*_control(d.control_ganancia_cuadra))],[1,1.5,1,1,1.5,1,1])
    completos=contexto.get('formularios_completos')
    p.p(f'Llaves NIT-año duplicadas: {n(d.duplicated(["nit","anio"]).sum())}. Registros fuera de diciembre: {n((~d.fecha_corte.str.endswith("-12-31")).sum())}. Con los 4 formularios: {n(completos) if completos is not None else "N/D"}.')
    p.new()
    p.section('2. Conservación de registros y exclusiones')
    n_exc=len(excl[['nit','anio']].drop_duplicates())
    n_tipos=len(exclusiones)
    cand=contexto.get('candidatos_anuales')
    p.p('Unidad de conservación: reporte candidato por NIT, tipo y corte, después de eliminar reenvíos idénticos de cada formulario.')
    p.table(['Concepto','Cantidad'],[
        ('Reportes candidatos de diciembre',n(cand) if cand is not None else 'N/D'),
        ('Reportes aceptados',n(len(d))),
        ('Reportes descartados en desempates de diciembre',n(len(descartados))),
        ('Cortes intermedios descartados (por tipo)',n(n_tipos)),
        ('De ellos: cortes de NIT-año con cierre anual conservado',n(n_tipos-len(excl))),
        ('NIT-año totalmente excluidos por falta de diciembre',n(n_exc)),
        ('Conservación de candidatos (incluyendo intermedios)',('OK: '+n(cand+n_tipos)+' = '+n(len(d))+' + '+n(len(descartados))+' + '+n(n_tipos)) if cand is not None and cand==len(d)+len(descartados) else ('REVISAR' if cand is not None else 'N/D'))
    ],[5,2])
    p.section('Empresas excluidas por ausencia de cierre anual')
    if excl.empty:p.p('Ningún NIT-año excluido por este criterio.')
    else:
        def nombre(g):
            v=next((str(x) for x in g['CAR_Razón social de la sociedad'] if pd.notna(x) and str(x).strip()),'No disponible')
            return v[:130]+('…' if len(v)>130 else '')
        filas=[]
        for (nit,a),g in excl.groupby(['nit','anio'],sort=True):
            fechas=', '.join(sorted(set(g.fecha_corte)))
            tipos=', '.join(sorted(set(g.tipo)))
            filas.append([nit,a,nombre(g),fechas,tipos])
        p.table(['NIT','Año','Razón social reportada','Cortes disponibles','Categoría'],filas,[1.2,.7,3.5,2,2.2])
        p.p('El listado identifica NIT-año excluidos; no implica que ese NIT se elimine de otros años. Nombres largos se abrevian en PDF; el detalle íntegro queda en el estado local.')
    p.section('Desempates de reportes de diciembre')
    p.p(f'{n(len(elegidos))} NIT-año con más de un candidato; {n(len(descartados))} reportes descartados. Alertas de distancia: {n(sum(bool(r["alerta"]) for r in elegidos))}.')
    if elegidos:
        counts=Counter(r['criterio'] for r in elegidos)
        p.p('Reglas aplicadas (NIT-año): '+ '; '.join(f'{k}: {n(v)}' for k,v in sorted(counts.items()))+'.')
    p.new()
    p.section('3. Disponibilidad de las cuentas financieras')
    p.p('Un valor cero es una observación válida; un valor nulo significa falta de información. Los no nulos incluyen los ceros. Porcentaje de nulos sobre registros aceptados.')
    cuenta=[]
    for c in cifras:
        ns=d[c].isna().sum()
        cuenta.append([c.replace('_',' | ',1),n(ns),n(d[c].eq(0).sum()),n(d[c].notna().sum()),f'{100*ns/len(d):.2f}%'.replace('.',',') if len(d) else 'N/D'])
    p.table(['Cuenta','Nulos','Ceros','No nulos','% nulos'],cuenta,[6.3,1,1,1.2,1])
    p.new()
    p.section('4. Insumos, alertas y trazabilidad')
    p.p(f'{n(len({(r["tipo"],r["anio"]) for r in manifest}))} paquetes leídos. Las filas de los formularios no equivalen a empresas: una misma empresa puede figurar en varios formularios y periodos.')
    inv=pd.DataFrame(manifest)
    if len(inv):
        p.table(['Formulario','Archivos','Filas leídas','Actual (neto)','Anterior (neto)'],[(f,n(len(g)),n(g.filas.sum()),n(g.actual.sum()),n(g.anterior.sum())) for f,g in inv.groupby('formulario')],[1.4,1,1.5,1.5,1.5])
    if coverage:
        for tipo in sorted({t for t,_,_ in coverage}):
            years=', '.join(str(y) for t,y,_ in coverage if t==tipo)
            p.p(f'Cobertura ausente en insumos: {tipo}, años {years}. No implica ausencia de publicación.')
    avisos=Counter(note for r in manifest for note in r['avisos'])
    aliases=Counter(code for r in manifest for code,_ in r['alias'])
    p.p(f'Alertas de lectura: {n(sum(avisos.values()))}; equivalencias XBRL utilizadas: {n(sum(aliases.values()))} (aplicaciones por archivo).')
    for label,count in avisos.most_common(5):p.p(f'{label}: {n(count)} archivo(s).')
    for code,count in aliases.most_common(5):p.p(f'Equivalencia autorizada {code}: {n(count)} archivo(s).')
    p.section('Homologación de razones sociales')
    p.p(f'Registros con limpieza: {n(origen.ne(limpio).sum())}; con nombre homologado diferente del original: {n(origen.ne(hom).sum())}; sin nombre válido: {n(hom.eq("").sum())}. Los dos primeros indicadores pueden superponerse. Los nombres originales, limpios, homologados y año de referencia se conservan internamente y se exportan según la selección de columnas.')
    p.section('Revisiones históricas' if comparacion is None else 'Contraste y revisiones históricas')
    if comparacion is not None:
        p.p(f'Contra Excel de referencia: {n(comparacion["coincidentes"])} llaves comunes; {n(comparacion["solo_nuevo"])} solo nuevas; {n(comparacion["solo_anterior"])} solo anteriores. {n(comparacion["posiciones"])} posiciones comparadas; {n(len(comparacion["diferencias"]))} diferencias; tolerancia ±{contexto.get("tolerancia_contraste",0.5)} miles COP.')
    p.p(revision['mensaje'])
    cambios=revision.get('cambios',[])
    if cambios:
        fields=Counter(r['campo'] for r in cambios)
        p.p('Campos con más revisiones: '+ '; '.join(f'{k}: {n(v)}' for k,v in fields.most_common(5))+'. Detalle en estado local.')
    p.p('INFERENCIA: el cierre anual mejora la comparabilidad, no certifica la veracidad económica. Reportes separados pueden duplicar patrimonio al agregar matrices y subordinadas. VACÍO: nuevas taxonomías y descarga automática requieren validación técnica antes de su uso.')
    p.save()
