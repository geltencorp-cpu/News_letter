"""사진 읽기, 크기 줄이기, JPEG로 바꾸기."""
import io
import os

from PIL import Image, ImageOps


class ImageError(Exception):
    pass


Image.MAX_IMAGE_PIXELS = 60_000_000


def _is_url(src):
    return src.startswith("http://") or src.startswith("https://")


def read_source(src, base_dir, fetch):
    if _is_url(src):
        try:
            return fetch(src)
        except Exception as e:
            raise ImageError(f"사진을 내려받지 못했습니다: {src} ({e})")
    path = os.path.realpath(src if os.path.isabs(src) else os.path.join(base_dir, src))
    root = os.path.realpath(base_dir)
    if not (path == root or path.startswith(root + os.sep)):
        raise ImageError(f"호 파일 폴더 밖의 파일은 쓸 수 없습니다: {src}")
    if not os.path.isfile(path):
        raise ImageError(f"사진 파일이 없습니다: {src}")
    with open(path, "rb") as f:
        return f.read()


def load_image(src, base_dir, fetch, max_width=1280, ratio=None, quality=82):
    """src(경로 또는 http 주소)를 읽어 JPEG 바이트로 돌려준다. ratio는 가로/세로 비율(가운데 자르기)."""
    data = read_source(src, base_dir, fetch)
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
    except Exception as e:
        raise ImageError(f"사진을 열 수 없습니다(그림 파일이 아니거나 손상됨): {src} ({e})")
    w, h = im.size
    if ratio:
        if w / h > ratio:
            nw = int(round(h * ratio))
            im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = int(round(w / ratio))
            top = (h - nh) // 2
            im = im.crop((0, top, w, top + nh))
        w, h = im.size
    if w > max_width:
        nh = int(round(max_width / ratio)) if ratio else int(round(h * max_width / w))
        im = im.resize((max_width, nh), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()


def load_png(src, base_dir, fetch, max_width=380):
    """장식 그림: 실제 그림인지 확인하고 PNG로 다시 만든다(투명 배경 유지)."""
    data = read_source(src, base_dir, fetch)
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
    except Exception as e:
        raise ImageError(f"사진을 열 수 없습니다(그림 파일이 아니거나 손상됨): {src} ({e})")
    if im.size[0] > max_width:
        im = im.resize((max_width, int(round(im.size[1] * max_width / im.size[0]))), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def placeholder(width, height, color):
    out = io.BytesIO()
    Image.new("RGB", (width, height), color).save(out, "JPEG", quality=80)
    return out.getvalue()
