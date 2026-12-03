#!/usr/bin/env python3
"""
Script de prueba de escalamiento para Mantenimiento de Laboratorios.
Mezcla 70% consultas de disponibilidad (coordinación) y 30% escrituras de órdenes (técnicos/docentes).
Uso: python3 loadtest/prueba_escala.py --url http://127.0.0.1:8080 --workers 10 --duration 30
"""
import argparse
import concurrent.futures
import json
import random
import statistics
import time
import urllib.request
import urllib.error


def percentile(data, p):
    if not data:
        return 0.0
    k = (len(data) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(data) - 1)
    if f == c:
        return data[f]
    return data[f] + (data[c] - data[f]) * (k - f)


def worker(base_url, end_time, wid):
    latencias_ms = []
    ok = 0
    errores = 0
    lecturas = 0
    escrituras = 0

    while time.time() < end_time:
        es_lectura = random.random() < 0.70
        t0 = time.perf_counter()
        try:
            if es_lectura:
                lecturas += 1
                req = urllib.request.Request(f"{base_url}/api/v1/laboratorios/Lab-Redes-1/disponibilidad")
                with urllib.request.urlopen(req, timeout=5) as resp:
                    resp.read()
                    if resp.status == 200:
                        ok += 1
                    else:
                        errores += 1
            else:
                escrituras += 1
                payload = json.dumps({
                    "equipo_id": random.choice([1, 2, 3]),
                    "tipo_falla": f"Falla carga worker {wid}",
                    "prioridad": random.choice(["media", "alta"]),
                    "responsable": f"tecnico_{wid}",
                }).encode("utf-8")
                req = urllib.request.Request(
                    f"{base_url}/api/v1/ordenes",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    resp.read()
                    if resp.status in (200, 201):
                        ok += 1
                    else:
                        errores += 1
        except Exception:
            errores += 1
        latencias_ms.append((time.perf_counter() - t0) * 1000.0)

    return latencias_ms, ok, errores, lecturas, escrituras


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--duration", type=int, default=30)
    args = parser.parse_args()

    t_inicio = time.time()
    end_time = t_inicio + args.duration

    todas_lat = []
    total_ok = 0
    total_err = 0
    total_lec = 0
    total_esc = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(worker, args.url, end_time, i) for i in range(args.workers)]
        for f in futs:
            lats, ok, err, lec, esc = f.result()
            todas_lat.extend(lats)
            total_ok += ok
            total_err += err
            total_lec += lec
            total_esc += esc

    dur_real = time.time() - t_inicio
    todas_lat.sort()
    total = total_ok + total_err
    ops_s = total_ok / dur_real if dur_real > 0 else 0.0
    tasa_err = (total_err / total * 100.0) if total > 0 else 0.0
    p50 = percentile(todas_lat, 50)
    p95 = percentile(todas_lat, 95)

    resumen = {
        "workers": args.workers,
        "duracion_s": round(dur_real, 2),
        "total_ops": total,
        "lecturas": total_lec,
        "escrituras": total_esc,
        "ops_por_segundo": round(ops_s, 2),
        "latencia_p50_ms": round(p50, 2),
        "latencia_p95_ms": round(p95, 2),
        "tasa_errores_pct": round(tasa_err, 2),
    }
    print(json.dumps(resumen, indent=2))


if __name__ == "__main__":
    main()
