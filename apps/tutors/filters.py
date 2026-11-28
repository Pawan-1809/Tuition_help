"""
Tutor Filters
==============
django-filter integration for advanced tutor directory filtering.
"""

import django_filters
from django.db.models import Q
from apps.accounts.models import TutorProfile
from .models import Subject
from apps.accounts.contact_fields import LANGUAGES


class TutorDirectoryFilter(django_filters.FilterSet):
    """Advanced filter for the tutor directory."""

    PRICE_RANGE_CHOICES = (
        ('300-600', '₹300-600/month'),
        ('600-1000', '₹600-1000/month'),
        ('1000-1500', '₹1000-1500/month'),
        ('1500+', '₹1500+/month'),
    )

    price_range = django_filters.ChoiceFilter(
        method='filter_price_range',
        choices=PRICE_RANGE_CHOICES,
        label='Price Range',
        empty_label='Any Price'
    )

    grade_level = django_filters.ChoiceFilter(
        choices=TutorProfile.GradeLevel.choices,
        label='Grade Level',
        method='filter_grade_level',
        empty_label='All Levels'
    )

    # Price range
    min_price = django_filters.NumberFilter(
        field_name='price_per_hour',
        lookup_expr='gte',
        label='Min Price (₹)',
    )
    max_price = django_filters.NumberFilter(
        field_name='price_per_hour',
        lookup_expr='lte',
        label='Max Price (₹)',
    )

    # Subject
    subject = django_filters.ModelMultipleChoiceFilter(
        field_name='subjects',
        queryset=Subject.objects.filter(is_active=True),
        label='Subjects',
    )

    # Language
    language = django_filters.ChoiceFilter(choices=LANGUAGES, method='filter_language')

    def filter_language(self, queryset, name, value):
        if value == 'both':
            return queryset.filter(languages__code='hi').filter(languages__code='en')
        return queryset.filter(languages__code=value)

    # Teaching method
    teaching_method = django_filters.ChoiceFilter(
        choices=TutorProfile.TeachingMethod.choices,
        label='Teaching Method',
    )

    # Gender
    gender = django_filters.ChoiceFilter(
        choices=TutorProfile.Gender.choices,
        label='Gender',
    )

    # Experience
    min_experience = django_filters.NumberFilter(
        field_name='experience_years',
        lookup_expr='gte',
        label='Min Experience (years)',
    )

    # Search (name, bio, qualifications)
    search = django_filters.CharFilter(
        method='filter_search',
        label='Search',
    )

    # Sort
    sort_by = django_filters.OrderingFilter(
        fields=(
            ('price_per_hour', 'price'),
            ('experience_years', 'experience'),
            ('created_at', 'newest'),
            ('user__full_name', 'name'),
        ),
        label='Sort By',
    )

    class Meta:
        model = TutorProfile
        fields = []

    def filter_grade_level(self, queryset, name, value):
        return queryset.filter(grade_level__in=(value, TutorProfile.GradeLevel.ALL))

    def filter_price_range(self, queryset, name, value):
        if value == '300-600':
            return queryset.filter(price_per_hour__gte=300, price_per_hour__lte=600)
        elif value == '600-1000':
            return queryset.filter(price_per_hour__gte=600, price_per_hour__lte=1000)
        elif value == '1000-1500':
            return queryset.filter(price_per_hour__gte=1000, price_per_hour__lte=1500)
        elif value == '1500+':
            return queryset.filter(price_per_hour__gte=1500)
        return queryset

    def filter_search(self, queryset, name, value):
        """Full-text search across name, bio, and qualifications."""
        if value:
            return queryset.filter(
                Q(user__full_name__icontains=value) |
                Q(bio__icontains=value) |
                Q(qualifications__icontains=value) |
                Q(subjects__name__icontains=value) |
                Q(teaching_method__in=[key for key, label in TutorProfile.TeachingMethod.choices if value.casefold() in label.casefold()])
            ).distinct()
        return queryset
