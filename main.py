import os
import time
import threading
import subprocess

import serial
import serial.tools.list_ports
from flask import Flask, jsonify
from waitress import serve
from dotenv import load_dotenv

app = Flask(__name__)

SCALE_VID = 1027
SCALE_PID = 24577
SCALE_SERIAL = "BG010OF3A"


def find_scale_port():
    for port in serial.tools.list_ports.comports():
        match = (port.vid == SCALE_VID and
                 port.pid == SCALE_PID and
                 port.serial_number == SCALE_SERIAL)
        if match:
            return port.device
    return None


scale_port = find_scale_port()
if not scale_port:
    raise Exception("Scale not found - check USB connection")

ser = serial.Serial(scale_port, baudrate=9600, timeout=1)

latest_weight = "No reading"


def read_weight_continuously():
    global latest_weight
    while True:
        try:
            ser.reset_input_buffer()
            ser.write(b'S\r\n')

            deadline = time.time() + 3
            value = None

            while time.time() < deadline:
                raw = ser.readline()
                line = raw.decode("utf-8", errors="ignore").strip()
                print(f"[serial] received: '{line}'")

                if "kg" in line:
                    parts = line.split()
                    for p in parts:
                        try:
                            value = float(p)
                            break
                        except ValueError:
                            continue
                    if value:
                        break
                    
                elif "S A" in line:
                    time.sleep(0.2)

            latest_weight = value if value else "No stable reading"
            time.sleep(5)

        except Exception as e:
            latest_weight = f"ERROR: {e}"

        time.sleep(0.2)


@app.route("/weight", methods=["GET"])
def get_weight():
    return jsonify({"weight": latest_weight})


def run_server():
    serve(app, host="0.0.0.0", port=5000)


class SshTunnel:
    def __init__(self, remote_port, local_port, user, host):
        self.remote_port = remote_port
        self.local_port = local_port
        self.user = user
        self.host = host
        self.process = None

    def start(self):
        cmd = [
            "ssh",
            "-N",
            "-R", f"{self.remote_port}:127.0.0.1:{self.local_port}",
            f"{self.user}@{self.host}"
        ]
        print("Starting a weight reading...")
        self.process = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        print("Weight reading active")

    def stop(self):
        if self.process:
            print("Turning off weight reading..")
            self.process.terminate()
            self.process.wait()
            print("Weight reading disabled")


if __name__ == "__main__":
    load_dotenv()
    HOST = os.getenv("HOST", "localhost")
    USER = os.getenv("SSH_USER", "root")
    REMOTE_PORT = int(os.getenv("REMOTE_PORT", 5000))
    LOCAL_PORT = int(os.getenv("LOCAL_PORT", 5000))

    weight_thread = threading.Thread(
        target=read_weight_continuously,
        daemon=True
    )
    weight_thread.start()

    tunnel = SshTunnel(
        remote_port=REMOTE_PORT,
        local_port=LOCAL_PORT,
        user=USER,
        host=HOST
    )

    tunnel_thread = threading.Thread(
        target=tunnel.start,
        daemon=True
    )
    tunnel_thread.start()

    server_thread = threading.Thread(
        target=run_server,
        daemon=True
    )
    server_thread.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        tunnel.stop()
        print("Application completed")
