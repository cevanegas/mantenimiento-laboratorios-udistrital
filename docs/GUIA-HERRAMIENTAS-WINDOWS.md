# Herramientas en Windows: MobaXterm, Navicat y PyCharm

Complementa la [guía de despliegue en el sandbox](GUIA-SANDBOX-SSH.md). Primero se lanza la EC2 (pasos 1–3 de esa guía) con el par de claves del sandbox (`vockey` / `labsuser.pem`, la misma llave con la que ya abre sesiones en MobaXterm). Reemplace `IP_PUBLICA` por la IPv4 pública de la instancia.

```
Portátil (Windows)                         EC2 en el sandbox (Ubuntu)
MobaXterm ─ SSH :22 + llave del sandbox ─▶ terminal "ubuntu"
  túnel G4-app        localhost:8080  ───▶ 127.0.0.1:8080  Caddy → API
  túnel G4-postgres-  localhost:15432 ───▶ 127.0.0.1:5432  PostgreSQL del sandbox
        sandbox
Navicat ─ localhost:15432 (o su SSH) ────▶ base "mantenimiento"
PyCharm ─ código y pruebas locales; integración y API local → localhost:15432
```

En el grupo de seguridad solo está abierto el puerto 22 desde su IP. El 8080 y el 5432 escuchan únicamente en `127.0.0.1` de la EC2 y se alcanzan por los túneles.

---

## 1. MobaXterm: sesión SSH a la EC2

1. **Session → SSH**.
2. *Basic SSH settings*: **Remote host** `IP_PUBLICA` · marcar **Specify username** `ubuntu` · **Port** `22`.
3. Pestaña **Advanced SSH settings**: marcar **Use private key** y seleccionar `labsuser.pem` (MobaXterm la acepta tal cual, sin convertir).
4. Pestaña **Bookmark settings**: **Session name** `AWS · mant-labs-g4`. Puede crear una carpeta `AWS Academy` junto a *Bogotá Móvil* para no mezclarla.
5. **OK**. La primera vez acepte la huella del servidor.

Al conectar aparece a la izquierda el **explorador SFTP** de `/home/ubuntu`: arrastre ahí `mantenimiento-laboratorios-udistrital-v1.1.0.zip`. Esto reemplaza el `scp` del paso 5 de la guía; el resto del paso (git clone, unzip, commit, push) se hace igual en la terminal. Marque **Follow terminal folder** para que el explorador siga el `cd` de la terminal y pueda descargar `dist/` con clic derecho → *Download*.

## 2. MobaXterm: túneles a la aplicación y a la base del sandbox

Los dos túneles terminan **dentro de la EC2**: `127.0.0.1` en el campo *Remote server* significa "la propia EC2", no su portátil. El PostgreSQL de su equipo no interviene: el puerto local `15432` lleva al PostgreSQL del sandbox (contenedor `mant-postgres`). Se eligió 15432 solo para que no choque con el 5432 que ya usa su PostgreSQL local.

| Túnel | Puerto en su portátil | Destino dentro de la EC2 | Qué hay allí |
| :--- | :--- | :--- | :--- |
| `G4-app` | `8080` | `127.0.0.1:8080` | Caddy → interfaz, API, Swagger |
| `G4-postgres-sandbox` | `15432` | `127.0.0.1:5432` | PostgreSQL 16 del sandbox, base `mantenimiento` |

**Crear cada túnel**

1. Barra superior → **Tunneling** → **New SSH tunnel**.
2. Seleccione **Local port forwarding**.
3. Cuadro **My computer with MobaXterm** → *Forwarded port*: `8080` (o `15432` para el segundo).
4. Cuadro **SSH server** → *SSH server*: `IP_PUBLICA` · *SSH login*: `ubuntu` · *SSH port*: `22`.
5. Cuadro **Remote server** → *Remote server*: `127.0.0.1` · *Remote port*: `8080` (o `5432` para el segundo).
6. **Save**.
7. En la lista de túneles: clic en el nombre para renombrarlo (`G4-app`, `G4-postgres-sandbox`), clic en el **ícono de llave** y seleccione la misma llave del sandbox con la que abre la sesión SSH. Opcional: activar *Autostart* y *Auto-reconnect*.
8. Pulse **▶ Start** en cada túnel. Deben quedar en estado *started*.

