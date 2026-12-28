from pathlib import Path

from django.conf import settings
from PIL import Image


def save_optimized_image(uploaded, folder, filename, size, mode="cover"):
    destination = Path(settings.MEDIA_ROOT) / folder
    destination.mkdir(parents=True, exist_ok=True)
    image = Image.open(uploaded)
    image.load()
    if mode == "contain":
        image.thumbnail(size, Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", size, (255, 255, 255, 0))
        image = image.convert("RGBA")
        canvas.alpha_composite(image, ((size[0] - image.width) // 2, (size[1] - image.height) // 2))
        image = canvas
    else:
        image = image.convert("RGB")
        image.thumbnail(size, Image.Resampling.LANCZOS)
    path = destination / filename
    image.save(path, format="PNG" if filename.lower().endswith(".png") else "JPEG", quality=88, optimize=True)
    return f"/uploads/{folder}/{filename}"
