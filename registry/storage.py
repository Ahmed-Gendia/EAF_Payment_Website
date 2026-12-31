import io, os, subprocess
from django.core.exceptions import ValidationError
from .models import *
from .registration import tr


def store(upload, pdf=False):
    if upload.size > int(os.getenv("MAX_BYTES", 5000000)):
        raise ValidationError(tr("يتجاوز الملف الحجم المسموح.", "File too large."))
    data = upload.read()
    try:
        if data.startswith(b"%PDF-") and upload.name.lower().endswith(".pdf"):
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data), strict=True)
            if (
                reader.is_encrypted
                or not 0 < len(reader.pages) <= 20
                or any(
                    k in data
                    for k in [
                        b"/JS",
                        b"/JavaScript",
                        b"/Launch",
                        b"/EmbeddedFile",
                        b"/OpenAction",
                    ]
                )
            ):
                raise ValueError
            kind = "pdf"
        elif not pdf and upload.name.lower().endswith((".jpg", ".jpeg", ".png")):
            from PIL import Image

            im = Image.open(io.BytesIO(data),formats=("JPEG","PNG"))
            if im.format not in ["JPEG", "PNG"] or im.width * im.height > 12000000:
                raise ValueError
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG")
            data = buf.getvalue()
            kind = "jpeg"
        else:
            raise ValueError
        if settings.STAGE or os.getenv("SCANNER"):
            subprocess.run(
                [os.environ["SCANNER"], "--no-summary", "-"],
                input=data,
                timeout=20,
                check=True,
                capture_output=True,
            )
    except Exception:
        raise ValidationError(
            tr(
                "تعذر فحص الملف. اختر ملفًا صالحًا.",
                "File rejected. Choose a valid file.",
            )
        )
    return Blob.objects.create(kind=kind, payload=cipher().encrypt(data))
