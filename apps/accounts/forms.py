"""
Account Forms
==============
Registration, login, and multi-step onboarding forms.
"""

from io import BytesIO
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError
from .contact_fields import PhoneField, PlaceField, TeachingLanguageField, initial_place, apply_place
from .models import TutorProfile, ParentProfile

User = get_user_model()


# ── Neumorphic form widget attrs ──────────────────────
NEUMORPHIC_INPUT = {
    'class': 'neu-input',
    'autocomplete': 'off',
}

NEUMORPHIC_SELECT = {
    'class': 'neu-select',
}

NEUMORPHIC_TEXTAREA = {
    'class': 'neu-textarea',
    'rows': 4,
}

NEUMORPHIC_SELECT_MULTIPLE = {
    'class': 'neu-select-multiple',
}


class PhoneLoginForm(forms.Form):
    """Step 1: Enter phone number to receive OTP."""
    phone_number = PhoneField(label='Mobile number')


class LoginForm(forms.Form):
    """Login with Email and Password."""
    login = forms.CharField(
        label='Email Address',
        widget=forms.TextInput(attrs={
            **NEUMORPHIC_INPUT,
            'placeholder': 'your@email.com', 'autocomplete': 'username',
        }),
    )
    password = forms.CharField(
        label='Password', strip=False,
        widget=forms.PasswordInput(attrs={
            **NEUMORPHIC_INPUT,
            'placeholder': 'Your password', 'autocomplete': 'current-password',
        }),
    )


class OTPVerifyForm(forms.Form):
    """Step 2: Verify OTP sent to phone."""
    otp = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            **NEUMORPHIC_INPUT,
            'placeholder': '● ● ● ● ● ●',
            'id': 'otp-input',
            'inputmode': 'numeric',
            'pattern': '[0-9]{6}',
            'maxlength': '6',
        }),
    )


