"""
Simula un sensor ESP32 enviando lecturas ambientales
(temperatura, humedad, presion) por HTTP hacia NiFi.
"""

import argparse
import json
import random
import time
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Endpoint por defecto: el ListenHTTP de NiFi que recibe las lecturas simuladas.
DEFAULT_URL = "http://localhost:8081/esp32/ingest"


@dataclass
class DeviceState:
    """Guarda el estado (ultima lectura) de un dispositivo ESP32 simulado."""

    device_id: str
    # Los valores iniciales se generan una sola vez, al crear el dispositivo,
    # dentro de rangos "realistas" para un ambiente interior.
    temperature: float = field(default_factory=lambda: round(random.uniform(22, 27), 1))
    humidity: float = field(default_factory=lambda: round(random.uniform(50, 65), 1))
    pressure: float = field(default_factory=lambda: round(random.uniform(1008, 1018), 1))

    def next_reading(self) -> dict:
        """Avanza cada variable con un pequeno paso aleatorio (random walk)
        y arma el payload JSON que se envia a NiFi."""
        self.temperature = _walk(self.temperature, step=0.3, low=15, high=35)
        self.humidity = _walk(self.humidity, step=0.8, low=20, high=90)
        self.pressure = _walk(self.pressure, step=0.4, low=990, high=1030)
        return {
            "device_id": self.device_id,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "temperatura": self.temperature,
            "humedad": self.humidity,
            "presion": self.pressure,
        }


def _walk(value: float, step: float, low: float, high: float) -> float:
    """Suma un desplazamiento aleatorio entre -step y +step, y recorta
    el resultado para que no se salga del rango [low, high]. Esto simula
    una variable fisica que cambia poco a poco en vez de saltar al azar."""
    value += random.uniform(-step, step)
    value = max(low, min(high, value))
    return round(value, 1)


def send_reading(url: str, payload: dict, timeout: float) -> None:
    """Envia una lectura como POST JSON al endpoint de NiFi."""
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        print(f"[{payload['device_id']}] {payload} -> HTTP {response.status}")


def parse_args() -> argparse.Namespace:
    """Define y lee los argumentos de linea de comandos del simulador."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL, help=f"Endpoint de NiFi (default: {DEFAULT_URL})")
    parser.add_argument("--device-id", default="esp32-01", help="ID del dispositivo (default: esp32-01)")
    parser.add_argument("--interval", type=float, default=5.0, help="Segundos entre envios (default: 5)")
    parser.add_argument("--iterations", type=int, default=0, help="Numero de envios a realizar, 0 = infinito")
    parser.add_argument("--timeout", type=float, default=5.0, help="Timeout HTTP en segundos (default: 5)")
    return parser.parse_args()


def main() -> None:
    """Bucle principal: crea el dispositivo y envia lecturas periodicas hasta --iterations o Ctrl+C."""
    args = parse_args()
    device = DeviceState(device_id=args.device_id)

    count = 0  # numero de envios ya realizados
    try:
        # Si --iterations es 0, el bucle corre indefinidamente (hasta Ctrl+C).
        while args.iterations == 0 or count < args.iterations:
            payload = device.next_reading()
            try:
                send_reading(args.url, payload, args.timeout)
            except urllib.error.URLError as exc:
                # No detiene la simulacion si NiFi esta caido o inalcanzable;
                # solo lo reporta y sigue con la siguiente iteracion.
                print(f"[{device.device_id}] error enviando a {args.url}: {exc}")
            count += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nSimulacion detenida.")


if __name__ == "__main__":
    main()
