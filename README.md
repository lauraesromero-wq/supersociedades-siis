# Consolidación de estados financieros — Superintendencia de Sociedades (SIIS)

Este proyecto unifica la carátula y las cuentas seleccionadas del estado de situación financiera (ESF), estado de resultado integral (ERI) y estado de flujos de efectivo (EFE) de las sociedades que reportan al [SIIS](https://siis.ia.supersociedades.gov.co/#/massivereports). Genera bases longitudinales y anchas, separando empresas (individuales y separadas) y consolidados. Versión 1.2.0.

## 1. Instalación inicial en Windows

Se necesita Python 3.12, Visual Studio Code y sus extensiones Python y Jupyter.

Abra la carpeta principal del proyecto en VS Code. En una terminal PowerShell, ejecute:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Si ya tiene un entorno virtual Python 3.12 funcional, puede reutilizarlo. Por ejemplo, sustituya .venv por .venv312. En Linux/macOS cree el entorno con `python3.12 -m venv .venv` y use `.venv/bin/python -m pip install -r requirements.txt`.

En cada notebook, seleccione el kernel del entorno virtual (Select Kernel → Python Environments). La primera celda comprueba las versiones de requirements.txt e instala las dependencias directas faltantes en ese entorno. Si solicita reiniciar el kernel, pulse Restart y vuelva a ejecutar. No se modificará el Python global.

## 2. Descargar y organizar los datos

El repositorio incluye los insumos históricos del periodo 2021–2025 disponibles para el proyecto, organizados en la carpeta data/raw/. No es necesario descargarlos nuevamente para ejecutar los notebooks. Para incorporar nuevos años, descargue los formularios correspondientes desde el portal SIIS (https://siis.ia.supersociedades.gov.co/#/massivereports). 

```text
data/raw/
  plenas_individuales/2025/
    10000_Carátula.xlsx
    210030_ESF.xlsx
    310030_ERI.xlsx
    520000_EFE.xlsx
  plenas_separados/2025/
  plenas_consolidados/2025/
  pymes_individuales/2025/
  pymes_separados/2025/
  pymes_consolidados/2025/
```

El texto del nombre de archivo puede cambiar, pero debe comenzar con el código correspondiente. Repita la organización para cada año disponible. Si no se obtuvo una categoría, verifique el motivo y regístrelo en config/cobertura_esperada.csv. Las ausencias de consolidados para 2021–2024 corresponden a los archivos originales suministrados, no demuestran que no se publicaran. Un paquete presente pero incompleto detiene el proceso.

## 3. Seleccionar columnas y ejecutar

Abra **config/columnas_salida.csv** con Excel o un editor de texto. Cambie solamente la columna incluir:

| incluir | Resultado |
|---|---|
| 1 | Mostrar la variable en las bases Excel y su diccionario |
| 0 | Ocultarla en las bases Excel; conservarla para el procesamiento y auditoría |

El archivo contiene el grupo y el nombre exacto de cada variable. Todas están activadas inicialmente. NIT y año (este último en longitudinal) son llaves obligatorias y deben permanecer en 1. Las variables que solo corresponden a la base ancha se aplican únicamente en esa base. Para las cuentas y otros campos anuales, una sola marca incluye o excluye todos los años, incluso futuros.

Guarde como CSV UTF-8 (se admite separador punto y coma o coma). No borre filas, cambie los encabezados ni renombre las variables. Si omite una fila, su campo se incluye por defecto; una variable desconocida o un valor distinto de 0/1 detiene la ejecución con un mensaje. Si se añaden cuentas o aliases nuevos en la configuración técnica, se incluyen por defecto hasta que añada una fila para seleccionarlos.

No modifique cuentas_financieras.csv ni alias_caratula.csv solo para ocultar campos. Así los controles y la trazabilidad siguen funcionando aunque sus columnas no se exporten. El diccionario solo contiene las variables visibles. Después de guardar la selección, ejecute ambos notebooks; si modifica la selección entre ellos, ejecute nuevamente el primero.


1. Abra **notebooks/01_consolidacion_historica.ipynb** y presione Run All.
2. Una vez finalice, abra **notebooks/02_consolidacion_empresarial.ipynb**, con el mismo kernel, y presione Run All.
3. Consulte los archivos en **data/processed/output**.

Los notebooks no necesitan modificaciones para procesar años nuevos con esquemas compatibles. Para usar otra ubicación de los insumos, ajuste RAW en el notebook 01. La base ancha usa automáticamente la ejecución longitudinal vigente; no debe copiar identificadores.

## 4. Resultados

```text
data/processed/output/
  Empresas/
    base_longitudinal.xlsx
    base_ancha.xlsx
    informe_auditoria_base_longitudinal.pdf
    informe_auditoria_base_ancha.pdf
  Consolidados/
    base_longitudinal.xlsx
    base_ancha.xlsx
    informe_auditoria_base_longitudinal.pdf
    informe_auditoria_base_ancha.pdf
```

Cada Excel contiene solo las hojas datos y Diccionario. Los PDF resumen cobertura, exclusiones, controles y advertencias; no replican las bases.

La carpeta output muestra la ejecución vigente. Al ejecutar de nuevo el notebook 01, los resultados anteriores se conservan automáticamente en `data/staging/<id>/output_anterior` y output contiene las nuevas bases longitudinales. Complete el notebook 02 para generar las nuevas bases anchas. No cierre la aplicación durante la escritura ni mantenga los archivos abiertos en Excel. No ejecute los notebooks simultáneamente.

## 5. Metodología

- Se cruzan los cuatro formularios por NIT y fecha de corte dentro de cada tipo y año. Se conservan solo cortes del 31 de diciembre, el periodo actual y las 20 cuentas configuradas en miles de COP. El periodo anterior sirve únicamente de evidencia en desempates. Se registran las exclusiones y se bloquean inconsistencias de llave y esquema.
- Base longitudinal: una fila por NIT y año en cada perímetro. Se mantiene la carátula histórica y el nombre original; se homologa con el último nombre válido, limpio y en mayúsculas.
- Base ancha: una fila por NIT. Cada campo CAR toma el último valor no vacío, incluyendo cero y falso cuando son válidos. Las cuentas y metadatos financieros se organizan por año. No se exportan columnas de año de procedencia por campo CAR; se usan internamente para la auditoría. Los indicadores generales de carátula multianual advierten cuando hay datos de distintos años.
- Ausencia de reporte no equivale a cero ni inactividad. No se mezclan perímetros ni se imputan valores ausentes. Una carátula multianual no es una fotografía histórica: para análisis por sector o ubicación en un año específico utilice la base longitudinal.
- El estado interno y los registros de revisiones se conservan en data/staging. Si existe una ejecución anterior, se compara automáticamente al crear la siguiente. No editar esos archivos ni usar un Excel modificado como insumo de la base ancha.

## 6. Incorporar nuevos años

Descargue los formularios, cree las correspondientes carpetas de año en data/raw y ejecute nuevamente ambos notebooks. Ante nuevos encabezados de carátula o códigos de cuenta, revise los archivos de configuración y confirme las equivalencias antes de cambiarlos. Las taxonomías no reconocidas deben revisarse antes de producir resultados.

## 7. Git y colaboración

El repositorio contiene código, configuración, documentación e insumos originales del SIIS. Los resultados generados, entornos virtuales y archivos temporales quedan excluidos mediante .gitignore.

Solo se permite incorporar en data/raw los archivos Excel originales del SIIS cuya redistribución pública esté autorizada. No publique bases procesadas, informes de auditoría ni credenciales.

Para trabajar en el repositorio:

```bash
git clone https://github.com/lauraesromero-wq/supersociedades-siis.git
cd supersociedades-siis
git switch -c mejora
# Realice y revise los cambios
git status
git add README.md config notebooks src requirements.txt pyproject.toml .gitignore
git diff --cached
git commit -m "Describe el cambio"
git push -u origin mejora
```

Para incorporar nuevos años de información, organice los formularios originales en las carpetas correspondientes de data/raw y registre los cambios mediante Git.

Abra un pull request para revisión antes de integrar los cambios a la rama principal. Al compartir una actualización, limpie las salidas de las celdas de los notebooks y compruebe que no contengan datos empresariales.

No suba los archivos de data/staging ni data/processed.

## 8. Solución de problemas

- Si falta una librería, compruebe que el kernel del notebook sea el entorno donde instaló requirements.txt.
- Si no hay una ejecución longitudinal vigente, ejecute primero el notebook 01.
- Si la base ancha ya existe, no se sobrescribe: para generar un nuevo conjunto ejecute primero el notebook 01.
- Si un proceso interrumpido deja un archivo de bloqueo en staging, compruebe que no haya otro proceso activo antes de retirarlo.
- La descarga permanece manual. La instalación inicial requiere acceso al índice de paquetes; las dependencias directas están fijadas en requirements.txt.
