"""Build optional Review artwork from one source-matched library cache entry."""

import base64
import binascii
from io import BytesIO
import struct
import zlib


MAX_CACHED_BYTES = 2 << 20
_MAX_RASTER_BYTES = 1 << 20
MAX_CACHED_EDGE = 1024
MAX_JPEG_BYTES = 8 * 1024
MAX_JPEG_EDGE = 160
_DATA_HEADERS = {
    "data:image/jpeg;base64": "JPEG",
    "data:image/png;base64": "PNG",
    "data:image/webp;base64": "WEBP",
}
_PNG = b"\x89PNG\r\n\x1a\n"


def _png_without_metadata(data: bytes) -> bytes | None:
    """Validate the native poster's chunks and keep only pixel/palette data.

    Some 320x180 VideoPicker posters embed ~1.6 MiB of text. Check CRCs
    directly over the input, discarding ancillary text/profile chunks before
    Pillow could allocate or decompress their contents.
    """
    view = memoryview(data)
    result = bytearray(_PNG)
    seen = set()
    idat_closed = False
    offset = len(_PNG)
    # Cap the work for hostile collections of tiny or empty chunks.
    for _ in range(1024):
        if offset + 12 > len(data):
            return None
        size, kind = struct.unpack_from(">I4s", view, offset)
        end = offset + 8 + size
        if end + 4 > len(data) or not kind.isalpha():
            return None
        checksum, = struct.unpack_from(">I", view, end)
        if zlib.crc32(view[offset + 4:end]) != checksum:
            return None
        if not seen:
            if kind != b"IHDR" or size != 13:
                return None
            width, height = struct.unpack_from(">II", view, offset + 8)
            if not (0 < width <= MAX_CACHED_EDGE and 0 < height <= MAX_CACHED_EDGE):
                return None
            if len(data) > _MAX_RASTER_BYTES and (width, height) != (320, 180):
                return None
        if kind in {b"IHDR", b"PLTE", b"tRNS"} and (kind in seen or b"IDAT" in seen):
            return None
        if kind == b"IDAT" and idat_closed:
            return None
        if b"IDAT" in seen and kind != b"IDAT":
            idat_closed = True
        keep = kind in {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}
        if keep:
            if len(result) + size + 12 > _MAX_RASTER_BYTES:
                return None
            result.extend(view[offset:end + 4])
            seen.add(kind)
        elif kind[0] < ord("a") or kind in {b"acTL", b"fcTL", b"fdAT"}:
            return None
        offset = end + 4
        if kind == b"IEND":
            return bytes(result) if size == 0 and b"IDAT" in seen and offset == len(data) else None
    return None


def _webp_canvas_fits(data: bytes) -> bool:
    """Limit the canvas before libwebp constructs its animation decoder."""
    if len(data) < 30 or int.from_bytes(data[4:8], "little") + 8 != len(data):
        return False
    kind = data[12:16]
    if kind == b"VP8X":
        if data[20] & 2:  # Animation flag in the extended header.
            return False
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
    elif kind == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        width = int.from_bytes(data[26:28], "little") & 0x3fff
        height = int.from_bytes(data[28:30], "little") & 0x3fff
    elif kind == b"VP8L" and data[20] == 0x2f:
        bits = int.from_bytes(data[21:25], "little")
        width = (bits & 0x3fff) + 1
        height = ((bits >> 14) & 0x3fff) + 1
    else:
        return False
    return 0 < width <= MAX_CACHED_EDGE and 0 < height <= MAX_CACHED_EDGE


