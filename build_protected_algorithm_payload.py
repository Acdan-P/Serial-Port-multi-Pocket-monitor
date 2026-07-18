import base64
import hashlib
import marshal
import os
import secrets
import zlib
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "algorithm_engine.py"
TARGET = ROOT / "algorithm_payload.py"
AAD = "PocketMon.v43.algorithm.payload"


def build_payload():
    source_bytes = SOURCE.read_bytes()
    code = compile(source_bytes, str(SOURCE), "exec")
    marshaled = marshal.dumps(code)
    compressed = zlib.compress(marshaled, level=9)

    seed = secrets.token_bytes(32)
    key_parts = [
        base64.b64encode(seed[:10]).decode("ascii"),
        base64.b64encode(seed[10:21]).decode("ascii"),
        base64.b64encode(seed[21:]).decode("ascii"),
    ]
    digest = hashlib.sha256()
    for part in key_parts:
        digest.update(part.encode("ascii"))
    key = digest.digest()

    nonce = secrets.token_bytes(12)
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, compressed, AAD.encode("utf-8"))

    content = "\n".join([
        "# Auto-generated. Do not edit.",
        f"AAD = {AAD!r}",
        f"KEY_PARTS = {key_parts!r}",
        f"NONCE_B64 = {base64.b64encode(nonce).decode('ascii')!r}",
        f"PAYLOAD_B64 = {base64.b64encode(ciphertext).decode('ascii')!r}",
        "",
    ])
    TARGET.write_text(content, encoding="utf-8")
    print(f"Protected payload written to {TARGET}")


if __name__ == "__main__":
    build_payload()
