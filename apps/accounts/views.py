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
from django.http import FileResponse, Http404
from django.utils.http import url_has_allowed_host_and_scheme
from django.db import IntegrityError, OperationalError, ProgrammingError, transaction
from django.conf import settings

from .forms import (
    PhoneLoginForm, OTPVerifyForm, RoleSelectionForm,
    UserRegistrationForm, LoginForm,
    TutorStep1Form, TutorStep2Form, TutorStep3Form, TutorStep4Form,
    ParentProfileForm, SocialRoleForm,
)
from .contact_fields import PhoneWidget, apply_place
from .models import TutorProfile, ParentProfile
from .utils import send_otp, verify_otp

User = get_user_model()
logger = logging.getLogger(__name__)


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


def save_registration_profile(user, form):
    if form.cleaned_data['postal_code']:
        user.postal_code = form.cleaned_data['postal_code']
        user.save(update_fields=['postal_code'])
    if user.is_tutor:
        profile, _ = TutorProfile.objects.get_or_create(user=user)
        profile.is_dummy = form.cleaned_data['is_dummy']
        profile.whatsapp_number = (user.phone_number if form.cleaned_data['same_as_phone']
                                   else form.cleaned_data['whatsapp_number']) or ''
    else:
        profile, _ = ParentProfile.objects.get_or_create(user=user)
    if form.cleaned_data['place']:
        apply_place(profile, form.cleaned_data['place'])
    profile.save()


def register_view(request):
    """Email-based registration with role selection."""
    if request.user.is_authenticated:
        return redirect('accounts:redirect_after_login')

    if request.method == 'POST':
        user_form = UserRegistrationForm(request.POST)
        role_form = RoleSelectionForm(request.POST)

        try:
            if user_form.is_valid() and role_form.is_valid():
                user = user_form.save(commit=False)
                user.role = role_form.cleaned_data['role']
                user.auth_provider = User.AuthProvider.EMAIL
                with transaction.atomic():
                    user.save()
                    save_registration_profile(user, role_form)

                login(request, user, backend='django.contrib.auth.backends.ModelBackend')
                messages.success(request, f'Welcome to Tuition Connect, {user.full_name}!')
                return redirect('accounts:redirect_after_login')
        except IntegrityError:
            user_form.add_error(None, 'An account with this email or mobile number already exists.')
        except (ProgrammingError, OperationalError):
            logger.exception('Database is not ready for registration.')
            messages.error(
                request,
                'Service is initializing. Please try again in a minute.'
            )
    else:
        user_form = UserRegistrationForm()
        role_form = RoleSelectionForm(initial={'role': 'tutor' if request.GET.get('role') == 'tutor' else 'parent'})

    return render(request, 'accounts/register.html', {
        'user_form': user_form,
        'role_form': role_form,
        'registration_fee': settings.RAZORPAY_REGISTRATION_FEE,
        'google_login_enabled': settings.GOOGLE_LOGIN_ENABLED,
    })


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

    if request.method == 'POST':
        role_form = RoleSelectionForm(request.POST, verified_phone=phone, initial={'phone_region': PhoneWidget().decompress(phone)[0]})
        if role_form.is_valid():
            full_name = request.POST.get('full_name', '').strip()
            if not full_name:
                messages.error(request, 'Please enter your name.')
            else:
                try:
                    with transaction.atomic():
                        user = User.objects.create_user(
                            phone_number=phone, full_name=full_name[:255], role=role_form.cleaned_data['role'],
                            auth_provider=User.AuthProvider.PHONE)
                        save_registration_profile(user, role_form)
                except IntegrityError:
                    messages.info(request, 'This number is registered. Sign in with a new code.')
                    return redirect('accounts:phone_login')
                login(request, user, backend='apps.accounts.backends.PhoneOTPBackend')
                del request.session['verified_phone']
                messages.success(request, f'Welcome to Tuition Connect, {user.full_name}!')
                return redirect('accounts:redirect_after_login')
    else:
        role_form = RoleSelectionForm(verified_phone=phone)

    return render(request, 'accounts/phone_register.html', {
        'role_form': role_form, 'registration_fee': settings.RAZORPAY_REGISTRATION_FEE,
        'phone': phone,
    })


