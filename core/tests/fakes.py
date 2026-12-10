from cloudinary import CloudinaryResource

FAKE_PUBLIC_ID = 'test/uploaded-image'


def fake_cloudinary_resource():
    return CloudinaryResource(
        FAKE_PUBLIC_ID,
        version='1',
        format='png',
        type='upload',
        resource_type='image',
    )
