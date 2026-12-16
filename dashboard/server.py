"""
dashboard/server.py — JARVIS Local HTTP Dashboard

Served on port 8000, or the next free port if another program holds it.
Security at the application layer: AES-256-CBC with session-key-derived key.
CryptoJS is auto-downloaded once and served locally — no CDN needed after that.

Install deps:  pip install fastapi "uvicorn[standard]" cryptography
"""

import asyncio
import base64
import hashlib
import re
import secrets
import socket
import string
import time
from pathlib import Path

from core import journal

_DEPS_OK = False
try:
    from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
    from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, Response
    import uvicorn
    _DEPS_OK = True
except ImportError:
    pass

# python-multipart is required for file uploads — optional dependency
_UPLOAD_OK = False
try:
    from fastapi import UploadFile, File as FastAPIFile
    _UPLOAD_OK = True
except Exception:
    pass

BASE_DIR    = Path(__file__).resolve().parent.parent
STATIC_DIR  = Path(__file__).parent / "static"
PORT        = 8000          # preferred port; the next free one is used if taken
PORT_TRIES  = 20
MAX_UPLOAD_MB = 500


def _make_uploads_dir() -> Path:
    """Return (and create) the cross-platform uploads folder."""
    for candidate in [
        Path.home() / "Downloads" / "JARVIS Uploads",
        Path.home() / "Documents" / "JARVIS Uploads",
        BASE_DIR / "uploads",
    ]:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        except Exception:
            pass
    return BASE_DIR / "uploads"


UPLOADS_DIR = _make_uploads_dir()

def _get_gemini_key() -> str | None:
    try:
        import json as _json
        with open(BASE_DIR / "config" / "api_keys.json", "r", encoding="utf-8") as f:
            return _json.load(f).get("gemini_api_key")
    except Exception:
        return None

_KEY_CHARS = [c for c in (string.ascii_uppercase + string.digits)
              if c not in ('O', 'I', 'L', '0', '1')]

# ── AES-256-CBC ───────────────────────────────────────────────────────────────
_AES_SALT = b'JARVIS-DASHBOARD-v1'


def _derive_key(session_key: str) -> bytes:
    """SHA-256(sessionKey‖salt) → 32-byte AES-256 key (microseconds, no PBKDF2 needed)."""
    return hashlib.sha256(session_key.encode('utf-8') + _AES_SALT).digest()