**Comprobar** (requiere que la aplicación ya esté levantada en la EC2 con `./scripts/ops.sh up 1`)

En la terminal SSH de la EC2, los dos servicios deben escuchar solo en loopback:

```bash
sudo ss -ltnp | grep -E ':(8080|5432) '     # esperado: 127.0.0.1:8080 y 127.0.0.1:5432
```

En PowerShell del portátil:

```powershell
Test-NetConnection 127.0.0.1 -Port 8080     # TcpTestSucceeded : True
Test-NetConnection 127.0.0.1 -Port 15432    # TcpTestSucceeded : True
```

Y en el navegador: <http://127.0.0.1:8080/salud> debe mostrar `"db":"conectada"` y la versión desplegada.

**Si algo falla**

| Síntoma | Causa | Solución |
| :--- | :--- | :--- |
| El túnel no arranca o se detiene solo | Llave no asignada, IP cambiada o puerto 22 bloqueado para su IP | Revisar el ícono de llave; actualizar la IP en el túnel y en el grupo de seguridad (*My IP*) |
| *Port already in use* al iniciar | Otro programa usa ese puerto en Windows | Cambiar el puerto local (por ejemplo `18080`) y usar ese en el navegador |
| El túnel está *started* pero el navegador o Navicat dicen *connection refused* | La aplicación no está levantada en la EC2 | `./scripts/ops.sh up 1` y `./scripts/ops.sh estado` |
| Navicat conecta pero falla la contraseña | Se usó la clave de otra base | `grep POSTGRES_PASSWORD deploy/.env` en la EC2 |

> Si el lab se detiene y la instancia se reinicia, la IP pública cambia: actualícela en la sesión SSH y en los dos túneles.

## 3. Navicat: conexión a la base de la EC2

Primero obtenga la contraseña en la terminal de la EC2:

```bash
grep POSTGRES_PASSWORD ~/mantenimiento-laboratorios-udistrital/deploy/.env
```

**Opción A: túnel SSH de Navicat (no depende de MobaXterm).** **Connection → PostgreSQL**:

| Pestaña | Campo | Valor |
| :--- | :--- | :--- |
| General | Connection Name | `AWS G4 · mantenimiento` |
| | Host | `127.0.0.1` (visto desde la EC2) |
| | Port | `5432` |
| | Initial Database | `mantenimiento` |
| | User Name / Password | `curso` / la clave de `deploy/.env` (sin "Save password" si el equipo es compartido) |
| SSH | Use SSH Tunnel | ✔ |
| | Host / Port | `IP_PUBLICA` / `22` |
| | User Name | `ubuntu` |
| | Authentication Method | **Public Key** · Private Key: `labsuser.pem` · Passphrase vacío |

**Test Connection → OK**.

**Opción B (recomendada si ya tiene los túneles): por el túnel `G4-postgres-sandbox` de MobaXterm.** Conexión PostgreSQL con Host `127.0.0.1`, Port **`15432`**, base `mantenimiento`, usuario `curso`, sin pestaña SSH. Póngale un nombre claro, como `SANDBOX G4 · mantenimiento`, para no confundirla con su conexión local `127.0.0.1_5432`.

**Consultas para la demostración:** abra `scripts/sql/consultas-demo.sql` en una ventana *Query* de esa conexión. Incluye la bitácora de una orden, los 90/150 minutos, el MTTR, las órdenes pendientes por prioridad, la comparación ficha vs. historial (debe dar 0 filas) y la verificación de un solo cierre por orden (debe dar 0 filas).

**Recurso para sustentar el ADR (riesgo de discrepancias):** en Navicat cambie a mano `estado_actual` de un equipo de `Lab-Redes-1` y ejecute la consulta 6 o `./scripts/ops.sh consistencia`: la discrepancia aparece porque se escribió fuera de la transacción de la API. Restaure luego con `./scripts/ops.sh datos`. Fuera de esa demostración, no edite tablas desde Navicat.

