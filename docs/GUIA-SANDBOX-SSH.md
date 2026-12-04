# Guía de despliegue en el sandbox de AWS Academy por SSH

Ruta pensada para un portátil **Windows sin git instalado**: el portátil solo usa `ssh` y `scp`, que ya vienen con Windows 10/11 (OpenSSH). Git, Docker y todo lo demás corren dentro de la EC2. Basada en la [preparación de Learner Lab de LibreReserva](https://github.com/eshernan/informatica-i-arquitectura-ia/blob/update_esteban/aws-learner-lab/sesiones/14_pruebas_entrega/PREPARACION_AWS_LEARNER_LAB.md) del curso, usando su ruta de "acceso SSH de respaldo".

Convenciones: `PS>` = PowerShell en el portátil; `ec2$` = terminal SSH de la EC2. Reemplace `IP_PUBLICA` por la IPv4 pública de la instancia.

---

## 0. Comprobación en el portátil (1 min)

```powershell
PS> ssh -V      # debe responder "OpenSSH_for_Windows_..."
PS> scp         # debe mostrar la ayuda de uso
```

Si `ssh` no existe: **Configuración → Sistema → Características opcionales → Agregar → Cliente OpenSSH**.

## 1. Token de GitHub de un solo uso (3 min)

El repositorio es privado, así que la EC2 necesita un token para clonarlo y subir cambios.

1. GitHub → foto de perfil → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Nombre `ec2-sustentacion`, expiración **7 días**, *Repository access* → **Only select repositories** → `mantenimiento-laboratorios-udistrital`.
3. *Permissions → Repository permissions → Contents* → **Read and write**. Generar y copiar el token (`github_pat_…`). No se guarda en ningún archivo.

## 2. Iniciar el laboratorio y descargar la llave (3 min)

1. AWS Academy → **Learner Lab → Start Lab**; esperar el círculo verde junto a **AWS**.
2. **AWS Details → Download PEM** → se descarga `labsuser.pem` (llave del par `vockey`).
3. Anotar la región que indica el README del sandbox (normalmente `us-east-1`).

Proteger la llave en Windows (OpenSSH rechaza llaves con permisos abiertos):

```powershell
PS> mkdir $env:USERPROFILE\.ssh -Force
PS> Move-Item $env:USERPROFILE\Downloads\labsuser.pem $env:USERPROFILE\.ssh\labsuser.pem -Force
PS> $k = "$env:USERPROFILE\.ssh\labsuser.pem"
PS> icacls $k /inheritance:r
PS> icacls $k /grant:r "$($env:USERNAME):(R)"
```

## 3. Lanzar la EC2 (5 min)

Clic en **AWS** (consola) → región del lab → **EC2 → Launch instance**:

| Campo | Valor |
| :--- | :--- |
| Name | `mant-labs-g4` · etiquetas opcionales `Course=InformaticaI`, `Team=G4` |
| AMI | **Ubuntu Server 24.04 LTS (HVM), SSD**, 64-bit (x86) |
| Instance type | `t3.small` |
| Key pair | **vockey** |
| Network settings → Edit | VPC por defecto · *Auto-assign public IP* **Enable** · *Create security group* `mant-labs-ssh` · regla **SSH, TCP 22, Source type: My IP** (no agregar 8080) |
| Storage | **20 GiB gp2** (*Advanced* → *Delete on termination: Yes*) |
| Advanced details → IAM instance profile | **LabInstanceProfile** |

**Launch instance** → esperar *Running* y *2/2 status checks* → copiar **Public IPv4 address**.

## 4. Conectarse por SSH con túnel a la aplicación (2 min)

> **Con MobaXterm:** cree la sesión SSH y los túneles como indica la [guía de herramientas](GUIA-HERRAMIENTAS-WINDOWS.md) (secciones 1 y 2) y salte al paso 5; el zip se arrastra al explorador SFTP en lugar de usar `scp`. Lo siguiente es la alternativa con el OpenSSH de PowerShell.

Crear un alias para no repetir parámetros. En PowerShell:

```powershell
PS> notepad $env:USERPROFILE\.ssh\config
```

Pegar y guardar (sin extensión `.txt`):

```
Host labs-g4
    HostName IP_PUBLICA
    User ubuntu
    IdentityFile ~/.ssh/labsuser.pem
    LocalForward 8080 127.0.0.1:8080
    ServerAliveInterval 30
```

```powershell
PS> ssh labs-g4          # la primera vez responder "yes" a la huella
```

Esa sesión abre la terminal **y** el túnel: mientras esté abierta, `http://127.0.0.1:8080` en el navegador del portátil llega a Caddy dentro de la EC2 sin abrir el puerto 8080 en internet. Si el 8080 del portátil está ocupado, cambie la línea a `LocalForward 18080 127.0.0.1:8080` y use `http://127.0.0.1:18080`.

> Alternativa sin SSH: **EC2 → Connect → Session Manager** abre una terminal en el navegador (gracias a `LabInstanceProfile`). Sirve para los comandos, pero no da el túnel para ver la interfaz.

## 5. Subir la versión 1.1.0 al repositorio desde la EC2 (5 min)

Copiar el zip entregado desde el portátil (en **otra** ventana de PowerShell):

```powershell
PS> scp $env:USERPROFILE\Downloads\mantenimiento-laboratorios-udistrital-v1.1.0.zip labs-g4:~/
```

En la EC2:

```bash
ec2$ sudo apt-get update && sudo apt-get install -y git unzip
ec2$ git config --global user.name  "Carlos Eduardo Vanegas Gutiérrez"
ec2$ git config --global user.email "cevanegasg@udistrital.edu.co"
ec2$ git config --global credential.helper 'cache --timeout=7200'   # token solo en memoria, 2 h
ec2$ git clone https://cevanegas@github.com/cevanegas/mantenimiento-laboratorios-udistrital.git
#      Password: pegar el token github_pat_… (no se ve al escribir)
ec2$ unzip -o ~/mantenimiento-laboratorios-udistrital-v1.1.0.zip -d ~
ec2$ cd ~/mantenimiento-laboratorios-udistrital
ec2$ chmod +x scripts/*.sh loadtest/*.sh
ec2$ git status --short          # revisar: deben aparecer los archivos nuevos y modificados
ec2$ git add -A && git commit -m "v1.1.0: ops.sh, trazas, CI con SBOM, correcciones y guía de despliegue"
ec2$ git tag -a v1.1.0 -m "Versión presentada en la sustentación"
ec2$ git push origin main --follow-tags
ec2$ git rev-parse --short HEAD  # SHA de la versión presentada → anotarlo en el README
```

Comprobar en GitHub que aparecen `.gitignore`, `.github/workflows/ci.yml`, `deploy/.env.example` y `scripts/ops.sh`, y que en **Actions** el flujo termina en verde.

## 6. Preparar Docker y levantar la aplicación (8–10 min)

```bash
ec2$ cd ~/mantenimiento-laboratorios-udistrital
ec2$ ./scripts/ops.sh preparar
ec2$ exit                        # salir para que el grupo docker tenga efecto
```

```powershell
PS> ssh labs-g4
```

```bash
ec2$ cd ~/mantenimiento-laboratorios-udistrital
ec2$ ./scripts/ops.sh env        # deploy/.env con contraseña aleatoria
ec2$ ./scripts/ops.sh up 1       # construye la imagen (2–4 min la primera vez)
ec2$ ./scripts/ops.sh migrar
ec2$ ./scripts/ops.sh datos      # 3 equipos disponibles
ec2$ ./scripts/ops.sh estado     # contenedores, versión, salud, CPU/RAM
```

En el navegador del portátil: <http://127.0.0.1:8080/> y <http://127.0.0.1:8080/docs>.

## 7. Pruebas y evidencias (15–20 min)

```bash
ec2$ ./scripts/ops.sh pruebas    # 12 pruebas; informe en dist/pruebas/
ec2$ ./scripts/ops.sh ficha      # debe terminar con "la ficha se cumple completa"
ec2$ ./scripts/ops.sh escala     # ~3 min; tabla en dist/escalamiento/<fecha>/resultados.md
ec2$ ./scripts/ops.sh fallo      # fallo controlado de PostgreSQL
ec2$ ./scripts/ops.sh respaldo   # dump/restore/diff
ec2$ ./scripts/ops.sh ficha      # dejar la base en el estado de la ficha para la demo
```

Llevar las evidencias al repositorio (los resultados quedan versionados con la versión evaluada):

```bash
ec2$ mkdir -p docs/evidencias/sandbox
ec2$ cp dist/pruebas/*.txt dist/ficha/*.txt dist/fallo/*.txt docs/evidencias/sandbox/
ec2$ cp dist/escalamiento/*/resultados.md docs/evidencias/sandbox/escalamiento-resultados.md
ec2$ git add docs/evidencias/sandbox && git commit -m "Evidencias de ejecución en el sandbox" && git push
```

Copia local opcional en el portátil:

```powershell
PS> scp -r labs-g4:~/mantenimiento-laboratorios-udistrital/dist $env:USERPROFILE\Desktop\evidencias-g4
```

## 8. Retiro de recursos (después de la sustentación)

```bash
ec2$ ./scripts/ops.sh down
```

Consola: **EC2 → Instances → `mant-labs-g4` → Instance state → Terminate** · **EC2 → Volumes**: confirmar que no queda el disco de 20 GiB · **Security Groups**: borrar `mant-labs-ssh` · GitHub: borrar el token `ec2-sustentacion`.

---

## Problemas frecuentes

| Síntoma | Causa probable | Solución |
| :--- | :--- | :--- |
| `Connection timed out` | Cambió su IP (otra red) o la sesión del lab expiró y la instancia se detuvo | Editar la regla SSH del grupo de seguridad con **My IP**; si la instancia se reinició, su IP pública cambió: actualizar `HostName` en `~/.ssh/config` |
| `Permission denied (publickey)` | Usuario o llave incorrectos | Usuario `ubuntu`, llave `labsuser.pem` del mismo lab, par `vockey` |
| `WARNING: UNPROTECTED PRIVATE KEY FILE` | Permisos de la llave en Windows | Repetir los dos `icacls` del paso 2 |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | Nueva instancia con la IP de una anterior | `ssh-keygen -R IP_PUBLICA` |
| `permission denied ... docker.sock` | No se volvió a entrar tras `preparar` | `exit` y `ssh labs-g4` de nuevo |
| `bind [127.0.0.1]:8080: Address already in use` en el portátil | Otro programa usa el 8080 | Usar `LocalForward 18080 …` |
| `Authentication failed` al clonar | Token sin acceso al repo o con permiso de solo lectura al hacer push | Regenerar con *Contents: Read and write* sobre ese repositorio |
| La API no responde tras `up` | Imagen aún construyéndose o error de conexión a la base | `./scripts/ops.sh logs 80` |

La sesión de Learner Lab dura unas 4 horas; al expirar, la instancia se detiene pero no se borra. Al reanudar: **Start Lab**, iniciar la instancia, actualizar la IP en `~/.ssh/config`, `ssh labs-g4` y `./scripts/ops.sh up 1` (los datos siguen en el volumen).
