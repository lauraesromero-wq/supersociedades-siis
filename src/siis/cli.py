from pathlib import Path
import argparse
from .pipeline import ejecutar
def main():
    p=argparse.ArgumentParser(description='Consolidación longitudinal SIIS')
    p.add_argument('--raw',type=Path,default=Path('data/raw'))
    p.add_argument('--output',type=Path,default=Path('data/processed'))
    p.add_argument('--staging',type=Path,default=Path('data/staging'))
    p.add_argument('--config',type=Path,default=Path('config'))
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--baseline',type=Path,help='estado.sqlite de ejecución anterior local')
    p.add_argument('--referencia',type=Path,help='Excel original con hojas Empresas y consolidados, opcional')
    args=p.parse_args()
    if args.workers<1:p.error('workers debe ser positivo')
    salida,estado=ejecutar(args.raw,args.output,args.staging,args.config,args.workers,args.baseline,args.referencia)
    print('Salida:',salida,'Estado local:',estado)
if __name__=='__main__':main()
