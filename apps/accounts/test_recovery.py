from datetime import timedelta
from unittest.mock import Mock, patch

from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import PhoneChallenge, User


@override_settings(SMS_ENABLED=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', WELCOME_EMAIL_ENABLED=True)
class RecoveryTests(TestCase):
    phone = '+919876543210'
    phone_form = {'phone_number_0': 'IN', 'phone_number_1': '9876543210'}
    new_password = 'Mango-Tuition-93-birch'

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(email='parent@example.test', phone_number=self.phone,
                                             full_name='Riya', password='River-Tuition-84')
        self.sms = self.enterContext(patch('apps.accounts.recovery.send_otp_sms', return_value=True))

    def start(self):
        self.user.verified_recovery_phone = self.phone
        self.user.save(update_fields=['verified_recovery_phone'])
        self.client.post('/accounts/password/reset/', self.phone_form)
        return self.sms.call_args.args[1]

    def confirm(self, code):
        return self.client.post('/accounts/password/reset/verify/', {
            'code': code, 'new_password1': self.new_password, 'new_password2': self.new_password})

    def test_enroll_and_recover(self):
        self.client.force_login(self.user)
        self.client.post('/accounts/recovery/mobile/', {**self.phone_form, 'password': 'wrong'})
        self.sms.assert_not_called()
        self.client.post('/accounts/recovery/mobile/', {**self.phone_form, 'password': 'River-Tuition-84'})
        self.assertRedirects(self.client.post('/accounts/recovery/mobile/verify/', {'code': self.sms.call_args.args[1]}),
                             '/accounts/profile/')
        self.user.refresh_from_db()
        self.assertEqual(self.user.verified_recovery_phone, self.phone)
        self.client.logout()
        self.client.post('/accounts/password/reset/', self.phone_form)
        code = self.sms.call_args.args[1]
        self.assertRedirects(self.confirm(code), '/accounts/login/')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(PhoneChallenge.objects.exists())

    def test_unverified_number_and_unknown_number_get_same_response(self):
        for number in ('9876543210', '9876543211'):
            response = self.client.post('/accounts/password/reset/', {**self.phone_form, 'phone_number_1': number}, follow=True)
            self.assertContains(response, 'Choose a new password')
            self.assertContains(self.confirm('123456'), 'invalid or expired')
        self.sms.assert_not_called()

    def test_reset_code_expires_and_is_bound_to_browser(self):
        code = self.start()
        other = Client()
        self.assertRedirects(other.get('/accounts/password/reset/verify/'), '/accounts/password/reset/')
        PhoneChallenge.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertContains(self.confirm(code), 'invalid or expired')
        self.user.refresh_from_db()
        self.assertFalse(self.user.check_password(self.new_password))

    def test_five_wrong_codes_and_resend_limit(self):
        code = self.start()
        self.client.post('/accounts/password/reset/', self.phone_form)
        self.sms.assert_called_once()
        wrong = '000000' if code != '000000' else '000001'
        for _ in range(5):
            self.assertContains(self.confirm(wrong), 'invalid or expired')
        self.assertContains(self.confirm(code), 'invalid or expired')

    def test_changed_phone_invalidates_recovery(self):
        code = self.start()
        User.objects.filter(pk=self.user.pk).update(phone_number='+919876543211')
        self.assertContains(self.confirm(code), 'invalid or expired')

    def test_welcome_on_login_only(self):
        login = {'login': self.user.email, 'password': 'River-Tuition-84'}
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/accounts/login/', {**login, 'password': 'wrong'})
        self.assertEqual(len(mail.outbox), 0)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post('/accounts/login/', login)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.user.email])
        self.assertIn('Riya', message.body)
        self.assertIn('Tuition<span', message.alternatives[0].content)

    @override_settings(EMAIL_BACKEND='apps.accounts.mail.GmailBackend')
    @patch('apps.accounts.mail.requests.post')
    def test_gmail_delivery_and_failure_do_not_break_login(self, post):
        post.side_effect = [Mock(json=lambda: {'access_token': 'fixture'}), Mock()]
        with self.captureOnCommitCallbacks(execute=True):
            self.client.force_login(self.user)
        self.assertEqual(post.call_count, 2)
        self.assertIn('raw', post.call_args.kwargs['json'])
        self.client.logout()
        post.side_effect = ConnectionError('unavailable')
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post('/accounts/login/', {'login': self.user.email, 'password': 'River-Tuition-84'})
        self.assertEqual(response.status_code, 302)
        self.assertIn('_auth_user_id', self.client.session)
