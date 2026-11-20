from pathlib import Path
from uuid import uuid4

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


MAX_STUDENT_PHOTO_SIZE = 5 * 1024 * 1024
MAX_STUDENT_PHOTO_DIMENSION = 5000
ALLOWED_STUDENT_PHOTO_FORMATS = {
    "JPEG": {".jpg", ".jpeg"},
    "PNG": {".png"},
    "WEBP": {".webp"},
}
MAX_PROFILE_PHOTO_SIZE = 5 * 1024 * 1024
MAX_PROFILE_PHOTO_DIMENSION = 5000
ALLOWED_PROFILE_PHOTO_FORMATS = ALLOWED_STUDENT_PHOTO_FORMATS


def student_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".img"
    return f"students/{uuid4().hex}{extension}"


def staff_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".img"
    return f"staff/{uuid4().hex}{extension}"


def teacher_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".img"
    return f"teachers/{uuid4().hex}{extension}"


def user_photo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".img"
    return f"users/{uuid4().hex}{extension}"


def institution_logo_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".img"
    return f"institution/{uuid4().hex}{extension}"


def validate_student_photo(uploaded_file):
    if uploaded_file.size > MAX_STUDENT_PHOTO_SIZE:
        raise ValidationError("Choose an image smaller than 5 MB.")

    extension = Path(uploaded_file.name).suffix.lower()
    try:
        image = Image.open(uploaded_file)
        image_format = image.format
        width, height = image.size
        if width > MAX_STUDENT_PHOTO_DIMENSION or height > MAX_STUDENT_PHOTO_DIMENSION:
            raise ValidationError("Image dimensions must not exceed 5000 pixels.")
        if image_format not in ALLOWED_STUDENT_PHOTO_FORMATS:
            raise ValidationError("Upload a JPEG, PNG, or WebP image.")
        if extension not in ALLOWED_STUDENT_PHOTO_FORMATS[image_format]:
            raise ValidationError("The image file extension does not match its contents.")
        image.verify()
    except UnidentifiedImageError as exc:
        raise ValidationError("Upload a valid JPEG, PNG, or WebP image.") from exc
    except Image.DecompressionBombError as exc:
        raise ValidationError("The image is too large to process safely.") from exc
    except OSError as exc:
        raise ValidationError("Upload a valid JPEG, PNG, or WebP image.") from exc
    finally:
        uploaded_file.seek(0)


def validate_profile_photo(uploaded_file):
    if uploaded_file.size > MAX_PROFILE_PHOTO_SIZE:
        raise ValidationError("Choose an image smaller than 5 MB.")

    extension = Path(uploaded_file.name).suffix.lower()
    try:
        image = Image.open(uploaded_file)
        image_format = image.format
        width, height = image.size
        if width > MAX_PROFILE_PHOTO_DIMENSION or height > MAX_PROFILE_PHOTO_DIMENSION:
            raise ValidationError("Image dimensions must not exceed 5000 pixels.")
        if image_format not in ALLOWED_PROFILE_PHOTO_FORMATS:
            raise ValidationError("Upload a JPEG, PNG, or WebP image.")
        if extension not in ALLOWED_PROFILE_PHOTO_FORMATS[image_format]:
            raise ValidationError("The image file extension does not match its contents.")
        image.verify()
    except UnidentifiedImageError as exc:
        raise ValidationError("Upload a valid JPEG, PNG, or WebP image.") from exc
    except Image.DecompressionBombError as exc:
        raise ValidationError("The image is too large to process safely.") from exc
    except OSError as exc:
        raise ValidationError("Upload a valid JPEG, PNG, or WebP image.") from exc
    finally:
        uploaded_file.seek(0)
