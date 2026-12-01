from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import User


@override_settings(SOCIALACCOUNT_PROVIDERS={'google': {
    'APP': {'client_id': 'example.apps.googleusercontent.com', 'secret': 'test-only'},
    'OAUTH_PKCE_ENABLED': True, 'EMAIL_AUTHENTICATION': True,
}})
class GoogleSignInTests(TestCase):
    def sign_in(self):
        start = self.client.get(reverse('google_login'))
        params = parse_qs(urlsplit(start.url).query)
        self.assertEqual(params['redirect_uri'], ['http://testserver/accounts/google/login/callback/'])
        self.assertEqual(params['code_challenge_method'], ['S256'])
        identity = {'sub': 'example-id', 'email': 'teacher@example.test', 'email_verified': True,
                    'name': 'Test Teacher'}
        with patch('allauth.socialaccount.providers.oauth2.client.OAuth2Client.get_access_token',
                   return_value={'access_token': 'fixture', 'token_type': 'Bearer'}) as exchange, patch(
                   'allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter._fetch_user_info',
                   return_value=identity):
            response = self.client.get(reverse('google_callback'), {'state': params['state'][0], 'code': 'fixture'},
                                       follow=True)
            exchange.assert_called_once()
        return response

    def test_signup_and_returning_login(self):
        self.assertContains(self.sign_in(), 'Step 2 of 6')
        user = User.objects.get(email='teacher@example.test')
        self.assertEqual(user.full_name, 'Test Teacher')
        self.assertEqual(user.auth_provider, 'google')
        self.assertEqual(str(user.pk), self.client.session['_auth_user_id'])
        self.client.post('/accounts/onboarding/1/', {'setting': 'parent'})
        self.client.logout()
        self.assertEqual(self.sign_in().request['PATH_INFO'], '/tutors/')
        self.assertEqual(User.objects.count(), 1)

    def test_verified_google_email_matches_existing_account(self):
        user = User.objects.create_user(email='teacher@example.test', full_name='Existing Teacher')
        self.assertEqual(self.sign_in().request['PATH_INFO'], '/tutors/')
        self.assertEqual(str(user.pk), self.client.session['_auth_user_id'])
        self.assertEqual(User.objects.count(), 1)

    def test_password_account_can_link_google_and_keep_both_sign_in_methods(self):
        user = User.objects.create_user(email='teacher@example.test', password='Original-Pencil-824')
        self.assertContains(self.sign_in(), 'Connect Google to your account')
        self.assertNotIn('_auth_user_id', self.client.session)
        confirm = reverse('accounts:confirm_google_link')
        self.assertContains(self.client.post(confirm, {'password': 'incorrect'}), 'Enter the current password')
        self.assertFalse(SocialAccount.objects.filter(user=user).exists())
        self.assertEqual(self.client.post(confirm, {'password': 'Original-Pencil-824'}, follow=True).request['PATH_INFO'],
                         '/tutors/')
        self.assertTrue(EmailAddress.objects.filter(user=user, verified=True).exists())
        self.assertTrue(SocialAccount.objects.filter(user=user, uid='example-id').exists())
        user.refresh_from_db()
        self.assertTrue(user.check_password('Original-Pencil-824'))
        self.client.logout()
        self.assertEqual(self.sign_in().request['PATH_INFO'], '/tutors/')

    def test_verified_local_password_account_can_use_google_immediately(self):
        user = User.objects.create_user(email='teacher@example.test', password='Original-Pencil-824')
        EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        self.assertEqual(self.sign_in().request['PATH_INFO'], '/tutors/')
        user.refresh_from_db()
        self.assertTrue(user.check_password('Original-Pencil-824'))

    def test_expired_confirmation_starts_a_fresh_sign_in(self):
        user = User.objects.create_user(email='teacher@example.test', password='Original-Pencil-824')
        self.sign_in()
        session = self.client.session
        pending = session['pending_google_link']
        session['pending_google_link'] = {**pending, 'expires': 0}
        session.save()
        response = self.client.post(reverse('accounts:confirm_google_link'), {'password': 'Original-Pencil-824'})
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertFalse(SocialAccount.objects.filter(user=user).exists())

    @override_settings(DEBUG=False, ALLOWED_HOSTS=['tuitionfinder.tech','www.tuitionfinder.tech'],
                       PUBLIC_SITE_URL='https://www.tuitionfinder.tech')
    def test_alias_starts_on_registered_host(self):
        start = self.client.get(reverse('google_login'), HTTP_HOST='tuitionfinder.tech', secure=True)
        self.assertEqual(start.url, 'https://www.tuitionfinder.tech/accounts/google/login/')
        canonical = self.client.get(reverse('google_login'), HTTP_HOST='www.tuitionfinder.tech', secure=True)
        self.assertEqual(parse_qs(urlsplit(canonical.url).query)['redirect_uri'],
                         ['https://www.tuitionfinder.tech/accounts/google/login/callback/'])