class UserRegistrationForm(forms.ModelForm):
    """Email-based registration form."""
    email = forms.EmailField(widget=forms.EmailInput(attrs={**NEUMORPHIC_INPUT, 'autocomplete': 'email'}))
    password1 = forms.CharField(
        label='Password', strip=False,
        widget=forms.PasswordInput(attrs={
            **NEUMORPHIC_INPUT,
            'placeholder': 'Create a strong password', 'autocomplete': 'new-password',
        }),
    )
    class Meta:
        model = User
        fields = ['full_name', 'email']
        widgets = {
            'full_name': forms.TextInput(attrs={
                **NEUMORPHIC_INPUT,
                'placeholder': 'Your full name', 'autocomplete': 'name',
            }),
            'email': forms.EmailInput(attrs={
                **NEUMORPHIC_INPUT,
                'placeholder': 'your@email.com',
            }),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        self.instance.full_name = cleaned_data.get('full_name', '')
        self.instance.email = cleaned_data.get('email', '')
        p1 = cleaned_data.get('password1')
        if p1:
            validate_password(p1, self.instance)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
        return user


# ── Tutor Onboarding Steps ────────────────────────────

QUALIFICATION_CHOICES = [
    ('', 'Select your qualification'),
    ('Matric / Class 10', 'Matric / Class 10 (SSLC / CBSE / ICSE)'),
    ('Intermediate / Class 12', 'Intermediate / Class 12 (HSC)'),
    ('Diploma', 'Diploma'),
    ('B.A.', 'B.A. (Bachelor of Arts)'),
    ('B.Sc.', 'B.Sc. (Bachelor of Science)'),
    ('B.Com.', 'B.Com. (Bachelor of Commerce)'),
    ('BBA', 'BBA (Bachelor of Business Administration)'),
    ('BCA', 'BCA (Bachelor of Computer Applications)'),
    ('B.Tech / B.E.', 'B.Tech / B.E. (Engineering)'),
    ('B.Ed.', 'B.Ed. (Bachelor of Education)'),
    ('Graduated (Other)', 'Graduated (Other)'),
    ('M.A.', 'M.A. (Master of Arts)'),
    ('M.Sc.', 'M.Sc. (Master of Science)'),
    ('M.Com.', 'M.Com. (Master of Commerce)'),
    ('MBA', 'MBA (Master of Business Administration)'),
    ('MCA', 'MCA (Master of Computer Applications)'),
    ('M.Tech / M.E.', 'M.Tech / M.E. (Engineering)'),
    ('M.Ed.', 'M.Ed. (Master of Education)'),
    ('Masters (Other)', 'Masters (Other)'),
    ('Ph.D.', 'Ph.D. (Doctorate)'),
    ('Post Doctoral', 'Post Doctoral'),
    ('Other', 'Other'),
]

_QUALIFICATION_ALIASES = {
    'matric': 'Matric / Class 10',
    '10th': 'Matric / Class 10',
    '12th': 'Intermediate / Class 12',
    'ba': 'B.A.',
    'bsc': 'B.Sc.',
    'bcom': 'B.Com.',
    'btech': 'B.Tech / B.E.',
    'be': 'B.Tech / B.E.',
    'bed': 'B.Ed.',
    'ma': 'M.A.',
    'msc': 'M.Sc.',
    'mcom': 'M.Com.',
    'mtech': 'M.Tech / M.E.',
    'me': 'M.Tech / M.E.',
    'med': 'M.Ed.',
    'phd': 'Ph.D.',
    'graduated': 'Graduated (Other)',
    'masters': 'Masters (Other)',
}


class ProfilePhotoForm(forms.ModelForm):
    class Meta:
        model = TutorProfile
        fields = ['profile_photo']
        widgets = {'profile_photo': forms.ClearableFileInput(attrs={'class': 'neu-file-input', 'accept': 'image/*'})}

    def clean_profile_photo(self):
        photo = self.cleaned_data.get('profile_photo')
        if not isinstance(photo, UploadedFile):
            return photo
        if not getattr(settings, 'PHOTO_UPLOADS_ENABLED', True):
            raise forms.ValidationError('Photo storage is being connected. Remove the upload to continue with your initial.')
        try:
            with Image.open(photo) as original:
                if photo.size > 12 * 1024 * 1024 or original.width * original.height > 25_000_000:
                    raise forms.ValidationError('Choose a photo under 12 MB and 25 megapixels.')
                original.thumbnail((800, 800), Image.Resampling.LANCZOS)
                pixels = ImageOps.exif_transpose(original).convert('RGB')
                encoded = BytesIO()
                pixels.save(encoded, format='WEBP', quality=82, exif=b'', icc_profile=b'')
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise forms.ValidationError('Choose a readable photo, such as a JPEG, PNG or WebP.')
        return ContentFile(encoded.getvalue(), name=f'{uuid4().hex}.webp')

class TeachingLocationForm(forms.Form):
    setting = forms.ChoiceField(label='How will you use Tuition Connect?', widget=forms.RadioSelect,
                                choices=[('home', 'Home tutor'), ('coaching', 'Coaching teacher'), ('parent', 'Find a tutor')])
    city = forms.CharField(label='Teaching city', max_length=120, required=False,
                           widget=forms.TextInput(attrs={**NEUMORPHIC_INPUT, 'autocomplete': 'address-level2', 'placeholder': 'e.g. Kolkata'}))
    coaching_address_line = forms.CharField(label='Complete coaching address', max_length=180, required=False,
        widget=forms.Textarea(attrs={**NEUMORPHIC_TEXTAREA, 'rows': 2, 'autocomplete': 'street-address',
                                     'placeholder': 'Building, street, locality and PIN code'}))

    def __init__(self, *args, allow_parent=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not allow_parent:
            self.fields['setting'].choices = TutorProfile.TeachingMethod.choices

    def clean(self):
        data = super().clean()
        setting = data.get('setting')
        if setting in ('home', 'coaching') and not data.get('city'):
            self.add_error('city', 'Enter the city where you teach.')
        if setting == 'coaching' and not data.get('coaching_address_line'):
            self.add_error('coaching_address_line', 'Enter the complete address of your coaching centre.')
        return data


class TutorContactForm(forms.ModelForm):
    phone_number = PhoneField(label='Mobile number')
    whatsapp_number = PhoneField(label='WhatsApp number', required=False)
    same_as_phone = forms.BooleanField(label='Same as mobile number', required=False)
    age = forms.IntegerField(min_value=18, max_value=80, widget=forms.NumberInput(attrs=NEUMORPHIC_INPUT))
    gender = forms.ChoiceField(choices=TutorProfile.Gender.choices, widget=forms.Select(attrs=NEUMORPHIC_SELECT))

    class Meta:
        model = TutorProfile
        fields = ['age', 'gender', 'grade_level', 'whatsapp_number']
        widgets = {'grade_level': forms.Select(attrs=NEUMORPHIC_SELECT)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance.user
        self.initial.update(phone_number=user.phone_number, same_as_phone=bool(user.phone_number and user.phone_number == self.instance.whatsapp_number))
        self.fields['phone_number'].disabled = bool(user.phone_number and (user.auth_provider == 'phone' or user.verified_recovery_phone))
        if self.is_bound and self['same_as_phone'].value():
            self.fields['whatsapp_number'].disabled = True

    def clean_phone_number(self):
        number = self.cleaned_data['phone_number']
        if User.objects.filter(phone_number=number).exclude(pk=self.instance.user_id).exists():
            raise forms.ValidationError('This mobile number is already linked to an account.')
        return number

    def clean(self):
        data = super().clean()
        if data.get('same_as_phone'):
            data['whatsapp_number'] = data.get('phone_number')
        return data


class TutorStep2Form(forms.ModelForm):
    """Step 2: Qualifications & Experience."""
    qualifications = forms.ChoiceField(
        label='Highest Qualification',
        choices=QUALIFICATION_CHOICES,
        widget=forms.Select(attrs=NEUMORPHIC_SELECT),
    )
    extra_qualifications = forms.CharField(
        label='Specialization / Additional Certifications (optional)',
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={
            **NEUMORPHIC_TEXTAREA,
            'rows': 3,
            'placeholder': 'e.g., Mathematics Honours, B.Ed., University of Calcutta, NET qualified...',
        }),
    )

    class Meta:
        model = TutorProfile
        fields = ['qualifications', 'experience_years', 'bio']
        widgets = {
            'experience_years': forms.NumberInput(attrs={
                **NEUMORPHIC_INPUT,
                'placeholder': 'Years of teaching experience',
                'min': '0',
            }),
            'bio': forms.Textarea(attrs={
                **NEUMORPHIC_TEXTAREA,
                'placeholder': 'Tell parents about yourself and your teaching style...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        existing = (self.instance.qualifications or '').strip()
        if existing:
            head, _, details = existing.partition('; ')
            choice = _QUALIFICATION_ALIASES.get(head.lower().replace('.', '').strip(), head)
            if choice not in dict(QUALIFICATION_CHOICES):
                self.fields['qualifications'].choices = [*QUALIFICATION_CHOICES, (choice, choice)]
            self.initial.update(qualifications=choice, extra_qualifications=details)

    def clean(self):
        cleaned_data = super().clean()
        base = (cleaned_data.get('qualifications') or '').strip()
        extra = (cleaned_data.get('extra_qualifications') or '').strip()
        if base:
            cleaned_data['qualifications'] = f'{base}; {extra}' if extra else base
        return cleaned_data


class ProfileLocationForm(forms.ModelForm):
    place = PlaceField(label='Teaching locality', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial['place'] = initial_place(self.instance)

    def save(self, commit=True):
        apply_place(self.instance, self.cleaned_data['place'])
        return super().save(commit=commit)


class TeachingDetailsForm(TutorStep2Form):
    student_count = forms.IntegerField(label='Students at your coaching centre', min_value=1, max_value=100000,
                                       required=False, widget=forms.NumberInput(attrs=NEUMORPHIC_INPUT))
    languages = TeachingLanguageField(label='Teaching language')

    class Meta(TutorStep2Form.Meta):
        fields = ['qualifications', 'extra_qualifications', 'experience_years',
                  'subjects', 'languages', 'student_count', 'bio']
        widgets = {**TutorStep2Form.Meta.widgets, 'grade_level': forms.Select(attrs=NEUMORPHIC_SELECT),
                   'subjects': forms.SelectMultiple(attrs={**NEUMORPHIC_SELECT_MULTIPLE, 'data-tags': 'true'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['subjects'].required = True
        self.fields['subjects'].queryset = self.fields['subjects'].queryset.filter(is_active=True)
        self.fields['subjects'].label = 'Subjects'
        if self.instance.teaching_method == 'coaching':
            self.fields['student_count'].required = True
        else:
            del self.fields['student_count']


class TutorStep4Form(forms.ModelForm):
    """Step 4: Pricing."""
    price_per_hour = forms.DecimalField(label='Monthly tuition fee (₹)', min_value=100, max_digits=8, decimal_places=2,
                                        widget=forms.NumberInput(attrs=NEUMORPHIC_INPUT))


    class Meta:
        model = TutorProfile
        fields = ['price_per_hour']


class ParentProfileForm(ProfileLocationForm):
    place = PlaceField(label='Locality', required=False)
    preferred_languages = TeachingLanguageField(label='Preferred teaching language', required=False)

    class Meta:
        model = ParentProfile
        fields = ['place', 'children_count', 'preferred_subjects', 'preferred_languages']
        widgets = {
            'children_count': forms.NumberInput(attrs={
                **NEUMORPHIC_INPUT,
                'placeholder': 'Number of children',
                'min': '1',
            }),
            'preferred_subjects': forms.SelectMultiple(attrs=NEUMORPHIC_SELECT_MULTIPLE),
        }
