# Calidad del aire en Chile: de dato público a información

Cada hora se consulta una API pública, el dato original se guarda en PostgreSQL (RAW), se limpia y pasa a Parquet (SILVER), y un algoritmo lo clasifica (GOLD) para mostrarlo en un dashboard.

```
Open-Meteo (API pública)
   │  Azure Function, cada hora
   ▼
RAW     PostgreSQL Flexible: JSON original
   │  Azure Machine Learning, una vez al día: silver.py
   ▼
SILVER  Parquet en Storage Account: tabla limpia
   │  Azure Machine Learning: gold.py (Isolation Forest + K-Means)
   ▼
GOLD    Parquet en Storage Account: anomalías y tipos de situación
   ▼
Dashboard en Streamlit
```

| Carpeta | Qué contiene |
|---|---|
| `function/` | Ingesta horaria (Azure Function) |
| `sql/` | Tabla RAW |
| `src/` | Transformación y modelo |
| `notebooks/` | El mismo proceso, explicado paso a paso |
| `aml/` | Pipeline y horario de Azure Machine Learning |
| `dashboard/` | Visualización |
| `infra/` | Scripts que crean y borran todo en Azure |
| `docs/DEFENSA.md` | Conceptos y preguntas probables |

---

## Parte A. Hacerlo funcionar en tu computador (sin Azure)

Haz esto primero. Si aquí funciona, después solo cambia el lugar donde se guardan los datos.

