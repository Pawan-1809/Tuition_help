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
            response = self.client.post('/accounts/profile/photo/', {'profile_photo': photo})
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
        self.registration = {'full_name': 'Sample Teacher', 'email': 'teacher@example.test',
                             'password1': 'River-Compass-6732'}
        self.contact = {'age': 26, 'gender': 'other', 'grade_level': 'middle', 'same_as_phone': 'on',
                        'phone_number_0': 'IN', 'phone_number_1': '9876543210'}

    def test_private_database_photo_can_be_uploaded_viewed_and_cleared(self):
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from .models import TutorPhotoData

        tutor = User.objects.create_user(email='portrait@example.test', role='tutor')
        self.client.force_login(tutor)
        source = BytesIO()
        Image.new('RGB', (96, 96)).save(source, 'PNG')
        upload = SimpleUploadedFile('portrait.png', source.getvalue(), content_type='image/png')
        with override_settings(PHOTO_DATABASE_STORAGE=True):
            self.client.post('/accounts/profile/photo/', {'profile_photo': upload})
            profile = tutor.tutor_profile
            profile.refresh_from_db()
            url = profile.profile_photo.url
            self.assertEqual(self.client.get(url)['Content-Type'], 'image/webp')
            self.assertEqual(Client().get(url).status_code, 404)
            self.client.post('/accounts/profile/photo/', {'profile_photo-clear': 'on'})
            self.assertFalse(TutorPhotoData.objects.filter(profile=profile).exists())
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_complete_private_coaching_profile_and_edit_to_home(self):
        signup = self.client.get('/accounts/register/')
        self.assertEqual(list(signup.context['user_form'].fields), ['full_name','email','password1'])
        self.assertRedirects(self.client.post('/accounts/register/', self.registration), '/accounts/onboarding/1/')
        self.assertRedirects(self.client.get('/accounts/onboarding/4/'), '/accounts/onboarding/1/')
        settings = {'setting':'coaching', 'city':'Kolkata', 'coaching_address_line':'Asha Classes, 2nd floor'}
        self.assertContains(self.client.post('/accounts/onboarding/1/', {**settings,'coaching_address_line':''}),
                            'Enter the complete address')
        self.assertRedirects(self.client.post('/accounts/onboarding/1/',settings), '/accounts/onboarding/2/')
        page = self.client.get('/accounts/onboarding/2/')
        self.assertContains(page, 'Step 3 of 6')
        self.assertNotContains(page, 'type="file"')
        self.assertNotContains(page, 'Password recovery')
        self.assertRedirects(self.client.post('/accounts/onboarding/2/',self.contact), '/accounts/onboarding/3/')
        prefs = {'qualifications':'B.Sc.', 'extra_qualifications':'Physics', 'experience_years':2, 'languages':'both',
                 'subjects':['Mathematics'], 'student_count':22}
        self.assertRedirects(self.client.post('/accounts/onboarding/3/',prefs), '/accounts/onboarding/4/')
        self.assertRedirects(self.client.post('/accounts/onboarding/4/',{'price_per_hour':'750'}), '/payments/checkout/')
        self.assertRedirects(self.client.post('/payments/skip/'), '/accounts/profile/')
        tutor = User.objects.get(email=self.registration['email']).tutor_profile
        self.assertTrue(tutor.is_dummy)
        self.assertFalse(tutor.payment_completed)
        self.assertEqual(tutor.whatsapp_number, '+919876543210')
        self.assertIsNone(tutor.latitude)
        self.assertEqual(tutor.qualifications, 'B.Sc.; Physics')
        self.assertEqual(tutor.languages.count(), 2)
        self.assertEqual(self.client.get(f'/tutors/{tutor.pk}/').status_code, 404)
        self.assertContains(self.client.get('/accounts/profile/'), 'Asha Classes')
        self.assertRedirects(self.client.post('/accounts/onboarding/1/',{'setting':'home','city':'Pune'}), '/accounts/profile/')
        tutor.refresh_from_db()
        self.assertEqual(tutor.address,'Pune')
        self.assertEqual(tutor.coaching_address_line,'')
        self.assertIsNone(tutor.student_count)

    def test_international_phone_and_invalid_country_pair(self):
        field = PhoneField()
        self.assertEqual(field.clean(['GB', '020 7946 0958']), '+442079460958')
        self.assertEqual(field.widget.decompress('+442079460958'), ['GB', '2079460958'])
        with self.assertRaises(ValidationError):
            field.clean(['IN', '+442079460958'])

    def test_parent_can_register_without_tutor_fields(self):
        self.client.post('/accounts/register/', self.registration)
        self.assertRedirects(self.client.post('/accounts/onboarding/1/', {'setting':'parent'}), '/tutors/')
        user = User.objects.get(email=self.registration['email'])
        self.assertFalse(user.needs_role_selection)
        self.assertTrue(user.is_parent)
        self.assertRedirects(self.client.get('/accounts/onboarding/1/'), '/tutors/')

    def test_phone_signup_keeps_verified_number_and_separate_whatsapp(self):
        session = self.client.session
        session['verified_phone'] = '+919876500000'
        session.save()
        self.client.post('/accounts/phone/register/', {'full_name':'Tutor'})
        self.client.post('/accounts/onboarding/1/', {'setting':'home','city':'Delhi'})
        data = {**self.contact,'same_as_phone':'', 'whatsapp_number_0':'GB','whatsapp_number_1':'2079460958'}
        self.assertRedirects(self.client.post('/accounts/onboarding/2/', data), '/accounts/onboarding/3/')
        self.assertEqual(User.objects.get(phone_number='+919876500000').tutor_profile.whatsapp_number,'+442079460958')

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
