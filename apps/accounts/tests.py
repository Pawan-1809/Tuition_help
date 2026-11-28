from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core import signing
from .contact_fields import PhoneField
from django.core.exceptions import ValidationError
from .utils import generate_otp, store_otp, verify_otp

User = get_user_model()

class AuthenticationTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.login_url = reverse('accounts:login')
        self.register_url = reverse('accounts:register')
        
        # Create a test user
        self.test_user = User.objects.create_user(
            email='testuser@example.com',
            password='securePassword123!',
            full_name='Test User',
            role='parent'
        )

    def test_user_creation(self):
        """Test that user was correctly created in the database"""
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(self.test_user.email, 'testuser@example.com')
        self.assertEqual(self.test_user.role, 'parent')
        self.assertTrue(self.test_user.check_password('securePassword123!'))

    def test_login_view_success(self):
        """Test logging in with valid credentials"""
        response = self.client.post(self.login_url, {
            'login': 'testuser@example.com',
            'password': 'securePassword123!'
        })
        # Should redirect after successful login
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_login_view_failure(self):
        """Test logging in with incorrect password"""
        response = self.client.post(self.login_url, {
            'login': 'testuser@example.com',
            'password': 'wrongpassword'
        })
        self.assertEqual(response.status_code, 200) # Re-renders login form
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.assertContains(response, 'Invalid email or password.')

    def test_brute_force_rate_limiting(self):
        """Test django-axes rate locking after 5 failures"""
        for _ in range(5):
            response = self.client.post(self.login_url, {
                'login': 'testuser@example.com',
                'password': 'wrongpassword'
            })
            
        # 6th attempt should return the lockout template (HTTP 429)
        response = self.client.post(self.login_url, {
            'login': 'testuser@example.com',
            'password': 'wrongpassword'
        })
        self.assertContains(response, 'Account Locked Out', status_code=429)
        self.assertEqual(response.status_code, 429)

class OTPUtilityTests(TestCase):
    def setUp(self):
        self.phone = "+1234567890"

    def tearDown(self):
        cache.clear()

    def test_generate_otp(self):
        """Test OTP generation length and randomness"""
        otp = generate_otp(6)
        self.assertTrue(otp.isdigit())
        self.assertEqual(len(otp), 6)

    def test_verify_otp_success(self):
        """Test storing and verifying valid OTP"""
        otp = "123456"
        store_otp(self.phone, otp)
        self.assertTrue(verify_otp(self.phone, "123456"))

    def test_verify_otp_failure(self):
        """Test verifying incorrect OTP"""
        store_otp(self.phone, "123456")
        self.assertFalse(verify_otp(self.phone, "000000"))

    def test_verify_otp_expiration(self):
        """Test OTP validity after cache clears or one-time use"""
        otp = "123456"
        store_otp(self.phone, otp)
        verify_otp(self.phone, otp) # Used once
        # Should now be invalid (deleted from cache)
        self.assertFalse(verify_otp(self.phone, otp))


class RegistrationFlowTests(TestCase):
    def setUp(self):
        self.place = {'label': 'Salt Lake, Kolkata, 700064', 'lat': 22.59, 'lon': 88.41}
        self.location = {'place_0': self.place['label'], 'place_1': signing.dumps(self.place, salt='tuition.place')}
        self.registration = {
            'full_name': 'Sample Teacher', 'email': 'teacher@example.test',
            'phone_number_0': 'IN', 'phone_number_1': '98765 43210',
            'password1': 'River-Compass-6732', 'password2': 'River-Compass-6732',
            'role': 'tutor', 'is_dummy': 'on', 'postal_code': '700064', **self.location,
        }

    def test_complete_private_coaching_profile_and_edit_to_home(self):
        self.assertContains(self.client.get('/accounts/register/'), 'India (+91)')
        response = self.client.post('/accounts/register/', self.registration)
        self.assertEqual(response.status_code, 302, response.content[:200])
        user = User.objects.get(email=self.registration['email'])
        self.assertEqual(user.phone_number, '+919876543210')
        self.assertEqual(user.postal_code, '700064')
        self.assertEqual(user.tutor_profile.address, self.place['label'])
        self.assertTrue(user.tutor_profile.is_dummy)
        self.assertRedirects(self.client.get('/accounts/onboarding/4/'), '/accounts/onboarding/1/', fetch_redirect_response=False)
        self.client.post('/accounts/onboarding/1/', {'age': 26, 'gender': 'other', 'whatsapp_number_0': 'IN', 'whatsapp_number_1': '9876543210'})
        self.client.post('/accounts/onboarding/2/', {'qualifications': 'MSc', 'experience_years': 2, 'bio': 'x' * 900})
        preference = {'teaching_method': 'coaching', 'subjects': ['Mathematics'], 'grade_level': 'competitive',
                      'languages': 'both', **self.location}
        self.assertContains(self.client.post('/accounts/onboarding/3/', preference), 'Enter the number of students')
        self.assertContains(self.client.post('/accounts/onboarding/3/', {**preference, 'student_count': 22, 'place_0': 'Unselected address'}),
                            'Select an address suggestion')
        response = self.client.post('/accounts/onboarding/3/', {**preference, 'student_count': 22})
        self.assertRedirects(response, '/accounts/onboarding/4/')
        self.assertRedirects(self.client.post('/accounts/onboarding/4/', {'price_per_hour': '750'}), '/accounts/profile/')
        profile = User.objects.get(pk=user.pk).tutor_profile
        self.assertEqual(profile.onboarding_step, 5)
        self.assertEqual(profile.languages.count(), 2)
        self.assertTrue(profile.is_profile_complete)
        self.assertFalse(profile.is_published)
        self.assertContains(self.client.get('/accounts/profile/'), '22 students')
        self.assertEqual(self.client.get(f'/tutors/{profile.pk}/').status_code, 404)
        self.assertRedirects(self.client.get('/accounts/redirect/'), '/accounts/profile/')
        self.client.post('/accounts/onboarding/3/', {**preference, 'teaching_method': 'home', 'student_count': 99})
        profile.refresh_from_db()
        self.assertIsNone(profile.student_count)
        self.assertEqual(profile.onboarding_step, 5)

    def test_international_phone_and_invalid_country_pair(self):
        field = PhoneField()
        self.assertEqual(field.clean(['GB', '020 7946 0958']), '+442079460958')
        self.assertEqual(field.widget.decompress('+442079460958'), ['GB', '2079460958'])
        with self.assertRaises(ValidationError):
            field.clean(['IN', '+442079460958'])

    def test_parent_can_register_without_location_and_select_both_languages(self):
        data = {**self.registration, 'role': 'parent', 'place_0': '', 'place_1': ''}
        self.assertEqual(self.client.post('/accounts/register/', data).status_code, 302)
        self.assertRedirects(self.client.post('/accounts/profile/', {**self.location, 'children_count': 1,
                                                                   'preferred_languages': 'both'}), '/accounts/profile/')
        parent = User.objects.get(email=data['email']).parent_profile
        self.assertEqual(parent.latitude, self.place['lat'])
        self.assertEqual(set(parent.preferred_languages.values_list('code', flat=True)), {'en', 'hi'})

    def test_registration_rejects_invalid_indian_pin(self):
        response = self.client.post('/accounts/register/', {**self.registration, 'postal_code': '000'})
        self.assertContains(response, 'Enter a six-digit Indian PIN code.')
        self.assertFalse(User.objects.filter(email=self.registration['email']).exists())
