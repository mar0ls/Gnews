"""Hy-MT3 translator: pinned llama.cpp and weights, kept inside the project folder.

Versions and checksums are the ones GoSpeechToText uses.
"""

import atexit
import hashlib
import os
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

import requests

DATA_DIR = Path(os.environ.get("GNEWS_DATA_DIR") or Path(__file__).resolve().parent / ".models")
LLAMA = "b12814"
RELEASES = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA}/llama-{LLAMA}-bin-"
RUNTIMES = {
    ("Darwin", "arm64"): ("macos-arm64.tar.gz", "14102b92ecea4d8216970d6d1422f9a74b33168b5a3dbe5746e05cb58e9702de"),
    ("Linux", "x86_64"): ("ubuntu-x64.tar.gz", "c1d9820582e612c48b7842b6f85c1fec44000d012eab98d8b7afcc391768432b"),
    ("Windows", "AMD64"): ("win-cpu-x64.zip", "96ad6aa09e6549694509748b279e77f009153015f40e9bd502b4564030bbc9af"),
}
WEIGHTS = "Hy-MT3-1.8B-Q4_K_M.gguf"
WEIGHTS_URL = (
    f"https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/02969629feae5b30a9c084179517a5de188f8862/{WEIGHTS}"
)
WEIGHTS_SHA256 = "bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942"
LANGUAGES = {
    "pl": "Polish",
    "en": "English",
    "de": "German",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "cs": "Czech",
    "sk": "Slovak",
    "uk": "Ukrainian",
    "ru": "Russian",
    "lt": "Lithuanian",
    "sv": "Swedish",
}


def download(url, path, sha256):
    """Fetch url to path unless it is already there; keep it only if the checksum matches."""
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    digest = hashlib.sha256()
    print(f"Downloading {path.name}...", file=sys.stderr)
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with open(part, "wb") as file:
            for chunk in response.iter_content(1 << 20):
                digest.update(chunk)
                file.write(chunk)
    if digest.hexdigest() != sha256:
        part.unlink()
        raise OSError(f"{path.name}: SHA-256 mismatch, file removed")
    part.replace(path)
    return path


def ensure():
    """Download whatever is missing; return (llama-server path, weights path)."""
    key = (platform.system(), platform.machine())
    if key not in RUNTIMES:
        raise OSError(f"No pinned llama.cpp build for {key[0]} {key[1]}")
    suffix, checksum = RUNTIMES[key]
    name = "llama-server.exe" if key[0] == "Windows" else "llama-server"
    folder = DATA_DIR / f"llama-{LLAMA}"
    server = next(folder.rglob(name), None)
    if server is None:
        archive = download(RELEASES + suffix, DATA_DIR / f"llama-{suffix}", checksum)
        # unpack aside and rename, so an interrupted run is not taken for a finished one
        part = folder.with_name(folder.name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        if suffix.endswith(".zip"):
            with zipfile.ZipFile(archive) as file:
                file.extractall(part)
        else:
            with tarfile.open(archive) as file:
                options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
                file.extractall(part, **options)
        shutil.rmtree(folder, ignore_errors=True)
        part.rename(folder)
        server = next(folder.rglob(name))
    return server, download(WEIGHTS_URL, DATA_DIR / WEIGHTS, WEIGHTS_SHA256)


_server = None  # (process, url, headers)


def _start():
    global _server
    if _server and _server[0].poll() is None:
        return _server
    server, weights = ensure()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_hex(16)  # other local users cannot use the server without it
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("LLAMA_")}
    env["LLAMA_API_KEY"] = key
    with open(DATA_DIR / "llama-server.log", "wb") as log:  # the child keeps its own handle
        process = subprocess.Popen(
            [
                str(server),
                "-m",
                str(weights),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--offline",
                "--jinja",
                "--reasoning",
                "off",
                "-c",
                "2048",
                "--parallel",
                "1",
            ],
            stdout=log,
            stderr=log,
            env=env,
        )
    atexit.register(process.terminate)
    url = f"http://127.0.0.1:{port}"
    for _ in range(240):
        if process.poll() is not None:
            break
        try:
            if requests.get(f"{url}/health", timeout=2).ok:
                _server = (process, url, {"Authorization": f"Bearer {key}"})
                return _server
        except requests.ConnectionError:
            pass
        time.sleep(0.5)
    process.terminate()
    raise OSError(f"The translator did not start, see {DATA_DIR / 'llama-server.log'}")


def translate(text, target):
    """Translate one short text into the target language (ISO code)."""
    language = LANGUAGES[target]  # KeyError for unsupported languages
    _, url, headers = _start()
    prompt = (
        f"Translate the following text into {language}. Note that you should only output "
        f"the translated result without any additional explanation:\n\n{text}"
    )
    response = requests.post(
        f"{url}/v1/chat/completions",
        headers=headers,
        timeout=300,
        json={"messages": [{"role": "user", "content": prompt}], "temperature": 0, "seed": 42, "max_tokens": 256},
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()
