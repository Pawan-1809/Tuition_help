"""
Social Account Adapter
=======================
Customizes the allauth social login flow for Tuition Connect.
"""

import logging

from allauth.account.models import EmailAddress
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.contrib.auth import get_user_model
from django.shortcuts import redirect
from django.utils import timezone

User = get_user_model()
logger = logging.getLogger(__name__)


class TuitionSocialAccountAdapter(DefaultSocialAccountAdapter):
    """Custom social account adapter to handle Google OAuth signups."""

    def on_authentication_error(self, request, provider, error=None, exception=None, extra_context=None):
        logger.warning("OAuth sign-in failed provider=%s host=%s reason=%s", provider.id, request.get_host(),
                       type(exception).__name__ if exception else error)
        super().on_authentication_error(request, provider, error, exception, extra_context)

    def pre_social_login(self, request, sociallogin):
        user = sociallogin.user
        if (sociallogin.account.provider != 'google' or sociallogin.state.get('process') == 'connect'
                or sociallogin.account.pk or not user.pk or not user.is_active or not user.has_usable_password()):
            return
        verified = next((item.email for item in sociallogin.email_addresses if item.verified
                         and user.email and item.email.casefold() == user.email.casefold()), None)
        if not verified or EmailAddress.objects.filter(user=user, email__iexact=verified, verified=True).exists():
            return
        # Only keep the provider-verified identity in this browser's server-side session.
        request.session['pending_google_link'] = {
            'user_id': user.pk, 'email': verified, 'sub': sociallogin.account.uid,
            'expires': timezone.now().timestamp() + 600,
        }
        raise ImmediateHttpResponse(redirect('accounts:confirm_google_link'))

    def save_user(self, request, sociallogin, form=None):
        """Customize user creation from social login."""
        user = sociallogin.user
        user.needs_role_selection = True

        # Set auth provider
        user.auth_provider = User.AuthProvider.GOOGLE

        # Extract name from social data
        extra_data = sociallogin.account.extra_data
        if not user.full_name:
            user.full_name = extra_data.get('name', '')

        # Set avatar URL
        user.avatar_url = extra_data.get('picture', '')

        return super().save_user(request, sociallogin, form)
