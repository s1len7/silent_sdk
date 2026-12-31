#!/usr/bin/env python3
"""셋업 로그 묶음 복호화 도구. NAS에서만 실행한다.

사용법: decrypt-log.py <파일.enc> <출력 폴더> [개인키 경로]

형식 (.agents/architecture/setup-log-reporting.md):
- silent-log-v3 (옛 이름 SILENTSDK-LOG-3도 읽는다): 머리글, RSA-OAEP(SHA-256)로 감싼 AES 키, IV,
  AES-256-CBC 암호문, HMAC-SHA256 태그를 base64 한 줄씩.
  MAC 키는 SHA256(aesKey || 'silent-sdk-log-mac-v3')이고 태그는
  ASCII 머리글 + IV + 암호문을 덮는다. 태그가 맞지 않으면 복호화하지 않는다.
- 구형 SILENTSDK-LOG-1/2는 태그가 없어 무결성 검사를 건너뛴다고 경고한다.

압축 해제 방어: 파일 개수 상한 100개, 해제 총량 상한 25MB,
절대경로와 .. 경로 구성요소 차단. 검사를 통과한 파일만 쓴다.
"""
import base64
import hashlib
import hmac
import io
import sys
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

# NAS 단독 배포본에는 tools/silent-log가 없을 수 있어, 없으면 stderr 출력으로 계속한다.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "silent-log"))
try:
    import silent_log  # noqa: E402
    silent_log.configure(module="decrypt-log", file="")
except ImportError:
    silent_log = None


def log(level: str, msg: str) -> None:
    """경고·오류를 silent-log 콘솔 형식으로 남긴다. 라이브러리가 없으면 stderr로 출력한다."""
    if silent_log is not None:
        silent_log.log(level, msg)
    else:
        prefix = "warning: " if level == "warn" else ""
        print(prefix + msg, file=sys.stderr)


MAX_FILES = 100
MAX_TOTAL_BYTES = 25 * 1024 * 1024
DEFAULT_KEY = Path(__file__).resolve().parent / "log-private.pem"


def decrypt(payload: bytes, key_path: Path) -> bytes:
    lines = payload.decode("ascii").strip().splitlines()
    header = lines[0]
    if header not in ("SILENTSDK-LOG-1", "SILENTSDK-LOG-2",
                   "SILENTSDK-LOG-3", "silent-log-v3"):
        raise ValueError(f"unknown header: {header}")
    if header in ("SILENTSDK-LOG-3", "silent-log-v3") and len(lines) != 5:
        raise ValueError("v3 payload must have 5 lines")
    if header not in ("SILENTSDK-LOG-3", "silent-log-v3") and len(lines) != 4:
        raise ValueError("legacy payload must have 4 lines")
    wrapped = base64.b64decode(lines[1], validate=True)
    iv = base64.b64decode(lines[2], validate=True)
    cipher = base64.b64decode(lines[3], validate=True)
    private_key = serialization.load_pem_private_key(
        key_path.read_bytes(), password=None)
    aes_key = private_key.decrypt(
        wrapped,
        padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                     algorithm=hashes.SHA256(), label=None))
    if header in ("SILENTSDK-LOG-3", "silent-log-v3"):
        tag = base64.b64decode(lines[4], validate=True)
        mac_key = hashlib.sha256(aes_key + b"silent-sdk-log-mac-v3").digest()
        expected = hmac.new(
            mac_key, header.encode("ascii") + iv + cipher,
            hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            raise ValueError("MAC verification failed: bundle tampered or corrupt")
    else:
        log("warn", "legacy payload without MAC, integrity not verified")
    decryptor = Cipher(algorithms.AES(aes_key), modes.CBC(iv)).decryptor()
    plain = decryptor.update(cipher) + decryptor.finalize()
    pad = plain[-1]
    if pad < 1 or pad > 16 or plain[-pad:] != bytes([pad]) * pad:
        raise ValueError("bad PKCS7 padding")
    return plain[:-pad]


def extract_safely(zip_bytes: bytes, out_dir: Path) -> list:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_FILES:
            raise ValueError(f"too many files: {len(infos)} > {MAX_FILES}")
        total = sum(i.file_size for i in infos)
        if total > MAX_TOTAL_BYTES:
            raise ValueError(
                f"uncompressed total {total} exceeds {MAX_TOTAL_BYTES}")
        names = []
        for info in infos:
            name = info.filename.replace("\\", "/")
            posix = PurePosixPath(name)
            windows = PureWindowsPath(info.filename)
            if (posix.is_absolute() or windows.is_absolute()
                    or windows.drive or ".." in posix.parts):
                raise ValueError(f"unsafe path in bundle: {info.filename}")
            target = (out_dir / posix).resolve()
            if out_dir.resolve() not in target.parents:
                raise ValueError(f"path escapes output dir: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            # 선언 크기와 실제 읽은 크기를 함께 검사해 zip bomb를 막는다.
            data = zf.read(info)
            if len(data) != info.file_size:
                raise ValueError(f"size mismatch: {info.filename}")
            target.write_bytes(data)
            names.append(name)
        return names


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    enc_path = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    key_path = Path(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_KEY
    out_dir.mkdir(parents=True, exist_ok=True)
    plain = decrypt(enc_path.read_bytes(), key_path)
    for name in extract_safely(plain, out_dir):
        print(name)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        log("error", f"decrypt failed: {exc}")
        sys.exit(1)
