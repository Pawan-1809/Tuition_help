"""
Account Views
==============
Authentication views for Google OAuth, Phone/OTP, registration,
and multi-step tutor onboarding.
"""

import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.cache import never_cache
from django.middleware.csrf import get_token
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.db import IntegrityError, transaction
from django.conf import settings

from .forms import (
    PhoneLoginForm, OTPVerifyForm, UserRegistrationForm, LoginForm, TutorContactForm,
    TeachingLocationForm, TeachingDetailsForm, TutorStep4Form, ProfilePhotoForm, ParentProfileForm,
)
from .models import TutorProfile, TutorPhotoData, ParentProfile
from .utils import send_otp, verify_otp

User = get_user_model()
logger = logging.getLogger(__name__)


@never_cache
def login_view(request):
    """Combined login page with Google OAuth and password options."""
    if request.user.is_authenticated:
        return redirect('accounts:redirect_after_login')
        
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            login_id = form.cleaned_data['login']
            password = form.cleaned_data['password']
            user = authenticate(request, username=login_id, password=password)
            
            if user is not None:
                login(request, user)
                messages.success(request, f'Welcome back, {user.full_name}!')
                destination = request.GET.get('next', '')
                if destination and url_has_allowed_host_and_scheme(destination, {request.get_host()}, require_https=request.is_secure()):
                    return redirect(destination)
                return redirect('accounts:redirect_after_login')
            else:
                messages.error(request, 'Invalid email or password.')
    else:
        form = LoginForm()
        
    return render(request, 'accounts/login.html', {'form': form, 'phone_login_enabled': settings.DEBUG or settings.SMS_ENABLED,
                                                          'google_login_enabled': settings.GOOGLE_LOGIN_ENABLED})


@never_cache
@require_GET
def sign_in_token(request):
    return JsonResponse({'token': get_token(request)})


@never_cache
def csrf_failure(request, reason=''):
    return render(request, 'accounts/form_expired.html', status=403)


@never_cache
def register_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:redirect_after_login')
    form = UserRegistrationForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        user = form.save(commit=False)
        user.needs_role_selection = True
        try:
            with transaction.atomic():
                user.save()
        except IntegrityError:
            form.add_error('email', 'An account with this email already exists.')
        else:
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            return redirect('accounts:onboarding', step=1)
    return render(request, 'accounts/register.html', {'user_form': form, 'screen': 1,
                                                       'google_login_enabled': settings.GOOGLE_LOGIN_ENABLED})


def logout_view(request):
    """Log out and redirect to home."""
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('accounts:login')


def phone_login_view(request):
    """Step 1: Enter phone number to receive OTP."""
    if not settings.DEBUG and not settings.SMS_ENABLED:
        messages.info(request, 'Use email to sign in while SMS is unavailable.')
        return redirect('accounts:login')
    if request.method == 'POST':
        form = PhoneLoginForm(request.POST)
        if form.is_valid():
            phone = form.cleaned_data['phone_number']
            success = send_otp(phone)
            if success:
                request.session['otp_phone'] = phone
                if settings.DEBUG and not settings.SMS_ENABLED:
                    messages.info(request, 'Development sign-in code is in the server console.')
                else:
                    messages.info(request, 'We sent a sign-in code to your phone.')
                return redirect('accounts:verify_otp')
            else:
                messages.error(request, 'Unable to send another code. Wait a minute and try again.')
    else:
        form = PhoneLoginForm()

    return render(request, 'accounts/phone_login.html', {'form': form})


