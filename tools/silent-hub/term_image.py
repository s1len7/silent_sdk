# silent-log-exception: CLI stdout output is the interface, not a log record
# 터미널 이미지 프로토콜(Kitty/iTerm2/Sixel/하프블록) 감지와 미리보기 렌더러.
# 표준 라이브러리만으로 동작하며, Pillow가 있으면 리사이즈·PNG 변환·하프블록 렌더에 쓴다.
# 프로토콜 감지 정본은 detect_protocol(), 직렬화 정본은 render_image() 한 곳이다.
import argparse
import base64
import io
import os
import struct
import sys

try:
    from PIL import Image
    HAS_PILLOW = True
except ImportError:  # Pillow는 선택 의존성이다
    Image = None
    HAS_PILLOW = False

PROTOCOLS = ("kitty", "iterm2", "sixel", "halfblock")
AUTO_PROTOCOL = "auto"
DEFAULT_MAX_COLS = 60
DEFAULT_MAX_ROWS = 24
KITTY_CHUNK_BYTES = 4096
KITTY_IMAGE_FORMAT_PNG = 100
# 터미널 한 칸은 가로 1 대비 세로 2인 픽셀 비율로 다룬다.
CELL_PX_HEIGHT = 2
HALFBLOCK_UPPER = "▀"

ITERM2_TERM_PROGRAMS = ("iTerm.app", "WezTerm", "vscode", "Tabby")
SIXEL_TERM_NAMES = ("sixel", "foot", "mlterm")

PILLOW_REQUIRED_MESSAGE = (
    "Pillow is required to render images with the halfblock protocol. "
    "Install it with: pip install Pillow"
)
PILLOW_KITTY_CONVERT_MESSAGE = (
    "Pillow is required to convert this image for the kitty protocol "
    "(PNG images can be sent without Pillow). Install it with: pip install Pillow"
)

# JPEG SOF(Start Of Frame) 마커: 크기(높이·너비)가 들어 있는 구간이다.
_JPEG_SOF_MARKERS = (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF)


def detect_protocol(env=None, is_tty=None):
    """환경 변수로 터미널 이미지 프로토콜을 자동 감지한다.

    반환값은 "kitty" | "iterm2" | "sixel" | "halfblock" 중 하나다.
    is_tty는 호출부 호환용으로 받으며, TTY 여부와 상관없이 폴백은 하프블록이다.
    """
    env = os.environ if env is None else env
    _ = is_tty  # 하프블록은 TTY·비TTY 모두 동작하므로 분기에 쓰지 않는다
    term = str(env.get("TERM", "") or "").lower()
    term_program = str(env.get("TERM_PROGRAM", "") or "").strip()

    if (env.get("KITTY_WINDOW_ID") or env.get("GHOSTTY_RESOURCES_DIR")
            or "kitty" in term or "ghostty" in term):
        return "kitty"
    if env.get("ITERM_SESSION_ID") or term_program in ITERM2_TERM_PROGRAMS:
        return "iterm2"
    if env.get("WT_SESSION") or any(name in term for name in SIXEL_TERM_NAMES):
        return "sixel"
    return "halfblock"


def _validate_limits(max_cols, max_rows):
    cols = int(max_cols)
    rows = int(max_rows)
    if cols < 1 or rows < 1:
        raise ValueError("max_cols and max_rows must be >= 1")
    return cols, rows


def _fit_cells(width, height, max_cols, max_rows):
    """픽셀 크기를 칸(max_cols x max_rows) 안에 비율을 지켜 맞춘다."""
    if width <= 0 or height <= 0:
        return 1, 1
    box_height = max_rows * CELL_PX_HEIGHT
    scale = min(max_cols / float(width), box_height / float(height))
    cols = max(1, min(max_cols, int(round(width * scale))))
    rows = max(1, min(max_rows, int(round(height * scale / float(CELL_PX_HEIGHT)))))
    return cols, rows


