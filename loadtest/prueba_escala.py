#!/usr/bin/env python3
"""
Prueba de escalamiento (caso del enunciado, proyecto 4):
  "Simular la actualización de órdenes por varios técnicos mientras la coordinación consulta
   la disponibilidad. Comparar el número de actualizaciones por segundo y los tiempos de
   consulta, y verificar el estado final de cada equipo con su historial."

- Cada TÉCNICO simulado recorre sus propios equipos de Lab-Carga y ejecuta el ciclo completo
  de una orden: reportar → asignar → iniciar → cerrar (4 actualizaciones por orden).
- Cada COORDINADOR simulado consulta en bucle la disponibilidad de Lab-Carga (actual e histórica).
- Al terminar se llama a /consistencia: la ficha de cada equipo debe coincidir con su bitácora.

Solo usa la biblioteca estándar (corre con el python3 de la EC2, sin instalar nada).
Uso: python3 loadtest/prueba_escala.py --tecnicos 4 --coordinadores 2 --duration 30
"""
import argparse
import concurrent.futures
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta


def percentil(datos, p):
    if not datos:
        return 0.0
    datos = sorted(datos)
    k = (len(datos) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(datos) - 1)
    return datos[f] + (datos[c] - datos[f]) * (k - f)


def llamar(base, metodo, ruta, cuerpo=None, timeout=10):
    """Devuelve (código HTTP, json o None, latencia en ms). Código 0 = error de red."""
    data = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(base + ruta, data=data, method=metodo,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, (json.loads(body) if body else None), (time.perf_counter() - t0) * 1000
    except urllib.error.HTTPError as e:
        return e.code, None, (time.perf_counter() - t0) * 1000
    except Exception:
        return 0, None, (time.perf_counter() - t0) * 1000


def tecnico(base, fin, wid, equipos):
    m = {"lat": [], "ok": 0, "err": 0, "conflictos": 0, "cerradas": 0}

    def paso(metodo, ruta, cuerpo, esperado):
        code, body, ms = llamar(base, metodo, ruta, cuerpo)
        m["lat"].append(ms)
        if code in esperado:
            m["ok"] += 1
        elif code == 409:
            m["conflictos"] += 1
        else:
            m["err"] += 1
        return code, body

    i = 0
    while time.time() < fin and equipos:
        eq = equipos[i % len(equipos)]
        i += 1
        quien = f"tecnico_{wid}"
        code, body = paso("POST", "/api/v1/ordenes", {
            "equipo_id": eq, "tipo_falla": f"Falla simulada {i}", "prioridad": "media",
            "responsable": f"docente_carga_{wid}"}, (201,))
        if code != 201 or not body:
            continue
        oid = body["id"]
        if body.get("vinculado"):           # el equipo ya tenía una orden abierta: se continúa esa
            continue
        if paso("PATCH", f"/api/v1/ordenes/{oid}/asignar",
                {"tecnico": quien, "responsable": "coord_carga"}, (200,))[0] != 200:
            continue
        if paso("PATCH", f"/api/v1/ordenes/{oid}/iniciar", {"responsable": quien}, (200,))[0] != 200:
            continue
        if paso("PATCH", f"/api/v1/ordenes/{oid}/cerrar",
                {"responsable": quien, "trabajo_realizado": "Ajuste simulado"}, (200,))[0] == 200:
            m["cerradas"] += 1
    return "tecnico", m


def coordinador(base, fin, lab):
    m = {"lat": [], "ok": 0, "err": 0}
    n = 0
    while time.time() < fin:
        n += 1
        ruta = f"/api/v1/laboratorios/{lab}/disponibilidad"
        if n % 2 == 0:  # alterna consulta actual (ficha) y consulta histórica (bitácora)
            ruta += "?fecha_hora=" + (datetime.now() - timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%S")
        code, _, ms = llamar(base, "GET", ruta)
        m["lat"].append(ms)
        m["ok" if code == 200 else "err"] += 1
    return "coordinador", m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--lab", default="Lab-Carga")
    ap.add_argument("--tecnicos", type=int, default=4)
    ap.add_argument("--coordinadores", type=int, default=2)
    ap.add_argument("--duration", type=int, default=30)
    a = ap.parse_args()

    code, body, _ = llamar(a.url, "GET", "/api/v1/equipos")
    if code != 200:
        raise SystemExit(f"No se pudo leer /api/v1/equipos (HTTP {code}). ¿Se cargaron los datos (ops.sh datos)?")
    ids = [e["id"] for e in body["equipos"] if e["laboratorio"] == a.lab]
    if len(ids) < a.tecnicos:
        raise SystemExit(f"{a.lab} tiene {len(ids)} equipos; se necesitan al menos {a.tecnicos}.")
    reparto = [ids[w::a.tecnicos] for w in range(a.tecnicos)]  # cada técnico atiende sus equipos

    t0 = time.time()
    fin = t0 + a.duration
    res = {"tecnico": [], "coordinador": []}
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.tecnicos + a.coordinadores) as ex:
        futs = [ex.submit(tecnico, a.url, fin, w, reparto[w]) for w in range(a.tecnicos)]
        futs += [ex.submit(coordinador, a.url, fin, a.lab) for _ in range(a.coordinadores)]
        for f in futs:
            rol, m = f.result()
            res[rol].append(m)
    dur = time.time() - t0

    act_lat = [x for m in res["tecnico"] for x in m["lat"]]
    con_lat = [x for m in res["coordinador"] for x in m["lat"]]
    act_ok = sum(m["ok"] for m in res["tecnico"])
    act_err = sum(m["err"] for m in res["tecnico"])
    conflictos = sum(m["conflictos"] for m in res["tecnico"])
    cerradas = sum(m["cerradas"] for m in res["tecnico"])
    con_ok = sum(m["ok"] for m in res["coordinador"])
    con_err = sum(m["err"] for m in res["coordinador"])
    total = act_ok + act_err + conflictos + con_ok + con_err

    # Verificación final: estado de cada equipo (ficha) contra su historial (bitácora)
    time.sleep(1)
    code, cons, _ = llamar(a.url, "GET", f"/api/v1/laboratorios/{a.lab}/consistencia")
    verif = cons["resumen"] if code == 200 else {"error": f"HTTP {code}"}

    print(json.dumps({
        "tecnicos": a.tecnicos,
        "coordinadores": a.coordinadores,
        "duracion_s": round(dur, 2),
        "actualizaciones_ok": act_ok,
        "actualizaciones_por_segundo": round(act_ok / dur, 2),
        "actualizacion_p95_ms": round(percentil(act_lat, 95), 2),
        "ordenes_cerradas": cerradas,
        "conflictos_409": conflictos,
        "consultas_ok": con_ok,
        "consultas_por_segundo": round(con_ok / dur, 2),
        "consulta_p50_ms": round(percentil(con_lat, 50), 2),
        "consulta_p95_ms": round(percentil(con_lat, 95), 2),
        "errores": act_err + con_err,
        "tasa_errores_pct": round((act_err + con_err) / total * 100, 2) if total else 0.0,
        "verificacion_final": verif,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