@login_required
def redirect_after_login(request):
    """Redirect user based on their role after login."""
    user = request.user

    if user.auth_provider == User.AuthProvider.GOOGLE and not user.phone_number and not user.is_staff:
        return redirect('accounts:social_signup')
    if user.is_admin_user or user.is_superuser:
        return redirect('dashboard:analytics')
    elif user.is_tutor:
        profile = getattr(user, 'tutor_profile', None)
        if profile and (profile.is_published or profile.onboarding_step >= 5):
            return redirect('accounts:profile')
        else:
            return redirect('accounts:onboarding', step=profile.onboarding_step if profile else 1)
    else:
        return redirect('tutors:directory')


ONBOARDING_FORMS = {
    1: ('Personal Information', TutorStep1Form),
    2: ('Qualifications & Experience', TutorStep2Form),
    3: ('Teaching Preferences', TutorStep3Form),
    4: ('Pricing & Review', TutorStep4Form),
}


@login_required
@transaction.atomic
def onboarding_view(request, step=1):
    """Multi-step tutor onboarding."""
    if not request.user.is_tutor:
        messages.warning(request, 'Onboarding is only for tutors.')
        return redirect('tutors:directory')

    profiles = TutorProfile.objects.select_for_update() if request.method == 'POST' else TutorProfile.objects
    profile = get_object_or_404(profiles, user=request.user)

    if step not in ONBOARDING_FORMS:
        return redirect('accounts:onboarding', step=1)

    step_title, FormClass = ONBOARDING_FORMS[step]
    total_steps = len(ONBOARDING_FORMS)

    if step > profile.onboarding_step:
        return redirect('accounts:onboarding', step=profile.onboarding_step)

    if request.method == 'POST':
        post_data = request.POST.copy()
        if step == 3:
            from apps.tutors.models import Subject
            subjects = []
            for value in post_data.getlist('subjects'):
                value = value.strip()
                if value and not value.isdecimal() and len(value) <= 100:
                    subject, _ = Subject.objects.get_or_create(name=value)
                    value = str(subject.pk)
                subjects.append(value)
            post_data.setlist('subjects', subjects)

        form = FormClass(post_data, request.FILES, instance=profile)
        saved = False
        if form.is_valid():
            previous_step = profile.onboarding_step
            try:
                with transaction.atomic():
                    profile = form.save()
            except IntegrityError:
                phone = form.cleaned_data.get('phone_number')
                if step != 1 or not phone or not User.objects.filter(phone_number=phone).exclude(pk=request.user.pk).exists():
                    raise
                form.add_error('phone_number', 'This number already belongs to an account.')
            else:
                saved = True
        if saved:
            profile.onboarding_step = max(previous_step, step + 1)
            if step == total_steps:
                profile.onboarding_step = profile.next_required_step
            if not profile.is_published or step == 3 or not profile.payment_completed:
                profile.is_published = profile.can_be_published
            profile.save(update_fields=['onboarding_step', 'is_published'])

            if step == total_steps and profile.onboarding_step < 5:
                messages.info(request, 'Complete the remaining details to finish your profile.')
                return redirect('accounts:onboarding', step=profile.onboarding_step)
            if previous_step >= 5 or step == total_steps:
                if step == total_steps and not profile.is_dummy and not profile.payment_completed:
                    return redirect('payments:checkout')
                messages.success(request, 'Profile saved.')
                return redirect('accounts:profile')
            return redirect('accounts:onboarding', step=step + 1)
    else:
        form = FormClass(instance=profile)

    return render(request, 'accounts/onboarding.html', {
        'form': form,
        'step': step,
        'step_title': step_title,
        'total_steps': total_steps,
        'profile': profile, 'registration_fee': settings.RAZORPAY_REGISTRATION_FEE,
        'progress_percent': int((step / total_steps) * 100),
    })


@login_required
def profile_view(request):
    """User profile page."""
    user = request.user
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
def social_signup_view(request):
    user = request.user
    if user.auth_provider != User.AuthProvider.GOOGLE or user.phone_number or user.is_staff:
        return redirect('accounts:redirect_after_login')
    form = SocialRoleForm(request.POST or None, initial={'role': user.role})
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                user.role = form.cleaned_data['role']
                user.phone_number = form.cleaned_data['phone_number']
                user.save(update_fields=['role', 'phone_number'])
                save_registration_profile(user, form)
        except IntegrityError:
            form.add_error('phone_number', 'This number already belongs to an account.')
        else:
            return redirect('accounts:redirect_after_login')
    return render(request, 'accounts/select_role.html', {'role_form': form, 'registration_fee': settings.RAZORPAY_REGISTRATION_FEE})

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
