import hashlib
import os

from flask import current_app


CHUNK_SIZE = 1024 * 1024


def storage_abs(rel_path):
    return os.path.join(current_app.config["STORAGE_DIR"], rel_path)


def sha256_of_file(path):
    if not os.path.isfile(path):
        return None
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()
