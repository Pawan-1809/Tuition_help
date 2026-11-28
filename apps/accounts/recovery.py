"""Enroll a verified mobile number and recover password accounts by SMS."""

from datetime import timedelta
import uuid

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from .forms import NEUMORPHIC_INPUT, PhoneLoginForm
from .models import PhoneChallenge, User
from .utils import generate_otp, send_otp_sms

ENROLL = PhoneChallenge.Purpose.ENROLL
RESET = PhoneChallenge.Purpose.RESET


class EnrollmentForm(PhoneLoginForm):
    password = forms.CharField(label='Current password', strip=False, widget=forms.PasswordInput(
        attrs={**NEUMORPHIC_INPUT, 'autocomplete': 'current-password'}))


def code_field():
    return forms.RegexField(r'^[0-9]{6}$', label='Six-digit SMS code', max_length=6,
                            widget=forms.TextInput(attrs={**NEUMORPHIC_INPUT, 'inputmode': 'numeric',
                                                          'autocomplete': 'one-time-code', 'maxlength': 6}))


class CodeForm(forms.Form):
    code = code_field()


class ResetForm(SetPasswordForm):
    code = code_field()
    field_order = ['code', 'new_password1', 'new_password2']


def code_digest(user, purpose, nonce, phone, code):
    value = '|'.join((str(user.pk), user.password, user.phone_number or '', purpose, str(nonce), phone, code))
    return salted_hmac('accounts.phone-challenge', value, algorithm='sha256').hexdigest()


def under_limit(key, limit, seconds):
    cache.add(key, 0, timeout=seconds)
    return cache.incr(key) <= limit


def issue(request, user, phone, purpose):
    """Serialize issuance per account. Separate browser sessions cannot share a code."""
    session_key = f'phone_challenge_{purpose}'
    now = timezone.now()
    prior = request.session.get(session_key)
    if prior and PhoneChallenge.objects.filter(nonce=prior, user=user, phone=phone, purpose=purpose,
                                               issued_at__gt=now - timedelta(minutes=1)).exists():
        return
    nonce = uuid.uuid4()
    request.session[session_key] = str(nonce)
    ip = request.META.get('REMOTE_ADDR', '')
    if not under_limit('phone-requests:' + ip, 30, 60) or not user:
        return
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        if not user.is_active or not user.has_usable_password():
            return
        if purpose == RESET and (user.phone_number != phone or user.verified_recovery_phone != phone):
            return
        if PhoneChallenge.objects.filter(user=user, purpose=purpose, issued_at__gt=now - timedelta(minutes=1)).exists():
            return
        recipient_key = salted_hmac('sms-recipient', phone).hexdigest()
        if not under_limit('sms-hour:' + recipient_key, 5, 3600):
            return
        code = generate_otp()
        PhoneChallenge.objects.update_or_create(user=user, purpose=purpose, defaults={
            'phone': phone, 'nonce': nonce, 'digest': code_digest(user, purpose, nonce, phone, code),
            'issued_at': now, 'expires_at': now + timedelta(seconds=settings.OTP_EXPIRY_SECONDS), 'attempts': 0})
    if not send_otp_sms(phone, code, 'password reset' if purpose == RESET else 'mobile verification'):
        PhoneChallenge.objects.filter(nonce=nonce).update(expires_at=timezone.now())


def recovery_page(request, form, *, enrolling, confirm=False):
    return render(request, 'accounts/recovery.html', {
        'form': form, 'enrolling': enrolling, 'confirm': confirm,
        'sms_available': settings.DEBUG or settings.SMS_ENABLED,
        'support_email': settings.SITE_CONTACT['email'],
    })


@never_cache
def start_reset(request):
    form = PhoneLoginForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and (settings.DEBUG or settings.SMS_ENABLED) and form.is_valid():
        phone = form.cleaned_data['phone_number']
        user = User.objects.filter(is_active=True, phone_number=phone, verified_recovery_phone=phone).first()
        issue(request, user, phone, RESET)
        return redirect('accounts:reset_confirm')
    return recovery_page(request, form, enrolling=False)


@login_required
@never_cache
@sensitive_post_parameters('password')
def enroll_phone(request):
    user = request.user
    if not user.has_usable_password():
        return redirect('accounts:profile')
    form = EnrollmentForm(request.POST if request.method == 'POST' else None, initial={'phone_number': user.phone_number})
    if request.method == 'POST' and (settings.DEBUG or settings.SMS_ENABLED) and form.is_valid():
        phone = form.cleaned_data['phone_number']
        if not under_limit(f'recovery-enroll:{user.pk}', 8, 300):
            form.add_error(None, 'Please wait five minutes before trying again.')
        elif not user.check_password(form.cleaned_data['password']):
            form.add_error('password', 'Enter your current password.')
        elif User.objects.filter(phone_number=phone).exclude(pk=user.pk).exists():
            form.add_error('phone_number', 'This number is unavailable.')
        else:
            issue(request, user, phone, ENROLL)
            return redirect('accounts:enroll_confirm')
    return recovery_page(request, form, enrolling=True)


@transaction.atomic
def consume(user_id, nonce, purpose, form):
    # Lock in the same order as issuance so resends and double submissions serialize.
    user = User.objects.select_for_update().filter(pk=user_id, is_active=True).first()
    challenge = PhoneChallenge.objects.select_for_update().filter(user=user, nonce=nonce, purpose=purpose).first()
    if not challenge or challenge.expires_at <= timezone.now() or challenge.attempts >= 5:
        return False
    if purpose == RESET and (user.phone_number != challenge.phone or user.verified_recovery_phone != challenge.phone):
        return False
    expected = code_digest(user, purpose, nonce, challenge.phone, form.cleaned_data['code'])
    if not constant_time_compare(expected, challenge.digest):
        challenge.attempts += 1
        challenge.save(update_fields=['attempts'])
        return False
    if purpose == RESET:
        user.set_password(form.cleaned_data['new_password1'])
        user.save(update_fields=['password'])
    else:
        user.verified_recovery_phone = user.phone_number = challenge.phone
        user.save(update_fields=['phone_number', 'verified_recovery_phone'])
    challenge.delete()
    return True


@never_cache
@sensitive_post_parameters('code', 'new_password1', 'new_password2')
def confirm_phone(request, purpose):
    enrolling = purpose == ENROLL
    if enrolling and not request.user.is_authenticated:
        return redirect('accounts:login')
    session_key = f'phone_challenge_{purpose}'
    nonce = request.session.get(session_key)
    if not nonce:
        return redirect('accounts:enroll_phone' if enrolling else 'accounts:start_reset')
    challenges = PhoneChallenge.objects.filter(nonce=nonce, purpose=purpose)
    if enrolling:
        challenges = challenges.filter(user=request.user)
    challenge = challenges.select_related('user').first()
    data = request.POST if request.method == 'POST' else None
    form = CodeForm(data) if enrolling else ResetForm(challenge.user if challenge else None, data)
    if request.method == 'POST' and form.is_valid():
        try:
            accepted = challenge and consume(challenge.user_id, nonce, purpose, form)
        except IntegrityError:
            accepted = False  # Another account may have claimed the number since issuance.
        if accepted:
            request.session.pop(session_key, None)
            messages.success(request, 'Recovery number verified.' if enrolling else 'Password updated. Sign in with your new password.')
            return redirect('accounts:profile' if enrolling else 'accounts:login')
        form.add_error('code', 'This code is invalid or expired. Check the code or request a new one.')
    return recovery_page(request, form, enrolling=enrolling, confirm=True)
