import cloudinary.uploader

from products.models import ProductImage


def upload_product_image(file):
    field = ProductImage._meta.get_field('image')
    return cloudinary.uploader.upload_resource(
        file,
        type=field.type,
        resource_type=field.resource_type,
        **field.options,
    )
