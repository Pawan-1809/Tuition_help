import hashlib
import hmac
import json
from unittest.mock import patch

from django.test import TestCase, override_settings
from apps.accounts.models import User
from apps.tutors.models import Language, Subject
from .models import Payment


@override_settings(RAZORPAY_KEY_ID='rzp_live_fixture', RAZORPAY_KEY_SECRET='fixture', RAZORPAY_WEBHOOK_SECRET='fixture-webhook')
class TutorPaymentTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(email='sample@example.test', role='tutor')
        self.client.force_login(user)
        self.profile = user.tutor_profile
        self.profile.__dict__.update(age=28, gender='other', price_per_hour=650, qualifications='MSc',
                                     teaching_method='home', address='Kolkata', latitude=22.5, longitude=88.4,
                                     onboarding_step=5, is_dummy=True)
        self.profile.save()
        self.profile.subjects.add(Subject.objects.create(name='Maths'))
        self.profile.languages.add(Language.objects.get(code='hi'))
        self.payment = Payment.objects.create(user=user, tutor_profile=self.profile, razorpay_order_id='order_example',
                                              amount=49, metadata={'key_id': 'rzp_live_fixture'})
        self.entity = {'order_id': 'order_example', 'id': 'pay_example', 'status': 'captured', 'amount': 4900, 'currency': 'INR'}

    def webhook(self, event='payment.captured', **fields):
        payload = json.dumps({'event': event, 'payload': {'payment': {'entity': {**self.entity, **fields}}}}).encode()
        signature = hmac.new(b'fixture-webhook', payload, hashlib.sha256).hexdigest()
        return self.client.post('/payments/webhook/', payload, content_type='application/json', HTTP_X_RAZORPAY_SIGNATURE=signature)

    def test_order_reuse_and_real_checkout(self):
        self.assertContains(self.client.get('/payments/checkout/'), 'Pay ₹49 with Razorpay')
        self.assertEqual(self.client.post('/payments/checkout/').json()['order_id'], 'order_example')
        self.assertEqual(Payment.objects.count(), 1)
        self.assertRedirects(self.client.get('/payments/success/'), '/accounts/profile/')

    @patch('apps.payments.views.create_razorpay_order', return_value={'id': 'order_new'})
    def test_first_checkout_creates_one_order(self, gateway):
        self.payment.amount = 499
        self.payment.save(update_fields=['amount'])
        for _ in range(2):
            response = self.client.post('/payments/checkout/')
            self.assertEqual(response.json()['order_id'], 'order_new')
            self.assertEqual(response.json()['amount'], 4900)
        gateway.assert_called_once()
        self.assertEqual(gateway.call_args.args[0], 49)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.amount, 499)

    @override_settings(RAZORPAY_KEY_ID='')
    def test_missing_credentials_keeps_profile_private(self):
        self.assertContains(self.client.get('/payments/checkout/'), 'temporarily unavailable')
        self.assertEqual(self.client.post('/payments/checkout/').status_code, 503)
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.is_dummy)
        self.assertFalse(self.profile.is_published)

    def test_capture_delivered_twice_and_late_failure(self):
        self.assertEqual(self.webhook(amount=1).status_code, 400)
        self.assertEqual(self.webhook().status_code, 200)
        self.assertEqual(self.webhook().status_code, 200)
        self.webhook('payment.failed', status='failed')
        self.payment.refresh_from_db()
        self.profile.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.CAPTURED)
        self.assertTrue(self.profile.is_published)
        self.assertFalse(self.profile.is_dummy)

    @patch('apps.payments.views.get_razorpay_client')
    def test_signed_callback_waits_for_capture(self, client):
        signature = hmac.new(b'fixture', b'order_example|pay_example', hashlib.sha256).hexdigest()
        data = {'razorpay_order_id': 'order_example', 'razorpay_payment_id': 'pay_example', 'razorpay_signature': signature}
        client.return_value.payment.fetch.return_value = {**self.entity, 'status': 'authorized'}
        self.assertEqual(self.client.post('/payments/verify/', data, content_type='application/json').status_code, 202)
        self.profile.refresh_from_db()
        self.assertFalse(self.profile.is_published)
        client.return_value.payment.fetch.return_value = self.entity
        self.assertEqual(self.client.post('/payments/verify/', data, content_type='application/json').json()['redirect'], '/payments/success/')

    @override_settings(DEBUG=True)
    def test_unverified_events_cannot_publish(self):
        self.assertEqual(self.client.post('/payments/webhook/', {}, content_type='application/json').status_code, 400)
        response = self.client.post('/payments/verify/', {'razorpay_order_id': 'order_example', 'razorpay_payment_id': 'pay_example',
                                                        'razorpay_signature': 'invalid'}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.profile.refresh_from_db()
        self.assertFalse(self.profile.payment_completed)