def verify_otp_view(request):
    """Step 2: Verify OTP and login/register."""
    phone = request.session.get('otp_phone')
    if not phone:
        messages.warning(request, 'Please enter your phone number first.')
        return redirect('accounts:phone_login')

    if request.method == 'POST':
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            otp = form.cleaned_data['otp']
            if verify_otp(phone, otp):

                user = User.objects.filter(phone_number=phone).first()
                if user and not user.is_active:
                    messages.error(request, 'This account is inactive.')
                    return redirect('accounts:login')
                if user and user.auth_provider != User.AuthProvider.PHONE:
                    messages.info(request, 'Sign in using the email or Google account you registered with.')
                    return redirect('accounts:login')
                if user:
                    login(request, user, backend='apps.accounts.backends.PhoneOTPBackend')
                    messages.success(request, f'Welcome back, {user.full_name}!')
                    del request.session['otp_phone']
                    return redirect('accounts:redirect_after_login')
                else:

                    request.session['verified_phone'] = phone
                    del request.session['otp_phone']
                    return redirect('accounts:phone_register')
            else:
                messages.error(request, 'Invalid or expired OTP. Please try again.')
    else:
        form = OTPVerifyForm()

    return render(request, 'accounts/verify_otp.html', {
        'form': form,
        'phone': phone,
    })


def phone_register_view(request):
    """Register a new user after phone OTP verification."""
    phone = request.session.get('verified_phone')
    if not phone:
        return redirect('accounts:phone_login')

    name = (request.POST.get('full_name') or '').strip()
    if request.method == 'POST' and 0 < len(name) <= 255:
        try:
            with transaction.atomic():
                user = User.objects.create_user(phone_number=phone, full_name=name, needs_role_selection=True,
                                                auth_provider=User.AuthProvider.PHONE)
        except IntegrityError:
            return redirect('accounts:phone_login')
        del request.session['verified_phone']
        login(request, user, backend='apps.accounts.backends.PhoneOTPBackend')
        return redirect('accounts:onboarding', step=1)
    return render(request, 'accounts/phone_register.html', {'phone': phone, 'screen': 1,
                  'name_error': request.method == 'POST'})


@login_required
def redirect_after_login(request):
    """Redirect user based on their role after login."""
    user = request.user

    if user.needs_role_selection and not user.is_staff:
        return redirect('accounts:onboarding', step=1)
    if user.is_admin_user or user.is_superuser:
        return redirect('dashboard:analytics')
    elif user.is_tutor:
        profile = getattr(user, 'tutor_profile', None)
        if profile and profile.onboarding_step >= 5 and not (profile.is_dummy or profile.payment_completed):
            return redirect('payments:checkout')
        if profile and (profile.is_published or profile.onboarding_step >= 5):
            return redirect('accounts:profile')
        else:
            return redirect('accounts:onboarding', step=profile.onboarding_step if profile else 1)
    else:
        return redirect('tutors:directory')


ONBOARDING_FORMS = {
    1: ('Where will you teach?', TeachingLocationForm),
    2: ('Your tutor details', TutorContactForm),
    3: ('Teaching profile', TeachingDetailsForm),
    4: ('Monthly tuition fee', TutorStep4Form),
}


def onboarding_page(request, step, profile, form):
    title = ONBOARDING_FORMS[step][0]
    if step == 1 and request.user.needs_role_selection:
        title = 'Choose your account'
    template = 'accounts/onboarding_panel.html' if request.headers.get('X-Onboarding') == 'panel' else 'accounts/onboarding.html'
    context = {'form': form, 'step': step, 'screen': step + 1, 'step_title': title, 'profile': profile}
    if step < 4 and (not profile or profile.onboarding_step < 5):
        next_title, next_form = ONBOARDING_FORMS[step + 1]
        context.update(preview_form=next_form(instance=profile or TutorProfile(user=request.user)),
                       preview_step=step + 1, preview_screen=step + 2, preview_title=next_title)
    return render(request, template, context)


def finish_screen(request, destination):
    if request.headers.get('X-Onboarding') == 'panel':
        return JsonResponse({'redirect': reverse(destination)})
    return redirect(destination)


