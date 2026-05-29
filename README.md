# Scale Reader

A lightweight Python service that reads weight data from a USB scale, exposes it via a API, and tunnels the endpoint to a remote server over SSH.

---

## Overview

The application does three things concurrently:

1. **Reads weight** from a USB serial scale every 5 seconds
2. **Serves the latest reading** via a simple HTTP endpoint
3. **Tunnels the endpoint** to a remote server using an SSH reverse tunnel

---

## Requirements

- Python 3.8+
- USB scale with known VID/PID/serial number
- SSH access to a remote server
- Dependencies

### Install dependencies

```bash
pip install -r requirements.txt
```

---

## Configuration

Create a `.env` file in the project root:

```env
HOST=localhost
SSH_USER=your_ssh_user
REMOTE_PORT=5000
LOCAL_PORT=5000
```

| Variable | Description | Default |
|----------|-------------|---------|
| `HOST` | Remote server hostname or IP | `localhost` |
| `SSH_USER` | SSH username for the remote server | `root` |
| `REMOTE_PORT` | Port exposed on the remote server | `5000` |
| `LOCAL_PORT` | Local port the Flask server listens on | `5000` |

---

## Running

```bash
python main.py
```

The application will:
1. Locate the scale by USB identifiers — exits with an error if not found
2. Start the weight reading thread
3. Start the SSH reverse tunnel
4. Start the HTTP server

---

## API

### `GET /weight`

Returns the latest weight reading.

**Response:**

```json
{ "weight": 3.57 }
```

**Possible values:**

| Value | Meaning |
|-------|---------|
| `float` | Weight in kg |
| `"No stable reading"` | Scale connected but no valid reading within 3s timeout |
| `"No reading"` | Initial state before first read cycle |
| `"ERROR: ..."` | Exception from serial communication |

> **Note:** `0.0` is treated as no reading by design. The scale returns `0.0` when empty, which is not a useful measurement in this domain.

---

## Architecture

```
USB Scale
   │  (serial, 9600 baud)
   ▼
read_weight_continuously()   ← background thread
   │
   ▼
latest_weight (global)
   │
   ▼
Flask /weight endpoint       ← Waitress, 0.0.0.0:LOCAL_PORT
   
SSH Reverse Tunnel           ← exposes LOCAL_PORT as REMOTE_PORT on remote server
```

### Threads

| Thread | Role |
|--------|------|
| `weight_thread` | Continuously polls the scale |
| `tunnel_thread` | Starts the SSH subprocess |
| `server_thread` | Runs the Waitress HTTP server |

The main thread blocks on `while True: time.sleep(1)` and handles `KeyboardInterrupt` to cleanly stop the SSH tunnel.

---

## Serial Protocol

The scale communicates over **RS-232 via USB** (CDC/ACM virtual serial port) at 9600 baud.

The application communicates with the scale using a simple request/response protocol:

- Sends `S\r\n` to request a stable weight reading
- Waits up to **3 seconds** for a response containing `kg`
- Parses the numeric value from the response line
- If the response contains `S A` (scale active / unstable), waits 200ms and retries within the deadline

---

## Stopping

Press `Ctrl+C`. The SSH tunnel subprocess will be terminated cleanly.

```
Turning off weight reading..
Weight reading disabled
Application completed
```

---

## Notes

- The SSH tunnel uses `-N` flag (no remote command, tunnel only)
- SSH output is suppressed (`stdout` and `stderr` discarded) — check your SSH config if the tunnel does not connect
- The application will raise an exception on startup if the scale is not detected
