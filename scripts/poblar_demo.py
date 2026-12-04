#!/usr/bin/env python3
"""
Pobla órdenes de mantenimiento realistas A TRAVÉS DE LA API (no con SQL directo), de modo que
cada orden genera su bitácora en transacciones reales y respeta las reglas del sistema:
transiciones válidas, orden cronológico, vínculo de segundos reportes y cierre idempotente.

- Recorre los equipos de los laboratorios indicados y, para cada uno, genera ciclos
  reporte → asignación → inicio → cierre a lo largo de los últimos N días.
- Algunas fallas reciben un segundo reporte (queda vinculado a la misma orden).
- El último ciclo de algunos equipos queda abierto, asignado o en reparación, para que el
  tablero muestre órdenes pendientes de distintas prioridades.
- Al final reintenta un cierre ya hecho (debe devolver procesado=false) y verifica que la
  ficha de cada equipo coincida con su bitácora.

Solo biblioteca estándar. Resultado reproducible con --semilla.
Uso:  python3 scripts/poblar_demo.py [--url http://127.0.0.1:8080] [--dias 5] [--semilla 42]
      [--laboratorios Lab-Electronica-2,Lab-Sistemas-3,Lab-Fisica-1]
"""
import argparse
import json
import random
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

FALLAS = {
    "ELEC": ["No muestra señal en canal 2", "Pantalla congelada", "Salida de voltaje inestable",
             "Punta de prueba dañada", "No enciende", "Ventilador ruidoso", "Calibración vencida"],
    "SIS": ["No arranca el sistema operativo", "Teclado no responde", "Sin conexión de red",
            "Disco con sectores dañados", "Pantalla azul al iniciar", "Lámpara del proyector fundida",
            "Puerto del switch sin enlace"],
    "FIS": ["Sensor sin lectura", "Fotocompuerta desalineada", "Compresor del riel sin presión",
            "Balanza fuera de calibración", "Interfaz no reconocida por el PC", "Cable USB dañado"],
}
TRABAJOS = {
    "ELEC": ["Reemplazo de punta y verificación", "Actualización de firmware", "Ajuste y calibración",
             "Cambio de fusible", "Limpieza y cambio de ventilador"],
    "SIS": ["Reinstalación del sistema operativo", "Cambio de teclado", "Reemplazo de disco SSD",
            "Cambio de lámpara", "Reemplazo de patch cord y prueba de puerto"],
    "FIS": ["Recalibración del sensor", "Alineación de fotocompuertas", "Mantenimiento del compresor",
            "Calibración con masas patrón", "Reinstalación de drivers y cambio de cable"],
}
PRIORIDADES = ["baja", "media", "media", "alta", "alta", "critica"]
DOCENTES = ["doc_ramirez", "doc_martinez", "doc_gomez", "doc_herrera", "doc_lopez"]
COORDINADORES = ["coord_lab_1", "coord_lab_2"]
TECNICOS = ["tec_suarez", "tec_rojas", "tec_castro", "tec_moreno"]


