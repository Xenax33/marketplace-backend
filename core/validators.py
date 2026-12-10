from rest_framework.exceptions import ValidationError

MAX_IMAGE_SIZE_MB = 5
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}


def validate_image(file):
    if file.size > MAX_IMAGE_SIZE_MB * 1024 * 1024:
        raise ValidationError(
            f'Image must be {MAX_IMAGE_SIZE_MB} MB or smaller.'
        )
    if file.image.format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError('Upload a JPEG, PNG or WebP image.')
