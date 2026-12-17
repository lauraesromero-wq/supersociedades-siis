"""Ubicación fija de las salidas y vínculo con el estado longitudinal local."""
from contextlib import contextmanager
import json
from pathlib import Path
import uuid
from .config import ErrorDatos

PERIMETROS = ("Empresas", "Consolidados")


@contextmanager
def bloqueo_salidas(staging):
    staging = Path(staging)
    staging.mkdir(parents=True, exist_ok=True)
    lock = staging / "output.lock"
    try:
        with lock.open("x", encoding="utf-8") as f:
            f.write("Procesamiento en curso")
    except FileExistsError as exc:
        raise ErrorDatos("Hay otro procesamiento activo. Si se interrumpió, revise data/staging/output.lock.") from exc
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def estado_actual(staging, processed):
    """Devuelve el ID de la salida visible, si corresponde a una ejecución completa."""
    staging, processed = Path(staging), Path(processed)
    try:
        record = json.loads((staging / "actual.json").read_text(encoding="utf-8"))
        rid = record["id"]
        if not isinstance(rid, str) or Path(rid).name != rid or rid in (".", ".."):
            raise ValueError("ID inválido")
        estado = staging / rid
        m = json.loads((estado / "manifiesto.json").read_text(encoding="utf-8"))
        if m["id"] != rid or not (estado / "estado.sqlite").is_file():
            raise ValueError("Estado no disponible")
        if not all((processed / "output" / p / "base_longitudinal.xlsx").is_file() for p in PERIMETROS):
            raise ValueError("Salida incompleta")
        return rid, m["fecha"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ErrorDatos("No hay una ejecución longitudinal vigente. Ejecute primero el notebook 01.") from exc


def publicar_longitudinal(temp, processed, staging, rid):
    """Mueve los resultados anteriores al estado local sin borrarlos."""
    processed, staging, temp = map(Path, (processed, staging, temp))
    final = processed / "output"
    pointer = staging / "actual.json"
    pending = staging / (".actual_" + uuid.uuid4().hex + ".tmp")
    archive = None
    moved_old = False
    moved_new = False
    pending.write_text(json.dumps({"id": rid}, ensure_ascii=False), encoding="utf-8")
    try:
        if final.exists():
            old, _ = estado_actual(staging, processed)
            archive = staging / old / "output_anterior"
            if archive.exists():
                raise ErrorDatos("Ya existe un archivo histórico del output; revise data/staging sin borrar datos.")
            final.rename(archive)
            moved_old = True
        temp.rename(final)
        moved_new = True
        pending.replace(pointer)
        return final
    except Exception:
        if moved_new:
            final.rename(temp)
        if moved_old:
            archive.rename(final)
        raise
    finally:
        pending.unlink(missing_ok=True)