def _decrypt_cbc(aes_key: bytes, enc_b64: str) -> str:
    """Decrypt base64(IV[16] ‖ ciphertext) with AES-256-CBC + PKCS7."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import padding as sym_pad
    raw      = base64.b64decode(enc_b64)
    iv, ct   = raw[:16], raw[16:]
    dec      = Cipher(algorithms.AES(aes_key), modes.CBC(iv)).decryptor()
    padded   = dec.update(ct) + dec.finalize()
    unpadder = sym_pad.PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode('utf-8')


# ── CryptoJS (auto-download once, served locally) ─────────────────────────────
_CRYPTOJS_CDN  = ("https://cdnjs.cloudflare.com/ajax/libs/"
                  "crypto-js/4.2.0/crypto-js.min.js")
_CRYPTOJS_FILE = STATIC_DIR / "crypto-js.min.js"


def _ensure_network_access(port: int) -> None:
    """Cross-platform, best-effort: open port in the OS firewall for LAN access.

    Runs in a background thread — never blocks uvicorn startup.

    Windows : writes a .bat file, runs it elevated via Windows ShellExecuteW
              (native UAC dialog, guaranteed to appear). One-time setup.
    macOS   : osascript admin dialog if the Application Firewall is on.
    Linux   : pkexec GUI → sudo -n → prints manual command as fallback.
    """
    import sys, subprocess, os, tempfile, threading

    # ── Windows ──────────────────────────────────────────────────────────────
    if sys.platform == "win32":
        import ctypes, time

        port_rule = f"JARVIS Dashboard Port {port}"
        prog_rule  = "JARVIS Dashboard Python"
        py_exe     = sys.executable

        def _netsh_rule_exists(name: str) -> bool:
            try:
                r = subprocess.run(
                    ["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],
                    capture_output=True, text=True, timeout=5,
                )
                return r.returncode == 0 and "No rules match" not in r.stdout
            except Exception:
                return False

        def _network_is_public() -> bool:
            try:
                r = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                     "(Get-NetConnectionProfile | "
                     "Where-Object {$_.NetworkCategory -eq 'Public'} | "
                     "Measure-Object).Count"],
                    capture_output=True, text=True, timeout=6,
                )
                return r.stdout.strip() not in ("", "0")
            except Exception:
                return False

        need_port    = not _netsh_rule_exists(port_rule)
        need_prog    = not _netsh_rule_exists(prog_rule)
        need_private = _network_is_public()

        if not need_port and not need_prog and not need_private:
            return  # already fully configured

        # Build a .bat file — netsh + powershell, runs fast when elevated
        bat_lines = ["@echo off"]
        if need_private:
            bat_lines.append(
                'powershell -NoProfile -NonInteractive -Command "'
                'Get-NetConnectionProfile | '
                "Where-Object {$_.NetworkCategory -eq 'Public'} | "
                'Set-NetConnectionProfile -NetworkCategory Private"'
            )
        if need_port:
            bat_lines.append(
                f'netsh advfirewall firewall add rule '
                f'name="{port_rule}" protocol=TCP dir=in '
                f'localport={port} action=allow'
            )
        if need_prog:
            bat_lines.append(
                f'netsh advfirewall firewall add rule '
                f'name="{prog_rule}" dir=in action=allow '
                f'program="{py_exe}" enable=yes'
            )

        bat_body = "\r\n".join(bat_lines) + "\r\n"
        fd, bat_path = tempfile.mkstemp(suffix=".bat", prefix="jarvis_fw_")
        try:
            os.write(fd, bat_body.encode("mbcs"))   # Windows cmd.exe expects ANSI
            os.close(fd)
        except Exception:
            try:
                os.close(fd)
            except Exception:
                pass
            return

        # ── Try running directly (succeeds when already admin) ────────────────
        try:
            r = subprocess.run(
                [bat_path], capture_output=True, timeout=8, shell=True
            )
            if r.returncode == 0:
                print(f"[Dashboard] Firewall configured for port {port}.")
                try:
                    os.unlink(bat_path)
                except Exception:
                    pass
                return
        except Exception:
            pass

        # ── ShellExecuteW: native UAC elevation (most reliable on Windows) ────
        # ShellExecuteW with verb "runas" always shows the UAC dialog regardless
        # of UAC level settings. Non-blocking — uvicorn is already running.
        print("[Dashboard] One-time network setup required.")
        print("[Dashboard] >>> A Windows security dialog will appear — click 'Yes' <<<")
        try:
            ret = ctypes.windll.shell32.ShellExecuteW(
                None,       # hwnd  (no parent window)
                "runas",    # verb  (request elevation)
                bat_path,   # file  (our .bat)
                None,       # params
                None,       # working dir
                0,          # SW_HIDE (run without a visible cmd window)
            )
            if int(ret) > 32:
                # ShellExecuteW returns immediately; bat finishes in ~1 second.
                # Sleep briefly so the rules are in place before the first retry.
                time.sleep(2)
                print(f"[Dashboard] Network setup complete — port {port} is open.")
                print("[Dashboard] Refresh your phone browser to connect.")
            else:
                print("[Dashboard] Setup was not allowed.")
                print("[Dashboard] Phone connections may fail until JARVIS is run as Administrator.")
        except Exception as e:
            print(f"[Dashboard] Firewall setup error: {e}")
        finally:
            # Cleanup after the bat has had time to run
            def _cleanup(path: str) -> None:
                time.sleep(5)
                try:
                    os.unlink(path)
                except Exception:
                    pass
            threading.Thread(target=_cleanup, args=(bat_path,), daemon=True).start()
        return

    # ── macOS ─────────────────────────────────────────────────────────────────
    if sys.platform == "darwin":
        fw_ctl = "/usr/libexec/ApplicationFirewall/socketfilterfw"
        try:
            r = subprocess.run(
                [fw_ctl, "--getglobalstate"], capture_output=True, text=True, timeout=5,
            )
            if "disabled" in r.stdout.lower():
                return  # firewall off — nothing to do

            py = sys.executable
            listed = subprocess.run(
                [fw_ctl, "--listapps"], capture_output=True, text=True, timeout=5,
            )
            if py in listed.stdout:
                return  # already allowed

            print("[Dashboard] One-time network setup — enter your password in the macOS dialog.")
            subprocess.run(
                ["osascript", "-e",
                 f'do shell script "{fw_ctl} --add {py} && {fw_ctl} --unblockapp {py}"'
                 f' with administrator privileges'],
                timeout=60,
            )
        except Exception:
            pass  # macOS firewall is off by default — silent failure is fine
        return

    # ── Linux ─────────────────────────────────────────────────────────────────
    def _privileged(cmd: list[str]) -> bool:
        for prefix in (["pkexec"], ["sudo", "-n"]):
            try:
                r = subprocess.run(prefix + cmd, capture_output=True, timeout=30)
                if r.returncode == 0:
                    return True
            except Exception:
                pass
        return False

    try:  # ufw
        r = subprocess.run(["ufw", "status"], capture_output=True, text=True, timeout=5)
        if "active" in r.stdout.lower():
            if _privileged(["ufw", "allow", f"{port}/tcp"]):
                print(f"[Dashboard] ufw: port {port} allowed.")
            else:
                print(f"[Dashboard] Run manually:  sudo ufw allow {port}/tcp")
            return
    except FileNotFoundError:
        pass

    try:  # firewalld
        r = subprocess.run(
            ["firewall-cmd", "--state"], capture_output=True, text=True, timeout=5,
        )
        if "running" in r.stdout.lower():
            ok = (_privileged(["firewall-cmd", "--add-port", f"{port}/tcp", "--permanent"])
                  and _privileged(["firewall-cmd", "--reload"]))
            if ok:
                print(f"[Dashboard] firewalld: port {port} allowed.")
            else:
                print(f"[Dashboard] Run manually:  sudo firewall-cmd --add-port={port}/tcp --permanent && sudo firewall-cmd --reload")
            return
    except FileNotFoundError:
        pass

    try:  # iptables (not persistent but works until reboot)
        r = subprocess.run(["iptables", "-L", "INPUT", "-n"], capture_output=True, timeout=5)
        if r.returncode == 0:
            if _privileged(["iptables", "-A", "INPUT", "-p", "tcp", "--dport", str(port), "-j", "ACCEPT"]):
                print(f"[Dashboard] iptables: port {port} opened.")
            else:
                print(f"[Dashboard] Run manually:  sudo iptables -A INPUT -p tcp --dport {port} -j ACCEPT")
    except FileNotFoundError:
        pass  # no iptables means firewall is probably off — nothing to do


def _ensure_crypto_js() -> None:
    if _CRYPTOJS_FILE.exists():
        return
    try:
        import urllib.request
        print("[Dashboard] Downloading CryptoJS (one-time setup)…")
        urllib.request.urlretrieve(_CRYPTOJS_CDN, str(_CRYPTOJS_FILE))
        print("[Dashboard] CryptoJS cached — will serve locally from now on.")
    except Exception as e:
        print(f"[Dashboard] CryptoJS download failed: {e}")
        print(f"[Dashboard] Encryption will fall back to CDN load on client.")


_ensure_crypto_js()


# ── helpers ───────────────────────────────────────────────────────────────────

def _port_free(port: int) -> bool:
    """True if nothing is listening on 0.0.0.0:port. SO_REUSEADDR matches what
    uvicorn sets, so a port only held by TIME_WAIT sockets still counts as free."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _pick_port(preferred: int, need_alias: bool) -> int | None:
    """First port from `preferred` upward that is free — together with port+1
    when the HTTPS alias is needed. Another program on 8000 (a dev server, a
    Docker container) used to make uvicorn call sys.exit() inside the event
    loop, which tore down the live voice session along with the dashboard."""
    for port in range(preferred, preferred + PORT_TRIES * 2, 2 if need_alias else 1):
        if _port_free(port) and (not need_alias or _port_free(port + 1)):
            return port
    return None