def llamar(base, metodo, ruta, cuerpo=None):
    data = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(base + ruta, data=data, method=metodo,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except Exception:
            return e.code, None


def iso(ts):
    return ts.strftime("%Y-%m-%dT%H:%M:%S")


def familia(codigo):
    return "ELEC" if "ELEC" in codigo else "SIS" if "SIS" in codigo else "FIS"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--dias", type=int, default=5)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--laboratorios", default="Lab-Electronica-2,Lab-Sistemas-3,Lab-Fisica-1")
    a = ap.parse_args()
    rnd = random.Random(a.semilla)
    labs = [x.strip() for x in a.laboratorios.split(",") if x.strip()]

    code, body = llamar(a.url, "GET", "/api/v1/equipos")
    if code != 200:
        raise SystemExit(f"No se pudo leer /api/v1/equipos (HTTP {code}).")
    equipos = [e for e in body["equipos"] if e["laboratorio"] in labs]
    if not equipos:
        raise SystemExit("No hay equipos en esos laboratorios. Ejecute antes: ./scripts/ops.sh poblar (carga 004_demo_laboratorios.sql).")

    # Hora del servidor: los contenedores trabajan en UTC sin zona; se deja 1 h de margen.
    fin = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0) - timedelta(hours=1)
    inicio = fin - timedelta(days=a.dias)
    stats = Counter()
    cerradas = []

    def paso(metodo, ruta, cuerpo, esperado):
        c, b = llamar(a.url, metodo, ruta, cuerpo)
        if c not in esperado:
            stats["rechazos"] += 1
            print(f"  ! {metodo} {ruta} -> HTTP {c}: {(b or {}).get('detail')}")
            return None
        return b

    for eq in equipos:
        fam = familia(eq["codigo"])
        t = inicio + timedelta(hours=rnd.uniform(0, 30))
        while t < fin:
            # Reporte del docente
            prio = rnd.choice(PRIORIDADES)
            r = paso("POST", "/api/v1/ordenes", {
                "equipo_id": eq["id"], "tipo_falla": rnd.choice(FALLAS[fam]), "prioridad": prio,
                "responsable": rnd.choice(DOCENTES), "fecha_hora": iso(t)}, (201,))
            if not r:
                break
            oid = r["id"]
            stats["ordenes"] += 1
            # Segundo reporte de la misma falla (se vincula a la misma orden)
            if rnd.random() < 0.25:
                t2 = t + timedelta(minutes=rnd.randint(5, 40))
                if t2 < fin and paso("POST", "/api/v1/ordenes", {
                        "equipo_id": eq["id"], "tipo_falla": "Otro docente confirma la falla", "prioridad": prio,
                        "responsable": rnd.choice(DOCENTES), "fecha_hora": iso(t2)}, (201,)):
                    stats["reportes_vinculados"] += 1
                    t = t2
            # Asignación (más rápida si la prioridad es alta)
            espera = {"critica": (5, 30), "alta": (10, 60), "media": (30, 180), "baja": (60, 480)}[prio]
            t_asig = t + timedelta(minutes=rnd.randint(*espera))
            if t_asig >= fin:
                break
            tec = rnd.choice(TECNICOS)
            if not paso("PATCH", f"/api/v1/ordenes/{oid}/asignar",
                        {"tecnico": tec, "responsable": rnd.choice(COORDINADORES), "fecha_hora": iso(t_asig)}, (200,)):
                break
            t_ini = t_asig + timedelta(minutes=rnd.randint(10, 150))
            if t_ini >= fin:
                break
            if not paso("PATCH", f"/api/v1/ordenes/{oid}/iniciar", {"responsable": tec, "fecha_hora": iso(t_ini)}, (200,)):
                break
            t_fin = t_ini + timedelta(minutes=rnd.randint(20, 240))
            if t_fin >= fin:
                break
            if not paso("PATCH", f"/api/v1/ordenes/{oid}/cerrar", {
                    "responsable": tec, "trabajo_realizado": rnd.choice(TRABAJOS[fam]), "fecha_hora": iso(t_fin)}, (200,)):
                break
            cerradas.append((oid, tec))
            # Próxima falla del mismo equipo: entre medio día y tres días después
            t = t_fin + timedelta(hours=rnd.uniform(12, 72))

    # Idempotencia: reenviar un cierre ya hecho no debe duplicar la bitácora
    if cerradas:
        oid, tec = cerradas[0]
        c, b = llamar(a.url, "PATCH", f"/api/v1/ordenes/{oid}/cerrar",
                      {"responsable": tec, "trabajo_realizado": "Reenvío de prueba"})
        stats["cierre_repetido_ignorado"] = int(c == 200 and b and b.get("procesado") is False)

    # Resumen por laboratorio y verificación ficha vs. bitácora
    print(f"\nPeríodo simulado: {iso(inicio)} → {iso(fin)} (hora del servidor, UTC)")
    print(f"Órdenes creadas: {stats['ordenes']} · reportes vinculados: {stats['reportes_vinculados']} · "
          f"rechazos de la API: {stats['rechazos']} · cierre repetido ignorado: {'sí' if stats['cierre_repetido_ignorado'] else 'no'}")
    print(f"\n{'Laboratorio':<20}{'Equipos':>8}{'Disp.':>7}{'Falla':>7}{'Repar.':>8}{'Pend.':>7}{'MTTR (min)':>12}{'Ficha=bitácora':>16}")
    for lab in labs:
        _, d = llamar(a.url, "GET", f"/api/v1/laboratorios/{lab}/disponibilidad")
        _, c = llamar(a.url, "GET", f"/api/v1/laboratorios/{lab}/consistencia")
        r = d["resumen"]
        print(f"{lab:<20}{r['total_equipos']:>8}{r['disponibles']:>7}{r['falla_reportada']:>7}{r['en_reparacion']:>8}"
              f"{len(d['ordenes_pendientes']):>7}{str(r['mttr_minutos']):>12}"
              f"{str(c['resumen']['coinciden']) + '/' + str(c['resumen']['equipos']):>16}")
    _, o = llamar(a.url, "GET", "/api/v1/ordenes?limite=500")
    print("\nÓrdenes por estado:", dict(Counter(x["estado"] for x in o["ordenes"])))


if __name__ == "__main__":
    main()
