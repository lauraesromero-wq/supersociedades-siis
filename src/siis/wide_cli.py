import argparse
from pathlib import Path
from .wide import ejecutar_ancha
from .salidas import estado_actual
def main():
    p=argparse.ArgumentParser(description='Transformar una ejecución longitudinal aprobada en dos bases anchas')
    p.add_argument('--run-id',help='Opcional: ID vigente; por defecto se detecta automáticamente');p.add_argument('--staging',default='data/staging');p.add_argument('--processed',default='data/processed');p.add_argument('--config',default='config')
    p.add_argument('--inicio',type=int);p.add_argument('--fin',type=int)
    a=p.parse_args()
    rid,_=estado_actual(a.staging,a.processed)
    if a.run_id is not None and a.run_id!=rid:p.error('El ID indicado no es el vigente')
    output,summary=ejecutar_ancha(Path(a.staging)/rid,Path(a.processed)/'output',a.config,a.inicio,a.fin)
    print(output)
if __name__=='__main__':main()