## 4. PyCharm 2026.1: abrir el proyecto

**No use *New Project*** (la pantalla de *Pure Python* crearía un proyecto vacío con `main.py`). El código ya existe:

1. Descomprima `mantenimiento-laboratorios-udistrital-v1.1.0.zip` en `E:\pythonProjects\`. Queda `E:\pythonProjects\mantenimiento-laboratorios-udistrital\`.
2. **File → Open** → esa carpeta → **Trust Project**.

### Intérprete: Python 3.12, no 3.14

Las dependencias están fijadas para la imagen Docker (`python:3.12-slim`). `pydantic==2.10.3` y `psycopg[binary]==3.2.3` no traen paquetes precompilados para Python 3.14, así que con su 3.14 actual `pip install` falla o intenta compilar. Use 3.12 para que local y contenedor coincidan:

1. **Settings → Project → Python Interpreter → Add Interpreter → Add Local Interpreter**.
2. Tipo **uv** (si no lo tiene, PyCharm ofrece instalarlo) → **Python version: 3.12**. uv descarga Python 3.12 sin tocar su 3.14 del sistema. Ubicación del entorno: `.venv` en la raíz del proyecto.
3. Si prefiere no usar uv: `winget install Python.Python.3.12` en PowerShell y luego *Project venv* con ese ejecutable.
4. Terminal de PyCharm (abre con el entorno activo):

```powershell
uv pip install -r api/requirements.txt     # o: pip install -r api/requirements.txt
```

### Estructura y ejecutor de pruebas

- Clic derecho en la carpeta `api` → **Mark Directory as → Sources Root** (así se resuelve `from app...`).
- **Settings → Tools → Python Integrated Tools → Default test runner: pytest**.
- El proyecto ya trae `api/pytest.ini` (`pythonpath = .`) y configuraciones en `.run/`, que PyCharm muestra en el selector de ejecución de arriba a la derecha:

| Configuración | Necesita base de datos | Para qué |
| :--- | :--- | :--- |
| Pruebas unitarias | No | Caso unitario del enunciado: cambios de estado, cierre repetido, 90/150 |
| Pruebas de contrato | No | Rutas y esquemas OpenAPI, rechazo de prioridad inválida |
| Pruebas de integración (BD por túnel) | Sí, túnel `G4-postgres-sandbox` (15432) | Caso de integración: ficha completa por la API, un cierre, tablero disponible. **Reinicia los datos de la base.** |
| API local (uvicorn, BD por túnel) | Sí, túnel `G4-postgres-sandbox` (15432) | Depurar con breakpoints en <http://127.0.0.1:8000/docs> usando la base de la EC2 |

Para las dos últimas: copie `api/.env.local.example` como `api/.env.local` y pegue la contraseña. Ese archivo está en `.gitignore`. Si PyCharm avisa que el módulo de una configuración no existe (pasa cuando la carpeta tiene otro nombre), edítela y elija el módulo del proyecto. Si no aparecen las configuraciones: clic derecho en `api/tests/unit` → **Run 'pytest in unit'**.

### Sin git en el equipo

PyCharm no necesita git para editar y probar. Para llevar cambios al repositorio: arrastre los archivos modificados con el SFTP de MobaXterm a la carpeta del clon en la EC2 y haga `git add / commit / push` allí, como en el paso 5 de la guía.

---

## Orden recomendado hoy

1. EC2 lanzada → sesión MobaXterm → arrastrar el zip → paso 5 de la guía (clone, unzip, commit, tag, push).
2. Pasos 6–7 de la guía (`preparar`, `up`, `migrar`, `datos`, `pruebas`, `ficha`, `escala`…).
3. Túneles `G4-app` y `G4-postgres-sandbox` → navegador y Navicat.
4. PyCharm: Python 3.12, pruebas unitarias y de contrato en verde. La integración y la API local son opcionales.
