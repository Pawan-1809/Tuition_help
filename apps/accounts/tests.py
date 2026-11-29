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
    def test_uploaded_photo_is_resized_and_private_until_published(self):
        from io import BytesIO
        from tempfile import TemporaryDirectory
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image

        tutor = User.objects.create_user(email='photo@example.test', role='tutor')
        self.client.force_login(tutor)
        source = BytesIO()
        Image.new('RGB', (1200, 900)).save(source, 'JPEG')
        photo = SimpleUploadedFile('portrait.jpg', source.getvalue(), content_type='image/jpeg')
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            response = self.client.post('/accounts/onboarding/1/', {'age': 26, 'gender': 'other', 'profile_photo': photo})
            self.assertEqual(response.status_code, 302)
            profile = tutor.tutor_profile
            profile.refresh_from_db()
            with profile.profile_photo.open('rb') as saved, Image.open(saved) as image:
                self.assertEqual(image.format, 'WEBP')
                self.assertEqual(image.size, (800, 600))
            url = profile.profile_photo.url
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 404)
            remote = {'BACKEND': 'apps.accounts.storage.PrivatePhotoStorage', 'OPTIONS': {
                'bucket_name': 'private-test', 'access_key': 'fixture', 'secret_key': 'fixture',
                'endpoint_url': 'https://example.invalid', 'region_name': 'auto', 'signature_version': 's3v4'}}
            with override_settings(STORAGES={'default': remote}):
                self.assertEqual(profile.profile_photo.url, url)
                self.assertEqual(self.client.get(url).status_code, 404)
                self.client.force_login(tutor)
                redirect = self.client.get(url)
                self.assertEqual(redirect.status_code, 302)
                self.assertIn('X-Amz-Expires=120', redirect.url)
                self.assertIn('no-store', redirect['Cache-Control'])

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
        self.client.post('/accounts/onboarding/1/', {'age': 26, 'gender': 'other',
                                                     'phone_number_0': 'IN', 'phone_number_1': '9876543210',
                                                     'whatsapp_number_0': 'IN', 'whatsapp_number_1': '9876543210'})
        self.client.post('/accounts/onboarding/2/', {'qualifications': 'M.Sc.', 'experience_years': 2, 'bio': 'x' * 900})
        preference = {'teaching_method': 'coaching', 'subjects': ['Mathematics'], 'grade_level': 'competitive',
                      'languages': 'both', 'coaching_address_line': 'Asha Classes, 2nd floor', **self.location}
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
        profile_page = self.client.get('/accounts/profile/')
        self.assertContains(profile_page, '22 students')
        self.assertContains(profile_page, 'Asha Classes, 2nd floor')
        self.assertEqual(self.client.get(f'/tutors/{profile.pk}/').status_code, 404)
        self.assertRedirects(self.client.get('/accounts/redirect/'), '/accounts/profile/')
        self.client.post('/accounts/onboarding/3/', {**preference, 'teaching_method': 'home', 'student_count': 99})
        profile.refresh_from_db()
        self.assertIsNone(profile.student_count)
        self.assertEqual(profile.coaching_address_line, '')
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

    def test_same_as_phone_syncs_whatsapp_and_qualification_preserves_extra(self):
        user = User.objects.create_user(email='sync@example.test', phone_number='+919876500000', role='tutor', full_name='Asha Roy')
        self.client.force_login(user)
        response = self.client.post('/accounts/onboarding/1/', {
            'age': 29, 'gender': 'female',
            'phone_number_0': 'IN', 'phone_number_1': '9876500000',
            'same_as_phone': 'on',
            'whatsapp_number_0': 'IN', 'whatsapp_number_1': '',
        })
        self.assertRedirects(response, '/accounts/onboarding/2/')
        profile = user.tutor_profile
        profile.refresh_from_db()
        self.assertEqual(profile.whatsapp_number, '+919876500000')
        self.assertFalse(bool(profile.profile_photo))

        response = self.client.post('/accounts/onboarding/2/', {
            'qualifications': 'B.Sc.', 'extra_qualifications': 'Physics Honours', 'experience_years': 4, 'bio': 'Clear concepts.'
        })
        self.assertRedirects(response, '/accounts/onboarding/3/')
        profile.refresh_from_db()
        self.assertEqual(profile.qualifications, 'B.Sc.; Physics Honours')
        # Re-opening step 2 preserves both dropdown choice and specialization
        step2_page = self.client.get('/accounts/onboarding/2/')
        self.assertContains(step2_page, 'Physics Honours')

    def test_signup_saves_separate_whatsapp_number(self):
        data = {**self.registration, 'whatsapp_number_0': 'GB', 'whatsapp_number_1': '2079460958'}
        self.assertEqual(self.client.post('/accounts/register/', data).status_code, 302)
        self.assertEqual(User.objects.get(email=data['email']).tutor_profile.whatsapp_number, '+442079460958')

    def test_signup_links_whatsapp_to_account_phone(self):
        data = {**self.registration, 'same_as_phone': 'on'}
        self.assertEqual(self.client.post('/accounts/register/', data).status_code, 302)
        user = User.objects.get(email=data['email'])
        self.assertEqual(user.tutor_profile.whatsapp_number, user.phone_number)

    def test_phone_signup_and_onboarding_preserve_verified_phone(self):
        phone = '+919876500000'
        session = self.client.session
        session['verified_phone'] = phone
        session.save()
        self.assertContains(self.client.get('/accounts/phone/register/'), 'Verified mobile number')
        data = {'full_name': 'Tutor', 'role': 'tutor', 'same_as_phone': 'on',
                'phone_number_0': 'GB', 'phone_number_1': '2079460958'}
        self.assertEqual(self.client.post('/accounts/phone/register/', data).status_code, 302)
        user = User.objects.get(phone_number=phone)
        self.assertEqual(user.tutor_profile.whatsapp_number, phone)
        self.assertEqual(self.client.post('/accounts/onboarding/1/', {**data, 'age': 25, 'gender': 'other'}).status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.phone_number, phone)
        self.assertEqual(user.tutor_profile.whatsapp_number, phone)

    def test_postal_search_and_gps_work_without_online_geocoder(self):
        from unittest.mock import patch
        import requests

        with patch('apps.accounts.places.requests.get', side_effect=requests.Timeout) as online:
            results = self.client.get('/accounts/places/', {'q': '800001'}).json()['results']
            self.assertTrue(any('Patna' in place['label'] for place in results))
            online.assert_not_called()
            results = self.client.get('/accounts/places/', {'q': 'Connaught Place 110001'}).json()['results']
            self.assertTrue(any('Connaught Place' in place['label'] for place in results))
            pin = self.client.get('/accounts/places/', {'lat': '22.59123', 'lon': '88.41456'}).json()['results'][0]
            point = signing.loads(pin['token'], salt='tuition.place')
            self.assertEqual((point['lat'], point['lon']), (22.59123, 88.41456))
            self.assertIn('GPS pin', point['label'])
