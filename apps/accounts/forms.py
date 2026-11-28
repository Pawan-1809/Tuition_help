"""
Account Forms
==============
Registration, login, and multi-step onboarding forms.
"""

import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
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
            'placeholder': 'your@email.com',
        }),
    )
    password = forms.CharField(
        label='Password',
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


class RoleSelectionForm(forms.Form):
    """Registration details shared by email, mobile and Google sign-up."""
    place = PlaceField(label='Your locality', required=False,
                       help_text='Search or use GPS. You can finish this later. Tutors should choose a public teaching area.')
    postal_code = forms.RegexField(r'^[A-Za-z0-9][A-Za-z0-9 -]{0,11}$', max_length=12, required=False,
                                  label='PIN / postal code (optional)', widget=forms.TextInput(attrs={
                                      **NEUMORPHIC_INPUT, 'autocomplete': 'postal-code', 'placeholder': 'e.g. 700064'}))
    is_dummy = forms.BooleanField(required=False, label='Create a private dummy tutor ID')
    role = forms.ChoiceField(
        choices=[
            ('tutor', 'I am a Tutor'),
            ('parent', 'I am a Parent/Student'),
        ],
        widget=forms.RadioSelect(attrs={'class': 'neu-radio'}),
    )


    def clean_postal_code(self):
        code = self.cleaned_data['postal_code'].strip().upper()
        region = self.data.get('phone_number_0') or self.initial.get('phone_region')
        if code and region == 'IN' and not re.fullmatch(r'[1-9][0-9]{5}', code):
            raise forms.ValidationError('Enter a six-digit Indian PIN code.')
        return code


class SocialRoleForm(RoleSelectionForm):
    phone_number = PhoneField(label='Mobile number')

    def clean_phone_number(self):
        number = self.cleaned_data['phone_number']
        if User.objects.filter(phone_number=number).exists():
            raise forms.ValidationError('This number already belongs to an account.')
        return number


class UserRegistrationForm(forms.ModelForm):
    """Email-based registration form."""
    email = forms.EmailField(widget=forms.EmailInput(attrs={**NEUMORPHIC_INPUT, 'autocomplete': 'email'}))
    phone_number = PhoneField(label='Mobile number')
    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            **NEUMORPHIC_INPUT,
            'placeholder': 'Create a strong password', 'autocomplete': 'new-password',
        }),
    )
    password2 = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={
            **NEUMORPHIC_INPUT,
            'placeholder': 'Confirm your password', 'autocomplete': 'new-password',
        }),
    )

    class Meta:
        model = User
        fields = ['full_name', 'email', 'phone_number']
        widgets = {
            'full_name': forms.TextInput(attrs={
                **NEUMORPHIC_INPUT,
                'placeholder': 'Your full name',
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
        p1, p2 = cleaned_data.get('password1'), cleaned_data.get('password2')
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError('Passwords do not match.')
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

class TutorStep1Form(forms.ModelForm):
    """Step 1: Personal Information."""

    whatsapp_number = PhoneField(label='WhatsApp number', required=False)
    age = forms.IntegerField(min_value=18, max_value=80, widget=forms.NumberInput(attrs=NEUMORPHIC_INPUT))
    gender = forms.ChoiceField(choices=TutorProfile.Gender.choices, widget=forms.Select(attrs=NEUMORPHIC_SELECT))

    class Meta:
        model = TutorProfile
        fields = ['whatsapp_number', 'age', 'gender', 'profile_photo']
        widgets = {
            'profile_photo': forms.ClearableFileInput(attrs={
                'class': 'neu-file-input',
                'accept': 'image/*',
            }),
        }


class TutorStep2Form(forms.ModelForm):
    """Step 2: Qualifications & Experience."""
    qualifications = forms.CharField(max_length=3000, widget=forms.Textarea(attrs=NEUMORPHIC_TEXTAREA))


    class Meta:
        model = TutorProfile
        fields = ['qualifications', 'experience_years', 'bio']
        widgets = {
            'qualifications': forms.Textarea(attrs={
                **NEUMORPHIC_TEXTAREA,
                'placeholder': 'e.g., B.Ed, M.Sc Mathematics, IIT Graduate...',
            }),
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


class ProfileLocationForm(forms.ModelForm):
    place = PlaceField(label='Teaching locality', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial['place'] = initial_place(self.instance)

    def save(self, commit=True):
        apply_place(self.instance, self.cleaned_data['place'])
        return super().save(commit=commit)


class TutorStep3Form(ProfileLocationForm):
    teaching_method = forms.ChoiceField(label='Teaching setting', choices=[('', 'Choose a setting')] + TutorProfile.TeachingMethod.choices,
                                       widget=forms.Select(attrs={'class': 'neu-input'}))
    student_count = forms.IntegerField(label='Number of students at your coaching centre', min_value=1, max_value=100000,
                                       required=False, widget=forms.NumberInput(attrs=NEUMORPHIC_INPUT))
    place = PlaceField(label='Teaching locality', help_text='Choose an area you teach in. This address appears on your public profile.')
    languages = TeachingLanguageField(label='Teaching language')

    class Meta:
        model = TutorProfile
        fields = ['teaching_method', 'place', 'student_count', 'grade_level', 'subjects', 'languages']
        widgets = {
            'grade_level': forms.Select(attrs=NEUMORPHIC_SELECT),
            'subjects': forms.SelectMultiple(attrs={**NEUMORPHIC_SELECT_MULTIPLE, 'data-tags': 'true'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.grade_level == 'college':
            self.fields['grade_level'].choices = [('', 'Choose a grade')] + TutorProfile.GradeLevel.choices
            self.initial['grade_level'] = ''
        self.fields['subjects'].required = True
        self.fields['subjects'].queryset = self.fields['subjects'].queryset.filter(is_active=True)
        self.fields['subjects'].label = 'Subjects (select or add)'


    def clean(self):
        data = super().clean()
        if data.get('teaching_method') == TutorProfile.TeachingMethod.COACHING:
            if not data.get('student_count'):
                self.add_error('student_count', 'Enter the number of students at your coaching centre.')
        else:
            data['student_count'] = None
        return data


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
