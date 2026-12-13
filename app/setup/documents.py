from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
ALLOWED_TYPES = (".pdf", ".txt")


class DocumentError(ValueError):
    """The upload can't be used. The message is shown to the recruiter."""


def read_document(filename: str, data: bytes) -> str:
    name = filename.lower()
    if not name.endswith(ALLOWED_TYPES):
        raise DocumentError(f"{filename}: only PDF or TXT files are accepted.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise DocumentError(f"{filename}: the file is larger than 2 MB.")

    if name.endswith(".pdf"):
        text = _pdf_text(filename, data)
    else:
        text = data.decode("utf-8", errors="replace")

    text = text.strip()
    if not text:
        # usually a scanned PDF: it's just pictures of text
        raise DocumentError(f"{filename}: no text found. Paste the text instead.")
    return text


def _pdf_text(filename: str, data: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except PdfReadError:
        raise DocumentError(f"{filename}: this PDF can't be read.")
