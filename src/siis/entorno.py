"""Preparación de dependencias en el intérprete que ejecuta el notebook."""
from importlib import metadata, util
from pathlib import Path
import subprocess
import sys

MODULOS = {"pandas": "pandas", "numpy": "numpy", "lxml": "lxml",
           "openpyxl": "openpyxl", "xlsxwriter": "xlsxwriter",
           "reportlab": "reportlab", "ipykernel": "ipykernel"}


def requisitos(archivo):
    """Contrato del proyecto: una versión directa exacta por línea."""
    resultado = {}
    for linea in Path(archivo).read_text(encoding="utf-8-sig").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if not linea:
            continue
        nombre, sep, version = linea.partition("==")
        if not sep or not nombre.strip() or not version.strip() or "=" in version:
            raise ValueError(f"Se requiere nombre==versión en requirements.txt: {linea}")
        resultado[nombre.strip()] = version.strip()
    return resultado


def verificar_entorno(raiz, instalar=True, incluir_kernel=True):
    """Comprueba versiones y, si procede, instala con el Python activo.

    En notebooks incluir_kernel=True. Solo las pruebas sin Jupyter pueden
    omitir ipykernel; no se omiten las dependencias de procesamiento.
    """
    print("Python activo:", sys.executable)
    print("Versión:", sys.version.split()[0])
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Seleccione un kernel Python 3.12 en VS Code antes de continuar.")
    archivo = Path(raiz) / "requirements.txt"
    req = requisitos(archivo)
    pendientes = []
    for nombre, esperada in req.items():
        if not incluir_kernel and nombre.lower() == "ipykernel":
            continue
        try:
            version = metadata.version(nombre)
        except metadata.PackageNotFoundError:
            version = None
        modulo = MODULOS.get(nombre.lower(), nombre.lower())
        if version != esperada or util.find_spec(modulo) is None:
            pendientes.append(f"{nombre}: {version or 'no instalado'} → {esperada}")
    if pendientes:
        print("Dependencias pendientes:\n  " + "\n  ".join(pendientes))
        if not instalar:
            raise RuntimeError("Instale requirements.txt en el intérprete indicado arriba.")
        if sys.prefix == sys.base_prefix:
            raise RuntimeError("Seleccione el entorno virtual .venv o .venv312 para instalar sin modificar Python global.")
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                            "-r", str(archivo)], check=True)
        except (subprocess.CalledProcessError, OSError) as exc:
            raise RuntimeError("La instalación no terminó. Revise el mensaje de pip, la conexión y los permisos.") from exc
        raise RuntimeError("Instalación finalizada. Reinicie el kernel (Restart) y ejecute Run All de nuevo.")
    print("Dependencias directas verificadas según requirements.txt.")