def _local_ip() -> str:
    """Return the best LAN-facing IPv4 address, no internet required."""
    # Method 1: route trick (fast, works when internet is available)
    for probe in ("8.8.8.8", "1.1.1.1", "192.168.1.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.5)
            s.connect((probe, 80))
            ip = s.getsockname()[0]
            s.close()
            if not ip.startswith("127."):
                return ip
        except Exception:
            pass

    # Method 2: hostname resolution (works offline on most systems)
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if not ip.startswith("127."):
            return ip
    except Exception:
        pass

    # Method 3: enumerate all interfaces (fully offline, no external deps)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
    except Exception:
        pass

    return "127.0.0.1"


CERTS_DIR = BASE_DIR / "config" / "certs"
CA_KEY    = CERTS_DIR / "jarvis-ca.key"   # never leaves this PC
CA_CRT    = CERTS_DIR / "jarvis-ca.crt"   # what the phone installs, once
TLS_KEY   = CERTS_DIR / "jarvis.key"
TLS_CRT   = CERTS_DIR / "jarvis.crt"

# The addresses a phone on the same network can reach this PC at. The local
# authority may only vouch for these: installed on a phone, it can never be
# used to impersonate a real website, even if its key leaked.
_LAN_NETS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")
_LEAF_DAYS  = 397    # under every platform's limit for a server certificate
_RENEW_DAYS = 30     # re-issued this long before it expires — silently, the
                     # phone trusts the authority, not this one certificate


def _write_private(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    try:
        import os as _os
        _os.chmod(path, 0o600)   # best effort — largely a no-op on Windows
    except Exception:
        pass


def _ensure_certs() -> bool:
    """
    Make sure config/certs holds a TLS pair the phone can trust, creating it
    the first time the dashboard runs.

    Two levels, like any HTTPS site:
      • a local certificate authority, made once per install (jarvis-ca.*).
        The phone installs its certificate one time; from then on the page is
        a real secure origin — no warning, the microphone works, and the
        browser lets the page be installed as an app (a self-signed
        certificate never allows that: Chrome refuses the service worker).
        It is name-constrained to private network addresses.
      • the server's own certificate (jarvis.*), signed by that authority for
        localhost and the PC's current LAN address. Re-issued by itself when
        the address changes or the end of its validity nears.

    Nothing of this ships in the repository: a private key every user
    downloads is no private key at all.

    Returns True when a usable pair exists afterwards; False leaves the caller
    on plain HTTP, which still works as a page but cannot be installed.
    """
    try:
        import datetime
        import ipaddress
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    except ImportError:
        print("[Dashboard] cryptography not installed — serving over plain HTTP.")
        print("[Dashboard] For HTTPS run:  pip install cryptography")
        return TLS_KEY.exists() and TLS_CRT.exists()

    now = datetime.datetime.now(datetime.timezone.utc)
    pem = serialization.Encoding.PEM

    def _key_bytes(k) -> bytes:
        return k.private_bytes(encoding=pem,
                               format=serialization.PrivateFormat.TraditionalOpenSSL,
                               encryption_algorithm=serialization.NoEncryption())

    try:
        CERTS_DIR.mkdir(parents=True, exist_ok=True)

        # ── the authority, once ──────────────────────────────────────────────
        ca_key = ca_crt = None
        if CA_KEY.exists() and CA_CRT.exists():
            try:
                ca_key = serialization.load_pem_private_key(CA_KEY.read_bytes(), None)
                ca_crt = x509.load_pem_x509_certificate(CA_CRT.read_bytes())
            except Exception:
                ca_key = ca_crt = None
        if ca_crt is None:
            ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            ca_name = x509.Name([
                x509.NameAttribute(NameOID.COMMON_NAME, "JARVIS Local CA"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "JARVIS"),
            ])
            ca_crt = (
                x509.CertificateBuilder()
                .subject_name(ca_name)
                .issuer_name(ca_name)
                .public_key(ca_key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=3650))
                .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                .add_extension(x509.KeyUsage(
                    digital_signature=True, key_cert_sign=True, crl_sign=True,
                    content_commitment=False, key_encipherment=False,
                    data_encipherment=False, key_agreement=False,
                    encipher_only=False, decipher_only=False), critical=True)
                .add_extension(x509.NameConstraints(
                    permitted_subtrees=[x509.DNSName("localhost")]
                    + [x509.IPAddress(ipaddress.IPv4Network(n)) for n in _LAN_NETS],
                    excluded_subtrees=None), critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
                               critical=False)
                .sign(ca_key, hashes.SHA256())
            )
            _write_private(CA_KEY, _key_bytes(ca_key))
            CA_CRT.write_bytes(ca_crt.public_bytes(pem))
            # A new authority makes every older server certificate worthless.
            TLS_CRT.unlink(missing_ok=True)
            print(f"[Dashboard] Created this PC's local certificate authority: {CA_CRT}")

        # ── the server certificate, whenever it no longer fits ──────────────
        lan = _local_ip()
        if _leaf_fits(ca_crt, lan, now):
            return True

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        alt = [x509.DNSName("localhost"),
               x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]
        if not lan.startswith("127."):
            alt.append(x509.IPAddress(ipaddress.IPv4Address(lan)))
        cert = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([
                x509.NameAttribute(NameOID.COMMON_NAME, "JARVIS Dashboard"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "JARVIS"),
            ]))
            .issuer_name(ca_crt.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=_LEAF_DAYS))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, key_encipherment=True, key_cert_sign=False,
                crl_sign=False, content_commitment=False, data_encipherment=False,
                key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                           critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
                           critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(
                ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256())
        )
        _write_private(TLS_KEY, _key_bytes(key))
        TLS_CRT.write_bytes(cert.public_bytes(pem))
        print(f"[Dashboard] Issued the server certificate for {lan} (valid {_LEAF_DAYS} days).")
        return True
    except Exception as e:
        print(f"[Dashboard] Certificate setup failed ({e}).")
        if TLS_KEY.exists() and TLS_CRT.exists():
            return True
        print("[Dashboard] Serving over plain HTTP.")
        return False