def review_thumbnail_jpeg(value: bytes | str) -> str | None:
    """Return plain JPEG Base64. The caller supplies only existing preview media.

    Call when building reference metadata for submission. A cache miss is
    represented by None. This function never resolves a filename or a URL.
    """
    expected = None
    if isinstance(value, str):
        if len(value) > 32 + 4 * ((MAX_CACHED_BYTES + 2) // 3):
            return None
        header, comma, encoded = value.partition(",")
        expected = _DATA_HEADERS.get(header)
        if not comma or not expected:
            return None
        try:
            value = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            return None
    if not isinstance(value, bytes) or not 0 < len(value) <= MAX_CACHED_BYTES:
        return None
    if value.startswith(_PNG):
        value = _png_without_metadata(value)
        if value is None:
            return None
    elif len(value) > _MAX_RASTER_BYTES:
        return None
    if value.startswith(b"RIFF") and value[8:12] == b"WEBP" and not _webp_canvas_fits(value):
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        formats = (expected,) if expected else tuple(_DATA_HEADERS.values())
        with Image.open(BytesIO(value), formats=formats) as source:
            if max(source.size) > MAX_CACHED_EDGE or getattr(source, "n_frames", 1) != 1:
                return None
            if source.format == "JPEG" and not value.endswith(b"\xff\xd9"):
                return None
        with Image.open(BytesIO(value), formats=formats) as source:
            source.thumbnail((MAX_JPEG_EDGE, MAX_JPEG_EDGE), Image.Resampling.LANCZOS)
            # Native PNG/WebP artwork can be transparent. Keep edge colours
            # visible on the dark Review background and strip source metadata.
            rgba = source.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, (31, 34, 40))
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            for edge, quality in ((160, 80), (160, 60), (160, 40), (128, 58), (96, 48)):
                if max(rgb.size) > edge:
                    rgb.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                output = BytesIO()
                rgb.save(output, format="JPEG", quality=quality, subsampling=2)
                data = output.getvalue()
                if len(data) <= MAX_JPEG_BYTES:
                    return base64.b64encode(data).decode("ascii")
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
        return None
    return None


def _clean_jfif_markers(data: bytes) -> bool:
    # Require one plain JFIF header, no embedded thumbnail, and an exact EOF.
    # Pillow's JPEG metadata is populated only up to the first scan. Inspect
    # all segments (including progressive JPEGs) for later APP or COM tags.
    if (data[:11] != b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"
            or data[18:20] != b"\x00\x00"):
        return False
    offset = 20
    in_scan = False
    while offset < len(data):
        if in_scan:
            offset = data.find(b"\xff", offset)
            if offset < 0:
                return False
        if data[offset] != 0xff:
            return False
        while offset < len(data) and data[offset] == 0xff:
            offset += 1
        if offset >= len(data):
            return False
        marker = data[offset]
        offset += 1
        if in_scan and (marker == 0 or 0xd0 <= marker <= 0xd7):
            continue
        if marker == 0xd9:
            return in_scan and offset == len(data)
        if marker not in {0xc0, 0xc1, 0xc2, 0xc4, 0xda, 0xdb, 0xdd}:
            return False
        length = int.from_bytes(data[offset:offset+2], "big")
        if length < 2 or offset + length > len(data):
            return False
        if marker in {0xc0, 0xc1, 0xc2}:
            height = int.from_bytes(data[offset+3:offset+5], "big")
            width = int.from_bytes(data[offset+5:offset+7], "big")
            if not (0 < width <= MAX_JPEG_EDGE and 0 < height <= MAX_JPEG_EDGE):
                return False
        in_scan = marker == 0xda
        offset += length
    return False


def valid_review_thumbnail_jpeg(value: str) -> bool:
    """Validate an already encoded wire value without changing its bytes."""
    if not isinstance(value, str) or not 0 < len(value) <= 4 * ((MAX_JPEG_BYTES+2)//3):
        return False
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        return False
    if (len(data) > MAX_JPEG_BYTES or base64.b64encode(data).decode("ascii") != value
            or not _clean_jfif_markers(data)):
        return False
    try:
        from PIL import Image
    except ImportError:
        return False
    try:
        with Image.open(BytesIO(data), formats=("JPEG",)) as image:
            image.load()
            return max(image.size) <= MAX_JPEG_EDGE
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
        return False
