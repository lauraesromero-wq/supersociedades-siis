"""Informe ejecutivo de transformación ancha; no enumera empresas aceptadas."""
from .audit_pdf import Informe,n
import pandas as pd
def generar_pdf_ancha(path,per,s,exc,manifest,fecha,rev):
    p=Informe(path,per,'base ancha')
    p.section('1. Resumen y cobertura')
    p.p(f'Fecha: {fecha}. Ejecución longitudinal de origen: {manifest["id"]}. Cifras en miles COP; únicamente cierres aceptados de diciembre.')
    p.table(['NIT únicos','Registros originales','Columnas','Años en formato ancho'],[[n(s['nit']),n(s['registros']),n(s['columnas']),', '.join(map(str,s['anios']))]],[1,1,1,2])
    if 'columnas_internas' in s:
        p.p(f'Columnas visibles: {n(s["columnas"])} de {n(s["columnas_internas"])}. Los controles usan todas las variables internas configuradas.')
    p.section('Cobertura anual y disponibilidad financiera')
    p.table(['Año','Con reporte','Sin reporte','Plenas','Pymes','Nulos en reportes','Ceros en reportes'],[[a['anio'],n(a['reportes']),n(a['sin_reporte']),n(a['plenas']),n(a['pymes']),n(a['nulos_en_reportes']),n(a['ceros'])] for a in s['anual']],[1,1,1,1,1,1.6,1.6])
    p.p(f'Panel completo: {n(s["nit_panel_completo"])} NIT en todos los años de la matriz. Huecos entre primer y último reporte: {n(s["nit_huecos"])} NIT. Ausencia de reporte no equivale a inactividad ni cero.')
    p.section('Controles y reconciliación')
    p.table(['Año','Activos: cumple','No cumple','No calculable','Ganancia: cumple','No cumple','No calculable'],[[a['anio'],*[n(x) for x in a['activos']],*[n(x) for x in a['ganancia']]] for a in s['anual']],[1,1.5,1,1.2,1.5,1,1.2])
    p.p(f'HECHO: {n(s["posiciones_financieras"])} posiciones financieras recuperables de los reportes, {n(s["numericas"])} numéricas y {n(s["nulos"])} nulas. Diferencias en memoria: {n(s["diferencias"])}. Unicidad NIT y presencia anual verificadas.')
    p.new()
    p.section('2. Carátula: procedencia y calidad')
    p.p('Cada campo CAR usa su último valor no vacío, no necesariamente del último reporte. Los ceros y falsos son válidos. Los años de origen se comprueban internamente y no ocupan columnas en el Excel. Consulte la base longitudinal para el detalle histórico.')
    p.table(['Indicador','NIT'],[['Carátula con valores de dos o más años',n(s['nit_multianio'])],['Algún campo anterior al último año reportado',n(s['nit_car_anterior'])],['Carátula sin ningún valor',n(s['nit_sin_car'])],['Razón social sin referencia válida',n(s['nit_sin_nombre'])]],[5,1])
    p.section('Campos con mayor rezago' if s['nit_car_anterior'] else 'Campos con mayor falta de información')
    top=sorted(s['campos_car'],key=lambda x:(-x['anterior'],-x['sin_valor'],x['campo']))[:5]
    def etiqueta(x):
        t=x['campo'][4:]
        return t[:112]+'...' if len(t)>112 else t
    p.table(['Campo CAR (abreviado si largo)','NIT con valor anterior','NIT sin valor histórico'],[[etiqueta(x),n(x['anterior']),n(x['sin_valor'])] for x in top],[5,1.6,1.6])
    p.section('Campos relacionados con años de procedencia distintos')
    p.table(['Grupo de variables','NIT'],[[r['grupo'],n(r['nit'])] for r in s['relaciones']],[5,1])
    p.p(f'Se contrastaron {n(s["posiciones_car"])} pares valor/año por NIT y variable CAR. Los años distintos no prueban un error de la fuente.')
    p.new()
    p.section('3. Exclusiones y advertencias de uso')
    e=exc.loc[exc.estado.str.startswith('NIT')]
    p.p(f'{n(len(e[["nit","anio"]].drop_duplicates()))} NIT-año sin cierre anual en la fase longitudinal; {n(len(exc))} cortes intermedios por categoría. No entran en las cifras anuales. Un NIT puede permanecer por otros años.')
    if len(e):
        rows=[]
        for (nit,y),g in e.groupby(['nit','anio'],sort=True):
            name=next((str(x) for x in g['CAR_Razón social de la sociedad'] if pd.notna(x) and str(x).strip()),'No disponible')
            rows.append([nit,y,name[:130],', '.join(sorted(set(g.fecha_corte))),', '.join(sorted(set(g.tipo)))])
        p.table(['NIT','Año','Nombre reportado (abreviado si largo)','Cortes excluidos','Categoría'],rows,[1.2,.7,3.5,2,2.2])
    p.section('Riesgos de interpretación')
    p.p(f'HECHO: {n(s["nit_cambio_marco"])} NIT cambian de marco NIIF y {n(s["nit_cambio_tipo"])} de tipo de reporte entre años. INFERENCIA: comparar cifras exige revisar las columnas anuales de marco y tipo; un cambio puede afectar comparabilidad.')
    p.p('La clasificación CIIU, domicilio, estado y otras variables de carátula pueden ser actuales en una fecha distinta de la cifra financiera analizada. Para análisis histórico por sector o región use la base longitudinal con esos campos seleccionados. No se imputan años ausentes. No sumar los dos perímetros; los separados pueden incluir inversiones en subordinadas.')
    p.section('Revisiones históricas y fuente')
    p.p(rev['mensaje'] if rev is not None else 'VACÍO: no se conserva registro de revisiones longitudinales en este estado; no equivale a ausencia de cambios.')
    p.p('El contraste ancha vs longitudinal verifica transformación y procedencia; no certifica veracidad económica ni sustituye el contraste contra archivos originales. Los datos de todos los años de CAR no son recuperables desde ancha: consulte la base longitudinal con los campos seleccionados.')
    p.p('VACÍO: nuevas taxonomías y automatización de descarga requieren validación del equipo antes de su uso. El informe se amplía si crece la lista de exclusiones o de años, sin enumerar las empresas aceptadas.')
    p.save()
