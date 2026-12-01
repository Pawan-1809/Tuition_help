from django.test import Client, TestCase
from django.urls import reverse

from .models import User


class SignInFormTests(TestCase):
    def test_login_from_an_old_tab_after_cookie_rotation(self):
        browser = Client(enforce_csrf_checks=True)
        user = User.objects.create_user(email='tabs@example.test', password='TwoTabs-38241')
        login_url = reverse('accounts:login')
        token_url = reverse('accounts:form_token')
        old_page = browser.get(login_url)
        self.assertIn('no-store', old_page['Cache-Control'])
        stale = str(old_page.context['csrf_token'])
        credentials = {'login': user.email, 'password': 'TwoTabs-38241'}
        self.assertEqual(browser.post(login_url, {**credentials, 'csrfmiddlewaretoken': stale}).status_code, 302)
        browser.get(reverse('accounts:logout'))
        rejected = browser.post(login_url, {**credentials, 'csrfmiddlewaretoken': stale})
        self.assertContains(rejected, 'Return to sign in', status_code=403)
        fresh = browser.get(token_url)
        self.assertIn('no-store', fresh['Cache-Control'])
        self.assertEqual(browser.post(login_url, {**credentials, 'csrfmiddlewaretoken': fresh.json()['token']}).status_code, 302)
        self.assertEqual(browser.session['_auth_user_id'], str(user.pk))