@login_required
def onboarding_view(request, step=1):
    user = request.user
    choosing = user.needs_role_selection
    if not choosing and not user.is_tutor:
        return redirect('tutors:directory')
    profile = getattr(user, 'tutor_profile', None)
    unlocked = profile.onboarding_step if profile else 1
    if step not in ONBOARDING_FORMS or step > unlocked or (choosing and step != 1):
        return redirect('accounts:onboarding', step=min(unlocked, 4) if not choosing else 1)
    _, form_class = ONBOARDING_FORMS[step]
    post = request.POST.copy() if request.method == 'POST' else None
    if step == 1:
        form = form_class(post, allow_parent=choosing, initial={
            'setting': profile.teaching_method if profile else '',
            'city': profile.city if profile else '',
            'coaching_address_line': profile.coaching_address_line if profile else ''})
    else:
        if step == 3 and post is not None:
            from apps.tutors.models import Subject
            values = []
            for value in post.getlist('subjects'):
                value = value.strip()
                if value and not value.isdecimal() and len(value) <= 100:
                    value = str(Subject.objects.get_or_create(name=value)[0].pk)
                values.append(value)
            post.setlist('subjects', values)
        form = form_class(post, instance=profile)
    if post is not None and form.is_valid():
        data = form.cleaned_data
        try:
            with transaction.atomic():
                if choosing:
                    user = User.objects.select_for_update().get(pk=user.pk)
                    if not user.needs_role_selection:
                        return redirect('accounts:redirect_after_login')
                    user.role = 'parent' if data['setting'] == 'parent' else 'tutor'
                    user.needs_role_selection = False
                    user.save(update_fields=['role', 'needs_role_selection'])
                    if user.is_parent:
                        ParentProfile.objects.get_or_create(user=user)
                        return finish_screen(request, 'tutors:directory')
                if step == 1:
                    profile, _ = TutorProfile.objects.select_for_update().get_or_create(user=user)
                    city = data['city']
                    line = data['coaching_address_line'] if data['setting'] == 'coaching' else ''
                    if (profile.city, profile.coaching_address_line, profile.teaching_method) != (city, line, data['setting']):
                        profile.latitude = profile.longitude = None
                    profile.city = profile.address = city
                    profile.coaching_address_line = line
                    profile.teaching_method = data['setting']
                    if profile.teaching_method == 'home':
                        profile.student_count = None
                    profile.save(update_fields=['city','address','latitude','longitude','student_count','coaching_address_line','teaching_method'])
                else:
                    locked = TutorProfile.objects.select_for_update().get(pk=profile.pk)
                    # ModelForm has already populated its instance. Save only this screen's fields
                    # so a second tab cannot undo an unrelated edit or payment.
                    if step == 2 and data['phone_number'] != user.phone_number:
                        user.phone_number = data['phone_number']
                        user.save(update_fields=['phone_number'])
                    updated = form.save(commit=False)
                    fields = [f.name for f in updated._meta.concrete_fields if f.name in form.fields]
                    updated.save(update_fields=fields)
                    form.save_m2m()
                    profile = locked
                    profile.refresh_from_db()
                previous = profile.onboarding_step
                if previous >= 5 or step == 4:
                    profile.onboarding_step = profile.next_required_step
                else:
                    profile.onboarding_step = max(previous, step + 1)
                profile.is_published = profile.can_be_published if profile.payment_completed else False
                profile.save(update_fields=['onboarding_step', 'is_published'])
        except IntegrityError:
            if step != 2 or not User.objects.filter(phone_number=data['phone_number']).exclude(pk=user.pk).exists():
                raise
            form.add_error('phone_number', 'This mobile number already belongs to an account.')
        else:
            if profile.onboarding_step >= 5:
                if (previous >= 5 and step != 4) or profile.is_dummy or profile.payment_completed:
                    return finish_screen(request, 'accounts:profile')
                return finish_screen(request, 'payments:checkout')
            next_step = profile.onboarding_step if previous >= 5 else min(step + 1, profile.onboarding_step)
            if request.headers.get('X-Onboarding') == 'panel' and next_step > 1:
                next_form = ONBOARDING_FORMS[next_step][1](instance=profile)
                return onboarding_page(request, next_step, profile, next_form)
            return redirect('accounts:onboarding', step=next_step)
    return onboarding_page(request, step, profile, form)



