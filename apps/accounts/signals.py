"""
Account Signals
================
Auto-create role-specific profiles when a new user is created.
"""

from allauth.account.models import EmailAddress
from allauth.socialaccount.signals import social_account_added, social_account_updated
from django.db.models.signals import post_save
from django.contrib.auth.signals import user_logged_in
from django.db import transaction
from django.dispatch import receiver
from .mail import send_login_welcome
from .models import User, TutorProfile, ParentProfile


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Create the corresponding profile when a new user registers."""
    if created and not instance.needs_role_selection:
        if instance.role == User.Role.TUTOR:
            TutorProfile.objects.get_or_create(user=instance)
        elif instance.role == User.Role.PARENT:
            ParentProfile.objects.get_or_create(user=instance)


@receiver(user_logged_in, dispatch_uid='accounts.welcome_on_login')
def welcome_on_login(sender, user, **kwargs):
    transaction.on_commit(lambda: send_login_welcome(user), robust=True)

@receiver(social_account_added)
@receiver(social_account_updated)
def record_verified_google_email(sender, sociallogin, **kwargs):
    """Retain Google's verified address when connecting to a pre-existing local account."""
    user = sociallogin.user
    if sociallogin.account.provider != 'google' or not user.email or not user.is_active:
        return
    if any(item.verified and item.email.casefold() == user.email.casefold() for item in sociallogin.email_addresses):
        address, _ = EmailAddress.objects.get_or_create(user=user, email=user.email.lower())
        if address.set_verified() and not address.primary:
            address.set_as_primary(conditional=True)