1. Instala [Python 3.12](https://www.python.org/downloads/) (en Windows marca **Add python.exe to PATH**), [Git](https://git-scm.com/downloads) y [VS Code](https://code.visualstudio.com/).
2. Abre esta carpeta en VS Code y luego **Terminal > New Terminal**.
3. Crea el entorno e instala las librerías:

   Windows:
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   Si Windows bloquea la activación, ejecuta antes `Set-ExecutionPolicy -Scope Process Bypass`.

   Mac o Linux:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Ejecuta el proceso, un comando a la vez:
   ```
   python function/ingesta.py --dias 90
   python src/silver.py
   python src/gold.py
   streamlit run dashboard/app.py
   ```
   El último abre el dashboard en el navegador. Se cierra con `Ctrl + C`.
5. Abre `notebooks/01_raw_a_gold.ipynb` en VS Code, elige el Python de `.venv` y ejecuta celda por celda. **Es la mejor forma de entender el proyecto.** Completa la sección 5 con tus propias conclusiones.

---

## Parte B. Subirlo a GitHub

Crea un repositorio vacío en GitHub y ejecuta:

```
git init -b main
git add .
git commit -m "Proyecto calidad del aire"
git remote add origin https://github.com/TU_USUARIO/TU_REPO.git
git push -u origin main
```

`.gitignore` ya evita subir claves y datos.

---

## Parte C. Llevarlo a Azure

Todo se hace desde **Azure Cloud Shell**, una terminal dentro del navegador que ya trae las herramientas.

### C1. Revisa tu región permitida

Las cuentas de estudiante solo pueden crear recursos en algunas regiones, y cambian de una cuenta a otra.
En el portal: **Policy > Assignments > Allowed resource deployment regions > Parameters**. Anota una, por ejemplo `eastus2`.

### C2. Crea una alerta de gasto

En el portal: **Cost Management > Budgets > Add**. Pon un monto bajo (por ejemplo USD 20) y tu correo. La alerta avisa, pero no detiene el gasto.

### C3. Abre Cloud Shell y descarga el proyecto

Entra a <https://shell.azure.com>, elige **Bash** y ejecuta:
```bash
git clone https://github.com/TU_USUARIO/TU_REPO.git proyecto
cd proyecto
```

### C4. Crea la base, el storage y la Function

```bash
bash infra/01_base.sh TU_REGION
```
Si se corta, vuelve a ejecutar el mismo comando: continúa con los mismos nombres. Si el problema es la región, primero ejecuta `rm infra/salida.env`, borra el grupo `rg-calidad-aire` en el portal y prueba otra.

`infra/salida.env` contiene la clave de la base. Cloud Shell puede borrar tus archivos si cierras la sesión sin almacenamiento persistente, así que descárgalo y guárdalo en privado.

### C5. Publica la Function

```bash
source infra/salida.env
cd function && func azure functionapp publish $FUNCTION_APP --python && cd ..
```

### C6. Carga 90 días de historia

```bash
pip install --user requests "psycopg[binary]"
python function/ingesta.py --dias 90
```
Debe terminar con `destino: PostgreSQL`.

**Comprueba la ingesta horaria** un par de horas después. Deben aparecer horas de ingesta nuevas, al minuto 5:
```bash
source infra/salida.env
psql "$PG_CONN" -c "SELECT date_trunc('minute', ingestado) AS momento, count(*) FROM raw.calidad_aire GROUP BY 1 ORDER BY 1 DESC LIMIT 5"
```

### C7. Crea Azure Machine Learning y ejecuta el pipeline

```bash
bash infra/02_aml.sh
az ml job create -f aml/pipeline.yml -g rg-calidad-aire -w aml-calidad-aire
```
La primera vez demora más, porque prepara el entorno. Mira el avance en <https://ml.azure.com>, sección **Jobs**.

Cuando termine bien, prográmalo:
```bash
az ml schedule create -f aml/horario.yml -g rg-calidad-aire -w aml-calidad-aire
```

### C8. Mira el dashboard con los datos de Azure

En tu computador, con [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) instalada. El nombre del storage está en `infra/salida.env`.

Windows:
```powershell
az login
$env:STORAGE_ACCOUNT = "staireXXXXXX"
streamlit run dashboard/app.py
```
Mac o Linux:
```bash
az login
export STORAGE_ACCOUNT=staireXXXXXX
streamlit run dashboard/app.py
```

### C9. Opcional: publicar la Function desde GitHub

1. Portal > tu Function App > **Get publish profile**. Si aparece deshabilitado, activa **Settings > Configuration > SCM Basic Auth**.
2. En GitHub, **Settings > Secrets and variables > Actions**: crea el secreto `AZURE_FUNCTIONAPP_PUBLISH_PROFILE` con el contenido del archivo y la variable `FUNCTION_APP` con el nombre de la Function.

Desde ahí, cada `git push` que cambie `function/` la publica de nuevo.

---

## Cuidar el crédito

- El clúster de AML se apaga solo. **No crees una "Compute instance"**: esa queda encendida y cobra.
- Pausar el pipeline: `az ml schedule disable -n calidad-aire-diario -g rg-calidad-aire -w aml-calidad-aire`
- **Después de tener la nota**, `bash infra/99_borrar_todo.sh` borra todo, incluidos los datos.

## Errores frecuentes

| Mensaje | Qué hacer |
|---|---|
| `RequestDisallowedByAzure` | La región no está permitida. Vuelve a C1. |
| `quota` o `QuotaExceeded` en AML | Cambia `size` en `aml/cluster.yml` por otro de 2 núcleos con cuota (ml.azure.com > Quota). |
| `psql` no conecta | Portal > PostgreSQL > Networking > **Add current client IP address**, y repite el script. |
| `AuthorizationPermissionMismatch` | El permiso recién creado tarda unos minutos. Espera y repite. |
| `Muy pocos datos para el modelo` | Falta cargar la historia (C6). |

## Datos y limitaciones

Fuente: Copernicus Atmosphere Monitoring Service (CAMS) ENSEMBLE, a través de [Open-Meteo](https://open-meteo.com/en/docs/air-quality-api), CC BY 4.0, uso no comercial.

- Son estimaciones de un modelo atmosférico, **no mediciones de estaciones**.
- La resolución global es de unos 45 km y 3 horas; los valores horarios intermedios no son mediciones independientes.
- RAW conserva la primera versión de cada hora. Si la fuente la corrige después, no se actualiza.
