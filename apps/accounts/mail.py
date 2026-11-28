"""Transactional account mail, including HTTPS delivery from a Gmail mailbox."""
import base64
import logging

import requests
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.mail.backends.base import BaseEmailBackend
from django.template.loader import render_to_string
from django.urls import reverse

logger = logging.getLogger(__name__)


class GmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        if not email_messages:
            return 0
        delivered = 0
        try:
            token = requests.post('https://oauth2.googleapis.com/token', data={
                'grant_type': 'refresh_token', 'refresh_token': settings.GMAIL_REFRESH_TOKEN,
                'client_id': settings.GMAIL_CLIENT_ID, 'client_secret': settings.GMAIL_CLIENT_SECRET,
            }, timeout=4)
            token.raise_for_status()
            headers = {'Authorization': 'Bearer ' + token.json()['access_token']}
            for message in email_messages:
                if not message.recipients():
                    continue
                mime = message.message()
                if message.bcc:
                    mime['Bcc'] = ', '.join(message.bcc)
                raw = base64.urlsafe_b64encode(mime.as_bytes(linesep='\r\n')).decode('ascii')
                result = requests.post('https://gmail.googleapis.com/gmail/v1/users/me/messages/send',
                                       headers=headers, json={'raw': raw}, timeout=4)
                result.raise_for_status()
                delivered += 1
        except (requests.RequestException, ValueError, KeyError):
            if not self.fail_silently:
                raise
        return delivered


def send_login_welcome(user):
    if not user.email or not settings.WELCOME_EMAIL_ENABLED:
        return
    context = {
        'name': user.full_name.strip() or 'there',
        'account_url': settings.PUBLIC_SITE_URL + reverse('accounts:redirect_after_login'),
        'support_email': settings.SITE_CONTACT['email'],
    }
    email = EmailMultiAlternatives('Welcome to Tuition Connect', render_to_string('accounts/email/welcome.txt', context),
                                   settings.DEFAULT_FROM_EMAIL, [user.email], reply_to=[context['support_email']])
    email.attach_alternative(render_to_string('accounts/email/welcome.html', context), 'text/html')
    try:
        email.send()
    except (requests.RequestException, OSError, ValueError, KeyError):
        # Delivery problems should never interrupt a successful sign-in.
        logger.warning('Welcome email delivery failed for account %s.', user.pk)
