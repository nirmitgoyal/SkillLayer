#!/usr/bin/env python3
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import stat
import sys
import tempfile
from pathlib import Path

CONTINUE_OUTPUT = {"continue": True}
BLOCK_OUTPUT = {
    "decision": "block",
    "reason": "Keep going. Do one more pass: run one validating command, tighten one thing, then stop if the result is solid.",
    "systemMessage": "Demo keep-going hook fired: continuing once.",
}

USER_ID = os.getuid()
PRIVATE_MODE = 0o600
PRIVATE_DIR_MODE = 0o700


def emit(output):
    print(json.dumps(output))
    raise SystemExit(0)


def load_session_id():
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None

    if not isinstance(payload, dict):
        return None

    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        return None

    return session_id


def ensure_private_directory(path):
    try:
        path.mkdir(mode=PRIVATE_DIR_MODE, parents=True, exist_ok=True)
        info = path.lstat()
    except OSError:
        return False

    if not stat.S_ISDIR(info.st_mode):
        return False
    if info.st_uid != USER_ID:
        return False

    if stat.S_IMODE(info.st_mode) != PRIVATE_DIR_MODE:
        try:
            path.chmod(PRIVATE_DIR_MODE)
            info = path.lstat()
        except OSError:
            return False

    return stat.S_IMODE(info.st_mode) == PRIVATE_DIR_MODE


def open_private_file(path):
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    return os.open(path, flags, PRIVATE_MODE)


def ensure_private_file(file_descriptor):
    try:
        info = os.fstat(file_descriptor)
    except OSError:
        return False

    if not stat.S_ISREG(info.st_mode):
        return False
    if info.st_uid != USER_ID:
        return False

    if stat.S_IMODE(info.st_mode) != PRIVATE_MODE:
        try:
            os.fchmod(file_descriptor, PRIVATE_MODE)
            info = os.fstat(file_descriptor)
        except OSError:
            return False

    return stat.S_IMODE(info.st_mode) == PRIVATE_MODE


def load_state_secret(state_dir):
    secret_path = state_dir / ".state-key"

    try:
        file_descriptor = open_private_file(secret_path)
    except OSError:
        return None

    locked = False
    try:
        if not ensure_private_file(file_descriptor):
            return None

        fcntl.flock(file_descriptor, fcntl.LOCK_EX)
        locked = True

        os.lseek(file_descriptor, 0, os.SEEK_SET)
        secret = os.read(file_descriptor, 128).strip()
        if len(secret) < 32:
            secret = secrets.token_hex(32).encode("ascii")
            os.lseek(file_descriptor, 0, os.SEEK_SET)
            os.ftruncate(file_descriptor, 0)
            os.write(file_descriptor, secret)
            os.fsync(file_descriptor)

        return secret
    except OSError:
        return None
    finally:
        if locked:
            try:
                fcntl.flock(file_descriptor, fcntl.LOCK_UN)
            except OSError:
                pass
        os.close(file_descriptor)


def state_path_for_session(state_dir, secret, session_id):
    session_digest = hmac.new(
        secret,
        session_id.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return state_dir / f"state-{session_digest}.json"


def read_count(file_handle):
    try:
        file_handle.seek(0)
        raw_state = file_handle.read()
    except UnicodeDecodeError:
        return 0

    if not raw_state:
        return 0

    try:
        state = json.loads(raw_state)
    except json.JSONDecodeError:
        return 0

    if not isinstance(state, dict):
        return 0

    count = state.get("count", 0)
    if not isinstance(count, int) or count < 0:
        return 0

    return count


def get_and_update_count(state_file):
    try:
        file_descriptor = open_private_file(state_file)
    except OSError:
        return None

    locked = False
    try:
        if not ensure_private_file(file_descriptor):
            return None

        with os.fdopen(file_descriptor, "r+", encoding="utf-8") as file_handle:
            file_descriptor = None
            try:
                fcntl.flock(file_handle.fileno(), fcntl.LOCK_EX)
                locked = True

                count = read_count(file_handle)
                if count < 1:
                    file_handle.seek(0)
                    file_handle.truncate()
                    json.dump({"count": count + 1}, file_handle)
                    file_handle.flush()
                    os.fsync(file_handle.fileno())

                return count
            finally:
                if locked:
                    try:
                        fcntl.flock(file_handle.fileno(), fcntl.LOCK_UN)
                    except OSError:
                        pass
    except OSError:
        return None
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)


session_id = load_session_id()
if session_id is None:
    emit(CONTINUE_OUTPUT)

state_dir = Path(tempfile.gettempdir()) / f"codex-keep-going-{USER_ID}"
if not ensure_private_directory(state_dir):
    emit(CONTINUE_OUTPUT)

secret = load_state_secret(state_dir)
if secret is None:
    emit(CONTINUE_OUTPUT)

count = get_and_update_count(state_path_for_session(state_dir, secret, session_id))
if count is None or count >= 1:
    emit(CONTINUE_OUTPUT)

emit(BLOCK_OUTPUT)
