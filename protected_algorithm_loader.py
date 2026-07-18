import base64
import hashlib
import importlib
import marshal
import types
import zlib

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_MODULE_CACHE = None


def _materialize_key(key_parts):
    digest = hashlib.sha256()
    for part in key_parts:
        digest.update(part.encode("ascii"))
    return digest.digest()


def load_protected_algorithm_module():
    global _MODULE_CACHE
    if _MODULE_CACHE is not None:
        return _MODULE_CACHE

    payload = importlib.import_module("algorithm_payload")
    key = _materialize_key(payload.KEY_PARTS)
    aesgcm = AESGCM(key)
    nonce = base64.b64decode(payload.NONCE_B64)
    ciphertext = base64.b64decode(payload.PAYLOAD_B64)
    compressed = aesgcm.decrypt(nonce, ciphertext, payload.AAD.encode("utf-8"))
    code_bytes = zlib.decompress(compressed)
    code = marshal.loads(code_bytes)

    module = types.ModuleType("algorithm_engine_protected")
    module.__dict__["__name__"] = "algorithm_engine_protected"
    module.__dict__["__file__"] = "<protected>"
    exec(code, module.__dict__)
    _MODULE_CACHE = module
    return module


def get_algorithm_exports():
    module = load_protected_algorithm_module()
    return module.AlgorithmEngine, module.AlgorithmResult
