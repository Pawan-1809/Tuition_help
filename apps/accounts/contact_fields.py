"""Reusable telephone, language and verified place inputs."""
from functools import lru_cache

import phonenumbers
from babel import Locale
from django import forms
from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError

from apps.tutors.models import Language


@lru_cache(maxsize=1)
def country_choices():
    names = Locale('en').territories
    regions = sorted(phonenumbers.SUPPORTED_REGIONS, key=lambda r: names.get(r, r))
    return [(r, f"{names.get(r, r)} (+{phonenumbers.country_code_for_region(r)})") for r in regions]


class PhoneWidget(forms.MultiWidget):
    template_name = 'django/forms/widgets/multiwidget.html'

    def __init__(self):
        super().__init__([
            forms.Select(choices=country_choices(), attrs={'class': 'neu-select country-select', 'aria-label': 'Country and calling code'}),
            forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel-national', 'class': 'neu-input',
                                   'aria-label': 'National phone number', 'placeholder': 'Phone number'}),
        ])

    def decompress(self, value):
        if value:
            try:
                number = phonenumbers.parse(value, 'IN')
                region = phonenumbers.region_code_for_number(number)
                return [region or 'IN', phonenumbers.national_significant_number(number)]
            except phonenumbers.NumberParseException:
                pass
        return ['IN', value or '']


class PhoneField(forms.MultiValueField):
    def __init__(self, **kwargs):
        fields = [forms.ChoiceField(choices=country_choices()), forms.CharField(max_length=32, required=False)]
        super().__init__(fields=fields, widget=PhoneWidget(), require_all_fields=False, **kwargs)

    def compress(self, values):
        if not values or not values[1]:
            if self.required:
                raise ValidationError('Enter your phone number.')
            return None
        region, raw = values
        try:
            parsed = phonenumbers.parse(raw, region)
            if not parsed.extension and phonenumbers.is_valid_number_for_region(parsed, region):
                return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        except phonenumbers.NumberParseException:
            pass
        raise ValidationError('Enter a valid number for the selected country.')


LANGUAGES = [('hi', 'Hindi'), ('en', 'English'), ('both', 'Hindi and English')]


class TeachingLanguageField(forms.ChoiceField):
    def __init__(self, **kwargs):
        super().__init__(choices=[('', 'Choose language')] + LANGUAGES,
                         widget=forms.Select(attrs={'class': 'neu-select'}), **kwargs)

    def prepare_value(self, value):
        if isinstance(value, (tuple, list)):
            codes = {lang.code for lang in value if isinstance(lang, Language)}
            if {'hi', 'en'} <= codes:
                return 'both'
            return next((code for code in ('hi', 'en') if code in codes), '')
        return value

    def clean(self, value):
        selected = super().clean(value)
        codes = ['hi', 'en'] if selected == 'both' else [selected]
        return Language.objects.filter(code__in=codes)


class PlaceWidget(forms.MultiWidget):
    template_name = 'accounts/widgets/place.html'

    def __init__(self):
        super().__init__([
            forms.TextInput(attrs={'class': 'neu-input place-query', 'autocomplete': 'off',
                                   'aria-label': 'Search locality, city or PIN code', 'placeholder': 'Locality, city or PIN code'}),
            forms.HiddenInput(),
        ])

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context['widget']['geoapify'] = bool(settings.GEOAPIFY_API_KEY)
        return context

    def decompress(self, value):
        return [value or '', '']


class PlaceField(forms.MultiValueField):
    def __init__(self, **kwargs):
        super().__init__(fields=[forms.CharField(max_length=500), forms.CharField(max_length=2000)],
                         widget=PlaceWidget(), error_messages={'required': 'Choose an address suggestion or use current location.'}, **kwargs)

    def compress(self, values):
        if not values:
            return None
        try:
            place = signing.loads(values[1], salt='tuition.place')
            if place['label'] == values[0]:
                return place
        except signing.BadSignature:
            pass
        raise ValidationError('Select an address suggestion or use your current location.')


def initial_place(profile):
    if profile.address and profile.latitude is not None and profile.longitude is not None:
        place = {'label': profile.address, 'lat': profile.latitude, 'lon': profile.longitude}
        return [profile.address, signing.dumps(place, salt='tuition.place', compress=True)]
    return [profile.address or '', '']


def apply_place(profile, place):
    profile.address = place['label'] if place else ''
    profile.latitude = place['lat'] if place else None
    profile.longitude = place['lon'] if place else None
