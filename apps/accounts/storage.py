from django.conf import settings
from django.utils.encoding import filepath_to_uri
from storages.backends.s3 import S3Storage


class PrivatePhotoStorage(S3Storage):
    """Send visitors through the profile visibility check before signing a download."""

    def url(self, name):
        return settings.MEDIA_URL.rstrip('/') + '/' + filepath_to_uri(name)

    def signed_url(self, name):
        return super().url(name, expire=120)
