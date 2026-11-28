"""
Account Utilities
==================
OTP generation, verification, and SMS sending helpers.
"""

import secrets
import requests
import logging
from django.core.cache import cache
from django.conf import settings

logger = logging.getLogger(__name__)


def generate_otp(length=6):
    """Generate a random numeric OTP."""
    return ''.join([str(secrets.randbelow(10)) for _ in range(length)])


def store_otp(phone_number, otp):
    """Store OTP in cache with expiry."""
    cache_key = f'otp_{phone_number}'
    expiry = getattr(settings, 'OTP_EXPIRY_SECONDS', 300)
    cache.set(cache_key, otp, timeout=expiry)



def verify_otp(phone_number, otp):
    """Verify OTP against cached value."""
    cache_key = f'otp_{phone_number}'
    cached_otp = cache.get(cache_key)

    if cached_otp is None:

        return False

    tries = f'otp_tries_{phone_number}'
    cache.add(tries, 0, timeout=settings.OTP_EXPIRY_SECONDS)
    if cache.incr(tries) > 5:
        cache.delete(cache_key)
        return False
    if secrets.compare_digest(str(cached_otp), str(otp)):
        cache.delete(tries)
        cache.delete(cache_key)  # One-time use

        return True

    return False


def send_otp_sms(phone_number, otp, purpose='sign-in'):
    """Deliver the sign-in code through the configured sender."""
    if settings.DEBUG and not settings.SMS_ENABLED:
        logger.info("Development %s code: %s", purpose, otp)
        return True

    if not settings.SMS_ENABLED:
        return False
    try:
        response = requests.post(
            f'https://api.twilio.com/2010-04-01/Accounts/{settings.SMS_PROVIDER_SID}/Messages.json',
            auth=(settings.SMS_PROVIDER_SID, settings.SMS_PROVIDER_AUTH_TOKEN),
            data={'From': settings.SMS_PROVIDER_PHONE, 'To': phone_number,
                  'Body': f'Your Tuition Connect {purpose} code is {otp}.'}, timeout=6)
        return response.status_code == 201
    except requests.RequestException:
        return False


def send_otp(phone_number):
    """Generate, store, and send OTP to a phone number."""
    if not cache.add(f'otp_cooldown_{phone_number}', True, timeout=60):
        return False
    otp = generate_otp()
    if not send_otp_sms(phone_number, otp):
        return False
    store_otp(phone_number, otp)
    cache.delete(f'otp_tries_{phone_number}')
    return True
