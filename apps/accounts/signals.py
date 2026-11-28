"""
Account Signals
================
Auto-create role-specific profiles when a new user is created.
"""

from django.db.models.signals import post_save
from django.contrib.auth.signals import user_logged_in
from django.db import transaction
from django.dispatch import receiver
from .mail import send_login_welcome
from .models import User, TutorProfile, ParentProfile


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """Create the corresponding profile when a new user registers."""
    if created:
        if instance.role == User.Role.TUTOR:
            TutorProfile.objects.get_or_create(user=instance)
        elif instance.role == User.Role.PARENT:
            ParentProfile.objects.get_or_create(user=instance)


@receiver(user_logged_in, dispatch_uid='accounts.welcome_on_login')
def welcome_on_login(sender, user, **kwargs):
    transaction.on_commit(lambda: send_login_welcome(user), robust=True)