def _leaf_fits(ca_crt, lan: str, now) -> bool:
    """True if jarvis.crt was signed by `ca_crt`, covers `lan` and is not
    about to expire. A certificate from before the local authority existed
    (self-signed) does not fit and is replaced."""
    import datetime
    import ipaddress
    from cryptography import x509
    if not (TLS_KEY.exists() and TLS_CRT.exists()):
        return False
    try:
        leaf = x509.load_pem_x509_certificate(TLS_CRT.read_bytes())
        leaf.verify_directly_issued_by(ca_crt)
        if leaf.not_valid_after_utc - now < datetime.timedelta(days=_RENEW_DAYS):
            return False
        if lan.startswith("127."):
            return True
        ips = leaf.extensions.get_extension_for_class(
            x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress)
        return ipaddress.IPv4Address(lan) in ips
    except Exception:
        return False


def ca_fingerprint() -> str:
    """Short SHA-256 fingerprint of the local authority — shown on the PC and
    on the phone, so the certificate installed is the one this PC made."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes
        fp = x509.load_pem_x509_certificate(CA_CRT.read_bytes()).fingerprint(hashes.SHA256())
        return ":".join(f"{b:02X}" for b in fp[:6])
    except Exception:
        return ""


def _read(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


# ── Paired phones ─────────────────────────────────────────────────────────────
# An installed app is opened again after the PC restarted JARVIS; it has to
# get back in on its own, so the phones paired by QR code outlive the process.
# Only a hash of each phone's token is written: the file alone cannot be used
# to connect. A phone not seen for DEVICE_TTL is forgotten; Remote Control →
# FORGET PHONES on the PC forgets them all.
DEVICES_FILE = BASE_DIR / "config" / "remote_devices.json"
DEVICE_TTL   = 30 * 86400


def _device_id(dev_tok: str) -> str:
    return hashlib.sha256(dev_tok.encode("utf-8")).hexdigest()


def _load_devices() -> dict[str, dict]:
    try:
        import json as _json
        data = _json.loads(DEVICES_FILE.read_text(encoding="utf-8"))
        now = time.time()
        return {k: v for k, v in data.items()
                if isinstance(v, dict) and v.get("session_key")
                and now - float(v.get("last_seen", 0)) < DEVICE_TTL}
    except Exception:
        return {}


def _save_devices(devices: dict[str, dict]) -> None:
    try:
        import json as _json
        tmp = DEVICES_FILE.with_suffix(".tmp")
        _write_private(tmp, _json.dumps(devices, indent=2).encode("utf-8"))
        tmp.replace(DEVICES_FILE)
    except Exception as e:
        print(f"[Dashboard] Could not save paired phones: {e}")


# ── DashboardServer ───────────────────────────────────────────────────────────

class DashboardServer:

    def __init__(self):
        self._ip                          = _local_ip()
        self._port                        = PORT   # actual port, set by serve()
        self._tokens: set[str]            = set()
        self._token_keys: dict[str, str]  = {}   # auth_token → session_key
        self._aes_cache:  dict[str, bytes]= {}   # session_key → AES bytes
        self._clients: set[WebSocket]     = set()
        self._history: list[dict]         = []
        self._command_queue               = asyncio.Queue()
        self._wake_callback               = None
        self._connect_callback            = None
        self._pending_keys: dict[str, float] = {}
        # sha256(device_token) → {session_key, created, last_seen}; kept on disk
        self._device_sessions: dict[str, dict] = _load_devices()
        self._phone_audio_queue: asyncio.Queue    = asyncio.Queue(maxsize=200)
        self._uploads_dir                 = UPLOADS_DIR
        self._state                       = "sleeping"   # last status broadcast
        self._started                     = time.time()
        self._loop                        = None         # set by serve()
        self.app                          = self._build_app()

    # ── pages ─────────────────────────────────────────────────────────────

    def _page(self, name: str) -> "HTMLResponse":
        """A page of static/, filled in for this PC: theme, accent, name.
        Read on every request, so a colour changed in Customise shows on the
        phone at its next load, without restarting anything."""
        from dashboard import pwa
        pal = pwa.palette()
        who = pwa.assistant_name()
        html = (_read(name)
                .replace("__THEME__", pal["theme"])
                .replace("__BG__", pal["bg"])
                .replace("__ACCENT__", pwa.accent_css(pal))
                .replace("__NAME__", who)
                .replace("__NAME_1__", who[:1])       # the wordmark: first letter lit
                .replace("__NAME_REST__", who[1:])
                .replace("__IP__", self._ip)
                .replace("__PORT__", str(self._port)))
        # Never kept by the browser: the app must come from the running PC.
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    # ── paired phones (called from the Qt thread too) ─────────────────────

    def device_count(self) -> int:
        return len(self._device_sessions)

    def revoke_devices(self) -> int:
        """Forget every paired phone. The sessions open right now end too —
        a lost phone is out at once — and the next launch asks for a key."""
        count = len(self._device_sessions)
        self._device_sessions = {}
        _save_devices({})
        self._tokens = set()
        self._token_keys = {}
        loop = self._loop
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(self._close_clients(), loop)
        return count

    async def _close_clients(self) -> None:
        for ws in list(self._clients):
            try:
                await ws.close(code=4001)
            except Exception:
                pass
        self._clients.clear()

    def _pair_device(self, dev_tok: str, session_key: str) -> None:
        now = time.time()
        self._device_sessions[_device_id(dev_tok)] = {
            "session_key": session_key, "created": now, "last_seen": now}
        _save_devices(self._device_sessions)

    # ── one-time key management ───────────────────────────────────────────

    def new_key(self, expiry_secs: int = 600) -> str:
        now = time.time()
        self._pending_keys = {k: v for k, v in self._pending_keys.items() if v > now}
        key = ''.join(secrets.choice(_KEY_CHARS) for _ in range(6))
        self._pending_keys[key] = now + expiry_secs
        return key

    @staticmethod
    def _ssl_enabled() -> bool:
        return TLS_KEY.exists() and TLS_CRT.exists()

    def get_url(self) -> str:
        proto = "https" if self._ssl_enabled() else "http"
        return f"{proto}://{self._ip}:{self._port}"

    def get_manual_url(self) -> str:
        """URL for manual browser entry. When HTTPS active, points to alias port (also HTTPS)."""
        if self._ssl_enabled():
            return f"{self._ip}:{self._port + 1}"
        return f"{self._ip}:{self._port}"

    def _aes_key(self, session_key: str) -> bytes:
        if session_key not in self._aes_cache:
            self._aes_cache[session_key] = _derive_key(session_key)
        return self._aes_cache[session_key]

    def _decrypt(self, token: str, enc_b64: str) -> str | None:
        sk = self._token_keys.get(token)
        if not sk:
            return None
        try:
            return _decrypt_cbc(self._aes_key(sk), enc_b64)
        except Exception:
            return None

    # ── callbacks ────────────────────────────────────────────────────────

    def set_wake_callback(self, fn) -> None:
        self._wake_callback = fn

    def set_connect_callback(self, fn) -> None:
        self._connect_callback = fn

    # ── broadcast ────────────────────────────────────────────────────────

    async def broadcast(self, msg: dict) -> None:
        # Every message gets a time: a phone that reconnects is sent the
        # history again and uses (type, time, text) to skip what it has shown.
        msg.setdefault("ts", time.time())
        if msg.get("type") == "status":
            self._state = msg.get("state", self._state)
        self._history.append(msg)
        if len(self._history) > 300:
            self._history = self._history[-300:]
        dead: set[WebSocket] = set()
        for ws in list(self._clients):
            try:
                await ws.send_json(msg)
            except Exception:
                dead.add(ws)
        self._clients -= dead

    # ── FastAPI app ───────────────────────────────────────────────────────

    def _build_app(self) -> "FastAPI":
        app = FastAPI(docs_url=None, redoc_url=None)

        def _auth(req: Request) -> bool:
            tok = req.headers.get("authorization", "").removeprefix("Bearer ").strip()
            return bool(tok) and tok in self._tokens

        # serve CryptoJS from local cache, fallback to CDN redirect
        @app.get("/static/crypto.js")
        async def serve_crypto():
            if _CRYPTOJS_FILE.exists():
                return FileResponse(str(_CRYPTOJS_FILE),
                                    media_type="application/javascript")
            from fastapi.responses import RedirectResponse
            return RedirectResponse(_CRYPTOJS_CDN)

        # The interface's two typefaces (config/fonts, OFL — see credits.json),
        # served from this machine so the phone shows the same letters as the
        # desktop window and no request leaves for a font CDN. Only the .ttf
        # files of that one folder, nothing above it.
        _font_dir = (BASE_DIR / "config" / "fonts").resolve()

        @app.get("/static/fonts/{name}")
        async def serve_font(name: str):
            path = (_font_dir / name).resolve()
            if path.suffix != ".ttf" or path.parent != _font_dir or not path.is_file():
                return JSONResponse({"error": "not found"}, status_code=404)
            return FileResponse(str(path), media_type="font/ttf",
                                headers={"Cache-Control": "public, max-age=604800"})

        # The look shared by every page (palette, type, cards, buttons).
        @app.get("/static/hud.css")
        async def serve_css():
            return FileResponse(str(STATIC_DIR / "hud.css"), media_type="text/css",
                                headers={"Cache-Control": "no-cache"})

        # ── Installable app (PWA) ─────────────────────────────────────────────

        @app.get("/manifest.webmanifest")
        async def manifest():
            from dashboard import pwa
            return JSONResponse(pwa.manifest(), media_type="application/manifest+json",
                                headers={"Cache-Control": "no-cache"})

        @app.get("/sw.js")
        async def service_worker():
            # At the root, so its scope is the whole app. no-cache: the phone
            # checks for a new version every time the app opens.
            return FileResponse(str(STATIC_DIR / "sw.js"),
                                media_type="application/javascript",
                                headers={"Cache-Control": "no-cache"})

        @app.get("/icons/{name}.png")
        async def icon(name: str):
            from dashboard import pwa
            png = pwa.icon_png(name)
            if png is None:
                return JSONResponse({"error": "not found"}, status_code=404)
            return Response(png, media_type="image/png",
                            headers={"Cache-Control": "no-cache"})

        @app.get("/offline", response_class=HTMLResponse)
        async def offline_page():
            # Kept by the service worker and shown when the PC does not answer.
            return self._page("offline.html")

        @app.get("/jarvis-ca.crt")
        async def ca_certificate():
            # The local authority's certificate — public by nature, it holds no
            # secret. Installed once on the phone, it makes this origin trusted.
            if not CA_CRT.exists():
                return JSONResponse({"error": "HTTPS is off on this PC"}, status_code=404)
            return FileResponse(str(CA_CRT), media_type="application/x-x509-ca-cert",
                                filename="jarvis-ca.crt")

        @app.get("/api/ping")
        async def ping():
            # Is JARVIS running on the PC? Asked by the "PC offline" screen.
            return JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})

        @app.get("/api/status")
        async def status(req: Request):
            if not _auth(req):
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            out = {"state": self._state, "uptime": int(time.time() - self._started),
                   "https": self._ssl_enabled(), "ca": ca_fingerprint()}
            try:
                import psutil
                out["cpu"] = round(psutil.cpu_percent(interval=None))
                out["ram"] = round(psutil.virtual_memory().percent)
            except Exception:
                pass
            return JSONResponse(out, headers={"Cache-Control": "no-store"})

        @app.get("/login", response_class=HTMLResponse)
        async def login_page():
            return self._page("login.html")

        @app.get("/", response_class=HTMLResponse)
        async def index():
            # Auth is handled client-side via sessionStorage bearer token.
            # Server-side header auth can't work here because browser navigations
            # don't send custom headers (location.href doesn't carry Authorization).
            return self._page("app.html")

        @app.post("/login")
        async def login(req: Request):
            body    = await req.json()
            entered = str(body.get("pin", "")).strip().upper()
            now     = time.time()
            if entered in self._pending_keys and self._pending_keys[entered] > now:
                del self._pending_keys[entered]          # one-time use
                tok = secrets.token_urlsafe(32)
                self._tokens.add(tok)
                self._token_keys[tok] = entered
                self._aes_key(entered)                   # pre-derive & cache
                # A key typed by hand pairs the phone too: on an iPhone the
                # installed app does not share Safari's storage, so this is
                # how it gets paired — and reconnects by itself afterwards.
                dev_tok = secrets.token_urlsafe(32)
                self._pair_device(dev_tok, entered)
                if self._connect_callback:
                    self._connect_callback()
                asyncio.create_task(self.broadcast(
                    {"type": "sys", "text": "Remote connection established."}
                ))
                # Bearer token in response body — no cookies needed (works on any browser/HTTP)
                return JSONResponse({"ok": True, "token": tok, "device_token": dev_tok})
            return JSONResponse({"ok": False, "error": "Invalid or expired key"},
                                status_code=401)

        @app.get("/auto-login")
        async def auto_login(key: str = ""):
            """QR code target — validates one-time key, creates session, redirects phone."""
            now = time.time()
            if not key or key not in self._pending_keys or self._pending_keys[key] <= now:
                from fastapi.responses import RedirectResponse
                return RedirectResponse("/login?e=expired", status_code=303)

            del self._pending_keys[key]
            tok     = secrets.token_urlsafe(32)
            dev_tok = secrets.token_urlsafe(32)
            self._tokens.add(tok)
            self._token_keys[tok] = key
            self._aes_key(key)
            self._pair_device(dev_tok, key)

            if self._connect_callback:
                self._connect_callback()
            asyncio.create_task(self.broadcast(
                {"type": "sys", "text": "Remote connection established via QR code."}
            ))

            # The tokens are only url-safe characters, so they sit in the
            # script as they are. The page itself is a dark screen for 0.3 s.
            from dashboard import pwa
            bg = pwa.palette()["bg"]
            return HTMLResponse(f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width">
<meta name="theme-color" content="{bg}"><title>JARVIS</title></head>
<body style="background:{bg};margin:0">
<script>
  sessionStorage.setItem('jarvis_token','{tok}');
  sessionStorage.setItem('jarvis_key','{key}');
  localStorage.setItem('jarvis_device_token','{dev_tok}');
  location.replace('/');
</script>
</body></html>""", headers={"Cache-Control": "no-store"})

        @app.post("/api/device-login")
        async def device_login_ep(req: Request):
            """Return a fresh auth token for a previously paired device token."""
            try:
                body = await req.json()
            except Exception:
                return JSONResponse({"ok": False}, status_code=400)
            dev_tok = (body.get("device_token") or "").strip()
            dev = self._device_sessions.get(_device_id(dev_tok)) if dev_tok else None
            if not dev:
                return JSONResponse({"ok": False}, status_code=401)
            session_key = dev["session_key"]
            dev["last_seen"] = time.time()
            _save_devices(self._device_sessions)
            tok = secrets.token_urlsafe(32)
            self._tokens.add(tok)
            self._token_keys[tok] = session_key
            self._aes_key(session_key)
            if self._connect_callback:
                self._connect_callback()
            asyncio.create_task(self.broadcast(
                {"type": "sys", "text": "Known device reconnected automatically."}
            ))
            return JSONResponse({"ok": True, "token": tok, "key": session_key})

        @app.post("/api/forget-device")
        async def forget_device(req: Request):
            """The phone unpairs itself (menu → Forget this phone)."""
            if not _auth(req):
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            try:
                dev_tok = ((await req.json()).get("device_token") or "").strip()
            except Exception:
                dev_tok = ""
            if dev_tok and self._device_sessions.pop(_device_id(dev_tok), None):
                _save_devices(self._device_sessions)
            return JSONResponse({"ok": True})

        @app.post("/api/revoke-devices")
        async def revoke_devices(req: Request):
            """Invalidate all persistent device tokens (admin action)."""
            if not _auth(req):
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            return JSONResponse({"ok": True, "revoked": self.revoke_devices()})

        @app.post("/api/command")
        async def command(req: Request):
            if not _auth(req):
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            body  = await req.json()
            token = req.headers.get("authorization", "").removeprefix("Bearer ").strip()
            enc   = body.get("enc", "")
            if enc:
                text = self._decrypt(token, enc)
                if text is None:
                    return JSONResponse({"error": "Decryption failed"}, status_code=400)
            else:
                text = (body.get("text") or "").strip()
            if text:
                # The JOURNAL page (#50) lists what the phone asked; the tools
                # the model then runs are journaled by main.py, source "phone".
                journal.record("phone", "command", {"text": text}, "queued")
                await self._command_queue.put(text)
                if self._wake_callback:
                    self._wake_callback()
            return JSONResponse({"ok": True})

        @app.post("/api/wake")
        async def wake_ep(req: Request):
            if not _auth(req):
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            if self._wake_callback:
                self._wake_callback()
            return JSONResponse({"ok": True})

        # ── Phone mic real-time audio → Gemini Live ──────────────────────────

        @app.websocket("/ws/phone-audio")
        async def phone_audio_ws(websocket: WebSocket, token: str = ""):
            tok = token.strip()
            if not tok or tok not in self._tokens:
                await websocket.close(code=4001)
                return
            await websocket.accept()
            asyncio.create_task(self.broadcast(
                {"type": "sys", "text": "Phone microphone live."}
            ))
            try:
                while True:
                    data = await websocket.receive_bytes()
                    try:
                        self._phone_audio_queue.put_nowait(
                            {"data": data, "mime_type": "audio/pcm"}
                        )
                    except asyncio.QueueFull:
                        pass  # drop frame rather than block
            except WebSocketDisconnect:
                pass
            finally:
                asyncio.create_task(self.broadcast(
                    {"type": "sys", "text": "Phone microphone stopped."}
                ))

        # ── File sharing ──────────────────────────────────────────────────────

        def _safe_filename(raw: str) -> str:
            name = Path(raw).name                          # strip path components
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(". ")
            return name or "upload"

        if _UPLOAD_OK:
            @app.post("/api/upload")
            async def upload_file(req: Request, file: UploadFile = FastAPIFile(...)):
                if not _auth(req):
                    return JSONResponse({"error": "Unauthorized"}, status_code=401)

                safe = _safe_filename(file.filename or "upload")
                dest = self._uploads_dir / safe
                stem, suffix = Path(safe).stem, Path(safe).suffix
                counter = 1
                while dest.exists():
                    dest = self._uploads_dir / f"{stem}_{counter}{suffix}"
                    counter += 1

                size = 0
                max_bytes = MAX_UPLOAD_MB * 1024 * 1024
                try:
                    with open(dest, "wb") as fout:
                        while True:
                            chunk = await file.read(65536)
                            if not chunk:
                                break
                            size += len(chunk)
                            if size > max_bytes:
                                fout.close()
                                dest.unlink(missing_ok=True)
                                return JSONResponse(
                                    {"error": f"File too large (max {MAX_UPLOAD_MB} MB)"},
                                    status_code=413,
                                )
                            fout.write(chunk)
                except Exception as exc:
                    try:
                        dest.unlink(missing_ok=True)
                    except Exception:
                        pass
                    return JSONResponse({"error": str(exc)}, status_code=500)

                asyncio.create_task(self.broadcast({
                    "type": "file_received",
                    "name": dest.name,
                    "size": size,
                    "saved_to": str(self._uploads_dir),
                }))
                return JSONResponse({"ok": True, "name": dest.name, "size": size})
        else:
            @app.post("/api/upload")
            async def upload_unavailable(req: Request):
                return JSONResponse(
                    {"error": "File uploads require: pip install python-multipart"},
                    status_code=503,
                )

        @app.get("/api/files")
        async def list_files(req: Request):
            if not _auth(req):
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            files = []
            try:
                for f in sorted(
                    (p for p in self._uploads_dir.iterdir() if p.is_file()),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                ):
                    files.append({"name": f.name, "size": f.stat().st_size})
            except Exception:
                pass
            return JSONResponse({"files": files})

        @app.get("/uploads/{filename}")
        async def download_file(filename: str, token: str = ""):
            # Auth via query param — browser <a download> can't send custom headers
            tok = token.strip()
            if not tok or tok not in self._tokens:
                return JSONResponse({"error": "Unauthorized"}, status_code=401)
            safe = re.sub(r'[/\\]', '', filename)
            path = self._uploads_dir / safe
            if not path.exists() or not path.is_file():
                return JSONResponse({"error": "Not found"}, status_code=404)
            return FileResponse(str(path), filename=safe)

        @app.websocket("/ws")
        async def ws_ep(websocket: WebSocket, token: str = ""):
            tok = token.strip()
            if not tok or tok not in self._tokens:
                await websocket.close(code=4001)
                return
            await websocket.accept()
            self._clients.add(websocket)
            for entry in self._history[-50:]:
                try:
                    await websocket.send_json(entry)
                except Exception:
                    break
            try:
                while True:
                    data = await websocket.receive_json()
                    if data.get("type") == "command":
                        enc = data.get("enc", "")
                        t   = self._decrypt(tok, enc) if enc else (data.get("text") or "").strip()
                        if t:
                            await self._command_queue.put(t)
                            if self._wake_callback:
                                self._wake_callback()
            except WebSocketDisconnect:
                pass
            finally:
                self._clients.discard(websocket)

        return app

    # ── serve ─────────────────────────────────────────────────────────────

    @staticmethod
    async def _run_uvicorn(cfg: "uvicorn.Config", label: str) -> None:
        """uvicorn answers a failed bind with sys.exit(). Inside a task that
        SystemExit escapes the event loop and cancels everything else running
        on it — the Gemini session included — so it is contained here."""
        try:
            await uvicorn.Server(cfg).serve()
        except (SystemExit, OSError) as e:
            print(f"[Dashboard] ⚠️ {label} on port {cfg.port} could not start ({e!r}) — "
                  f"remote control disabled, JARVIS keeps running.")

    async def _serve_alias(self) -> None:
        """Second HTTPS server on port+1 sharing the same app and in-memory state.
        Chrome HTTPS-upgrades any bare IP:PORT the user types, so this port also needs TLS.
        User types IP:8001 → Chrome tries https → self-signed cert warning → accept once → done."""
        ssl_key, ssl_cert = TLS_KEY, TLS_CRT
        port = self._port + 1
        asyncio.get_event_loop().run_in_executor(None, _ensure_network_access, port)
        cfg = uvicorn.Config(
            self.app, host="0.0.0.0", port=port, log_level="warning", lifespan="off",
            ssl_keyfile=str(ssl_key), ssl_certfile=str(ssl_cert),
        )
        print(f"[Dashboard] Manual entry:  {self._ip}:{port}  (type in browser, accept cert once)")
        await self._run_uvicorn(cfg, "Manual-entry alias")

    async def serve(self) -> None:
        if not _DEPS_OK:
            print("[Dashboard] fastapi/uvicorn not installed — dashboard disabled.")
            print("[Dashboard] Run:  pip install fastapi 'uvicorn[standard]' cryptography")
            return
        self._loop = asyncio.get_running_loop()

        # The local authority and the server certificate: made on the first
        # run, re-issued when the PC's address changes (no key in the repo).
        _ensure_certs()

        use_ssl  = self._ssl_enabled()
        ssl_key, ssl_cert = TLS_KEY, TLS_CRT

        port = _pick_port(PORT, need_alias=use_ssl)
        if port is None:
            print(f"[Dashboard] ⚠️ No free port between {PORT} and "
                  f"{PORT + PORT_TRIES * 2} — remote control disabled.")
            return
        if port != PORT:
            print(f"[Dashboard] Port {PORT} is already used by another program — using {port}.")
        self._port = port

        # Firewall setup runs in a thread — uvicorn starts immediately,
        # no waiting for UAC dialogs or subprocess timeouts.
        asyncio.get_event_loop().run_in_executor(None, _ensure_network_access, port)

        if use_ssl:
            asyncio.create_task(self._serve_alias())

        cfg = uvicorn.Config(
            self.app, host="0.0.0.0", port=port, log_level="warning",
            # The app has no startup/shutdown handlers. With lifespan on, a
            # failed bind also dumped a CancelledError traceback from it.
            lifespan="off",
            **({"ssl_keyfile": str(ssl_key), "ssl_certfile": str(ssl_cert)} if use_ssl else {}),
        )

        proto = "https" if use_ssl else "http"
        print(f"[Dashboard] {proto}://{self._ip}:{port}")
        print("[Dashboard] Press 'Remote Control' in JARVIS UI to get the QR code.")
        await self._run_uvicorn(cfg, "Dashboard")