@login_required
def profile_view(request):
    """User profile page."""
    user = request.user
    if user.needs_role_selection:
        return redirect('accounts:onboarding', step=1)
    context = {'user': user, 'registration_fee': settings.RAZORPAY_REGISTRATION_FEE}

    if user.is_tutor:
        profile = get_object_or_404(TutorProfile, user=user)
        context['profile'] = profile
        context['template'] = 'accounts/tutor_profile.html'
    elif user.is_parent:
        profile = get_object_or_404(ParentProfile, user=user)
        if request.method == 'POST':
            form = ParentProfileForm(request.POST, instance=profile)
            if form.is_valid():
                form.save()
                messages.success(request, 'Profile updated!')
                return redirect('accounts:profile')
        else:
            form = ParentProfileForm(instance=profile)
        context['profile'] = profile
        context['form'] = form
        context['template'] = 'accounts/parent_profile.html'
    else:
        return redirect('dashboard:analytics')

    return render(request, context.get('template', 'accounts/profile.html'), context)


@login_required
@require_POST
def delete_account_view(request):
    """Delete the requested user account."""
    user = request.user
    logout(request)
    user.delete()
    messages.success(request, 'Your account has been deleted successfully.')
    return redirect('home')


@login_required
def edit_photo(request):
    if not request.user.is_tutor:
        return redirect('accounts:profile')
    profile = get_object_or_404(TutorProfile, user=request.user)
    form = ProfilePhotoForm(request.POST if request.method == 'POST' else None, request.FILES, instance=profile)
    if request.method == 'POST' and form.is_valid():
        image = form.cleaned_data['profile_photo']
        with transaction.atomic():
            locked = TutorProfile.objects.select_for_update().get(pk=profile.pk)
            if isinstance(image, ContentFile):
                if getattr(settings, 'PHOTO_DATABASE_STORAGE', False):
                    TutorPhotoData.objects.update_or_create(profile=locked, defaults={'image': image.read()})
                    locked.profile_photo = f'profile_photos/db/{image.name}'
                else:
                    locked.profile_photo = image
                    TutorPhotoData.objects.filter(profile=locked).delete()
                locked.save(update_fields=['profile_photo'])
            elif image is False:
                locked.profile_photo = ''
                locked.save(update_fields=['profile_photo'])
                TutorPhotoData.objects.filter(profile=locked).delete()
        messages.success(request, 'Profile photo updated.')
        return redirect('accounts:profile')
    return render(request, 'accounts/edit_photo.html', {'form': form, 'uploads_enabled': getattr(settings, 'PHOTO_UPLOADS_ENABLED', True)})


@require_GET
def profile_photo(request, filename):
    from PIL import Image
    from django.db.models import Q

    visible = Q(pk__in=TutorProfile.public().values('pk'))
    if request.user.is_authenticated:
        visible |= Q(user=request.user)
        if request.user.is_staff:
            visible |= Q(pk__isnull=False)
    profile = get_object_or_404(TutorProfile.objects.filter(visible), profile_photo='profile_photos/' + filename)
    if filename.startswith('db/'):
        image = get_object_or_404(TutorPhotoData, profile=profile)
        response = HttpResponse(bytes(image.image), content_type='image/webp')
        response['Cache-Control'] = 'private, no-store'
        return response
    storage = profile.profile_photo.storage
    if hasattr(storage, 'signed_url'):
        response = redirect(storage.signed_url(profile.profile_photo.name))
        response['Cache-Control'] = 'private, no-store'
        return response
    try:
        photo = profile.profile_photo.open('rb')
        with Image.open(photo) as image:
            content_type = Image.MIME[image.format]
        photo.open('rb')
    except (OSError, KeyError):
        raise Http404
    response = FileResponse(photo, content_type=content_type)
    response['Cache-Control'] = 'private, no-store'
    return response