def _probe_image_size(data):
    """Pillow 없이 PNG·JPEG 헤더에서 (width, height)를 읽는다. 모르면 None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return int(width), int(height)
    if data[:2] == b"\xff\xd8":
        pos = 2
        size = len(data)
        while pos + 4 <= size:
            if data[pos] != 0xFF:
                pos += 1
                continue
            marker = data[pos + 1]
            if marker == 0xFF:
                pos += 1
                continue
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD9:
                pos += 2
                continue
            seg_len = struct.unpack(">H", data[pos + 2:pos + 4])[0]
            if marker in _JPEG_SOF_MARKERS and pos + 9 <= size:
                height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
                return int(width), int(height)
            if seg_len < 2:
                break
            pos += 2 + seg_len
    return None


def _is_png(data):
    return data[:8] == b"\x89PNG\r\n\x1a\n"


def _load_resized_rgba(path, max_cols, max_rows):
    """Pillow로 이미지를 읽어 (cols x rows*2) 픽셀 RGBA로 비율 유지 리사이즈한다."""
    with Image.open(path) as src:
        rgba = src.convert("RGBA")
        cols, rows = _fit_cells(rgba.width, rgba.height, max_cols, max_rows)
        resized = rgba.resize((cols, rows * CELL_PX_HEIGHT), Image.LANCZOS)
        return resized, cols, rows


def _encode_png(image):
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _render_kitty(path, max_cols, max_rows):
    if HAS_PILLOW:
        resized, cols, rows = _load_resized_rgba(path, max_cols, max_rows)
        data = _encode_png(resized)
    else:
        with open(path, "rb") as fh:
            data = fh.read()
        if not _is_png(data):
            return PILLOW_KITTY_CONVERT_MESSAGE
        probed = _probe_image_size(data)
        if probed is None:
            return PILLOW_KITTY_CONVERT_MESSAGE
        cols, rows = _fit_cells(probed[0], probed[1], max_cols, max_rows)

    encoded = base64.b64encode(data).decode("ascii")
    chunks = [encoded[i:i + KITTY_CHUNK_BYTES]
              for i in range(0, len(encoded), KITTY_CHUNK_BYTES)] or [""]
    parts = []
    for index, chunk in enumerate(chunks):
        more = 1 if index < len(chunks) - 1 else 0
        if index == 0:
            header = "f=%d,a=T,c=%d,r=%d,m=%d" % (
                KITTY_IMAGE_FORMAT_PNG, cols, rows, more)
        else:
            header = "m=%d" % more
        parts.append("\x1b_G%s;%s\x1b\\" % (header, chunk))
    return "".join(parts)


def _render_iterm2(path, max_cols, max_rows):
    if HAS_PILLOW:
        resized, cols, rows = _load_resized_rgba(path, max_cols, max_rows)
        data = _encode_png(resized)
    else:
        with open(path, "rb") as fh:
            data = fh.read()
        probed = _probe_image_size(data)
        if probed is None:
            raise ValueError("cannot determine image dimensions without Pillow: %s" % path)
        cols, rows = _fit_cells(probed[0], probed[1], max_cols, max_rows)
    encoded = base64.b64encode(data).decode("ascii")
    return "\x1b]1337;File=inline=1;width=%d;height=%d:%s\x07" % (cols, rows, encoded)


def _render_halfblock(path, max_cols, max_rows):
    if not HAS_PILLOW:
        return PILLOW_REQUIRED_MESSAGE
    with Image.open(path) as src:
        rgba = src.convert("RGBA")
        # 반투명 픽셀은 검은 배경과 합성한다.
        background = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
        flat = Image.alpha_composite(background, rgba)
        cols, rows = _fit_cells(flat.width, flat.height, max_cols, max_rows)
        rgb = flat.resize((cols, rows * CELL_PX_HEIGHT), Image.LANCZOS).convert("RGB")
        pixels = rgb.load()
        lines = []
        for row in range(rows):
            y = row * CELL_PX_HEIGHT
            parts = []
            for x in range(cols):
                top = pixels[x, y]
                bottom = pixels[x, y + 1]
                parts.append(
                    "\x1b[38;2;%d;%d;%d;48;2;%d;%d;%dm%s" % (
                        top[0], top[1], top[2],
                        bottom[0], bottom[1], bottom[2],
                        HALFBLOCK_UPPER))
            parts.append("\x1b[0m")
            lines.append("".join(parts))
        return "\n".join(lines)


def render_image(path, protocol=None, max_cols=DEFAULT_MAX_COLS, max_rows=DEFAULT_MAX_ROWS):
    """이미지 파일(PNG/JPEG)을 선택한 프로토콜의 터미널 출력 문자열로 직렬화한다.

    protocol이 None/"auto"면 detect_protocol() 결과를 쓴다.
    sixel은 이 실험에서 별도 인코더 없이 halfblock 트루컬러로 폴백한다.
    """
    if protocol in (None, "", AUTO_PROTOCOL):
        protocol = detect_protocol()
    protocol = str(protocol).lower()
    if protocol not in PROTOCOLS:
        raise ValueError("unsupported protocol: %r (expected one of: %s)"
                         % (protocol, ", ".join(PROTOCOLS)))
    max_cols, max_rows = _validate_limits(max_cols, max_rows)
    path = os.fspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError("image not found: %s" % path)

    if protocol == "kitty":
        return _render_kitty(path, max_cols, max_rows)
    if protocol == "iterm2":
        return _render_iterm2(path, max_cols, max_rows)
    # halfblock과, 오캄의 면도날로 별도 인코더 없이 폴백하는 sixel이 같은 경로를 쓴다.
    # (이 환경에서 화면 검증이 불가능한 Sixel 인코더 대신 어디서나 같은 결과가 나오는
    # 하프블록 트루컬러 출력을 쓴다.)
    return _render_halfblock(path, max_cols, max_rows)


def write_rendered(text, stream=None):
    """렌더 결과를 UTF-8로 출력하고, 끝에 줄바꿈이 없으면 붙인다."""
    stream = sys.stdout if stream is None else stream
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass
    stream.write(text)
    if not text.endswith("\n"):
        stream.write("\n")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Detect and render terminal image previews (kitty, iterm2, sixel, halfblock)")
    parser.add_argument("path", nargs="?", help="Image file to render (PNG/JPEG)")
    parser.add_argument(
        "--protocol", default=AUTO_PROTOCOL,
        choices=(AUTO_PROTOCOL,) + PROTOCOLS,
        help="Rendering protocol (default: auto)")
    parser.add_argument(
        "--cols", type=int, default=DEFAULT_MAX_COLS,
        help="Maximum width in terminal cells (default: %d)" % DEFAULT_MAX_COLS)
    parser.add_argument(
        "--rows", type=int, default=DEFAULT_MAX_ROWS,
        help="Maximum height in terminal cells (default: %d)" % DEFAULT_MAX_ROWS)
    parser.add_argument(
        "--detect", action="store_true",
        help="Print the auto-detected protocol and exit")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.detect:
        print(detect_protocol())
        return 0
    if not args.path:
        print("error: image path is required (or use --detect)", file=sys.stderr)
        return 2
    try:
        output = render_image(
            args.path, protocol=args.protocol, max_cols=args.cols, max_rows=args.rows)
    except FileNotFoundError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    write_rendered(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
