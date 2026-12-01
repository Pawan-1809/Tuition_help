import hashlib
import hmac
import json
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.accounts.models import TutorProfile
from .models import Payment
from .utils import create_razorpay_order, get_razorpay_client, verify_razorpay_signature


def checkout_ready():
    prefix = ('rzp_test_', 'rzp_live_') if settings.DEBUG else ('rzp_live_',)
    return (settings.RAZORPAY_KEY_ID.startswith(prefix) and settings.RAZORPAY_KEY_SECRET
            and settings.RAZORPAY_WEBHOOK_SECRET and settings.RAZORPAY_REGISTRATION_FEE > 0)


@login_required
def checkout_view(request):
    if not request.user.is_tutor:
        return redirect('tutors:directory')
    profile = get_object_or_404(TutorProfile, user=request.user)
    if profile.payment_completed:
        return redirect('accounts:profile')
    step = profile.next_required_step
    if step < 5:
        messages.info(request, 'Complete your teaching profile before paying.')
        return redirect('accounts:onboarding', step=min(step, profile.onboarding_step))
    amount = settings.RAZORPAY_REGISTRATION_FEE
    ready = bool(checkout_ready())
    if request.method != 'POST':
        return render(request, 'payments/checkout.html', {'amount': amount, 'ready': ready})
    if not ready:
        return JsonResponse({'error': 'Checkout is unavailable. Your private profile is saved.'}, status=503)

    with transaction.atomic():
        profile = TutorProfile.objects.select_for_update().get(pk=profile.pk)
        if profile.payment_completed:
            return JsonResponse({'redirect': reverse('payments:success')})
        if not profile.is_profile_complete:
            return JsonResponse({'error': 'Complete your profile before paying.'}, status=409)
        payment = profile.payments.filter(amount=amount, metadata__key_id=settings.RAZORPAY_KEY_ID,
                                          status__in=[Payment.Status.CREATED, Payment.Status.AUTHORIZED, Payment.Status.FAILED]).first()
        if not payment:
            order = create_razorpay_order(amount, receipt=uuid.uuid4().hex, notes={'purpose': 'One-time tutor registration'})
            if not order:
                return JsonResponse({'error': 'Could not start checkout. Please try again.'}, status=503)
            payment = Payment.objects.create(user=request.user, tutor_profile=profile, amount=amount,
                                             razorpay_order_id=order['id'], metadata={'key_id': settings.RAZORPAY_KEY_ID})
    return JsonResponse({'key': settings.RAZORPAY_KEY_ID, 'order_id': payment.razorpay_order_id,
                         'amount': payment.amount_in_paise, 'currency': payment.currency,
                         'prefill': {'name': request.user.full_name, 'contact': request.user.phone_number or '',
                                     'email': request.user.email or ''}})


@login_required
@require_POST
@transaction.atomic
def skip_payment(request):
    profile = get_object_or_404(TutorProfile.objects.select_for_update(), user=request.user, user__role='tutor')
    if profile.payment_completed:
        return redirect('accounts:profile')
    step = profile.next_required_step
    if step < 5:
        return redirect('accounts:onboarding', step=min(profile.onboarding_step, step))
    profile.is_dummy = True
    profile.is_published = False
    profile.onboarding_step = 5
    profile.save(update_fields=['is_dummy', 'is_published', 'onboarding_step'])
    messages.success(request, 'Your private test profile is ready.')
    return redirect('accounts:profile')


@transaction.atomic
def record_capture(payment, entity):
    profile = TutorProfile.objects.select_for_update().filter(pk=payment.tutor_profile_id, user_id=payment.user_id).first()
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if (not profile or not entity.get('id') or entity.get('status') != 'captured'
            or entity.get('order_id') != payment.razorpay_order_id or entity.get('amount') != payment.amount_in_paise
            or entity.get('currency') != payment.currency or payment.status == Payment.Status.REFUNDED):
        return False
    if payment.status == Payment.Status.CAPTURED:
        return payment.razorpay_payment_id == entity['id']
    payment.status = Payment.Status.CAPTURED
    payment.razorpay_payment_id = entity['id']
    payment.save(update_fields=['status', 'razorpay_payment_id', 'updated_at'])
    profile.is_dummy = False
    profile.payment_completed = True
    profile.is_published = profile.is_profile_complete
    profile.save(update_fields=['is_dummy', 'payment_completed', 'is_published'])
    return True


@login_required
@require_POST
def verify_payment_view(request):
    try:
        data = json.loads(request.body)
        order_id, payment_id, signature = (data[k] for k in ('razorpay_order_id', 'razorpay_payment_id', 'razorpay_signature'))
    except (ValueError, TypeError, KeyError):
        return JsonResponse({'error': 'Invalid payment details.'}, status=400)
    if not all(isinstance(value, str) and 0 < len(value) <= 255 for value in (order_id, payment_id, signature)):
        return JsonResponse({'error': 'Invalid payment details.'}, status=400)
    payment = get_object_or_404(Payment, razorpay_order_id=order_id, user=request.user)
    if not verify_razorpay_signature(payment.razorpay_order_id, payment_id, signature):
        return JsonResponse({'error': 'Payment signature could not be verified.'}, status=400)
    if payment.status == Payment.Status.CAPTURED and payment.razorpay_payment_id == payment_id:
        return JsonResponse({'redirect': reverse('payments:success')})
    try:
        entity = get_razorpay_client().payment.fetch(payment_id)
    except Exception:
        entity = {}
    if entity.get('id') == payment_id and record_capture(payment, entity):
        return JsonResponse({'redirect': reverse('payments:success')})
    return JsonResponse({'pending': True, 'message': 'Awaiting payment confirmation. Check your profile again shortly.'}, status=202)


@login_required
def payment_success_view(request):
    if not TutorProfile.objects.filter(user=request.user, payment_completed=True, is_published=True).exists():
        return redirect('accounts:profile')
    return render(request, 'payments/success.html')


@csrf_exempt
@require_POST
def razorpay_webhook_view(request):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    expected = hmac.new(secret.encode(), request.body, hashlib.sha256).hexdigest()
    signature = request.headers.get('X-Razorpay-Signature', '').encode()
    if not secret or not hmac.compare_digest(expected.encode(), signature):
        return JsonResponse({'error': 'Invalid signature.'}, status=400)
    try:
        data = json.loads(request.body)
        if data['event'] not in ('payment.captured', 'payment.failed'):
            return JsonResponse({'status': 'ignored'})
        entity = data['payload']['payment']['entity']
        payment = Payment.objects.filter(razorpay_order_id=entity['order_id']).first()
    except (ValueError, TypeError, KeyError):
        return JsonResponse({'error': 'Invalid event.'}, status=400)
    if payment and data['event'] == 'payment.captured' and not record_capture(payment, entity):
        return JsonResponse({'error': 'Payment details do not match.'}, status=400)
    if payment and data['event'] == 'payment.failed':
        Payment.objects.filter(pk=payment.pk, status=Payment.Status.CREATED).update(status=Payment.Status.FAILED)
    return JsonResponse({'status': 'ok'})
