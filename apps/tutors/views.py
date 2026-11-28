# Views aur business logic idhar hai bhai

"""
Tutors Views
=============
Tutor directory, search, filter, and detail views.
"""

import math
from django.db.models import Case, F, FloatField, When
from django.db.models.functions import ACos, Cos, Greatest, Least, Radians, Sin
from apps.accounts.contact_fields import LANGUAGES
from apps.accounts.places import coordinates
from django.shortcuts import render, get_object_or_404
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import redirect
from django.db.models import Avg

from apps.accounts.models import TutorProfile
from .models import Subject, Review
from .filters import TutorDirectoryFilter


def directory_view(request):
    queryset = TutorProfile.public().select_related('user').prefetch_related('subjects', 'languages')
    filter_params = request.GET.copy()
    legacy_language = filter_params.get('language', '')
    if legacy_language.isdecimal() and len(legacy_language) < 19:
        from .models import Language
        code = Language.objects.filter(pk=legacy_language, code__in=('hi', 'en')).values_list('code', flat=True).first()
        if code:
            filter_params['language'] = code
    if filter_params.get('sort_by') == 'distance':
        filter_params.pop('sort_by')
    tutor_filter = TutorDirectoryFilter(filter_params, queryset=queryset)
    queryset = tutor_filter.qs
    sort = request.GET.get('sort_by', '')
    point = coordinates(request.GET.get('lat'), request.GET.get('lng'))
    radius = request.GET.get('distance')
    if point and (sort == 'distance' or radius):
        lat, lon = map(math.radians, point)
        cosine = (math.sin(lat) * Sin(Radians('latitude')) +
                  math.cos(lat) * Cos(Radians('latitude')) * Cos(Radians('longitude') - lon))
        km = 6371.0 * ACos(Least(1.0, Greatest(-1.0, cosine)))
        queryset = queryset.annotate(distance_km=Case(
            When(latitude__range=(-90, 90), longitude__range=(-180, 180), then=km), output_field=FloatField()))
        if radius:
            try:
                limit = float(radius)
                if math.isfinite(limit) and limit >= 0:
                    queryset = queryset.filter(distance_km__lte=limit)
            except ValueError:
                pass
        if sort == 'distance':
            queryset = queryset.order_by(F('distance_km').asc(nulls_last=True), 'pk')
    elif sort == 'distance':
        messages.info(request, 'Choose Nearest first and allow location access to sort by distance.')
    if sort in ('price', '-price'):
        queryset = queryset.order_by(sort.replace('price', 'price_per_hour'), 'pk')
    paginator = Paginator(queryset, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    context = {'page_obj': page_obj, 'total_results': paginator.count, 'query_string': params.urlencode(),
               'subjects': Subject.objects.filter(is_active=True), 'languages': LANGUAGES,
               'teaching_methods': TutorProfile.TeachingMethod.choices, 'grades': TutorProfile.GradeLevel.choices,
               'prices': TutorDirectoryFilter.PRICE_RANGE_CHOICES, 'show_distance': sort == 'distance' and point}

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'tutors/partials/tutor_cards.html', context)

    return render(request, 'tutors/directory.html', context)


def tutor_detail_view(request, pk):
    """Detailed view of a single tutor profile."""
    tutor = get_object_or_404(
        TutorProfile.public().select_related('user').prefetch_related('subjects', 'languages'),
        pk=pk,
    )

    related_tutors = TutorProfile.public().filter(
        subjects__in=tutor.subjects.all()
    ).exclude(pk=tutor.pk).distinct()[:4]

    reviews = Review.objects.filter(tutor=tutor)
    avg_rating = reviews.aggregate(Avg('rating'))['rating__avg'] or 0

    user_review = None
    if request.user.is_authenticated and request.user.is_parent:
        user_review = Review.objects.filter(tutor=tutor, parent=request.user).first()

    context = {
        'tutor': tutor,
        'related_tutors': related_tutors,
        'reviews': reviews,
        'avg_rating': round(avg_rating, 1),
        'user_review': user_review,
    }
    return render(request, 'tutors/tutor_detail.html', context)


@login_required
def submit_review(request, pk):
    if request.method == 'POST':
        if not request.user.is_parent:
            messages.error(request, 'Only parents can submit reviews.')
            return redirect('tutors:detail', pk=pk)

        tutor = get_object_or_404(TutorProfile.public(), pk=pk)
        rating = request.POST.get('rating')
        comment = request.POST.get('comment', '')

        if not rating or not str(rating).isdigit() or not (1 <= int(rating) <= 5):
            messages.error(request, 'Please provide a valid 1 to 5 star rating.')
            return redirect('tutors:detail', pk=pk)

        review, created = Review.objects.update_or_create(
            tutor=tutor,
            parent=request.user,
            defaults={'rating': int(rating), 'comment': comment}
        )

        if created:
            messages.success(request, 'Review submitted successfully!')
        else:
            messages.success(request, 'Review updated successfully!')

    return redirect('tutors:detail', pk=pk)


def tutor_search_api(request):
    """
    JSON API endpoint for live search/autocomplete.
    Returns tutor names and subjects matching the query.
    """
    query = request.GET.get('q', '').strip()
    if len(query) < 2:
        return JsonResponse({'results': []})

    tutors = TutorProfile.public().filter(
        user__full_name__icontains=query
    ).select_related('user').values(
        'pk', 'user__full_name', 'price_per_hour', 'teaching_method'
    )[:10]

    results = [{
        'id': t['pk'],
        'name': t['user__full_name'],
        'price': str(t['price_per_hour']),
        'method': t['teaching_method'],
    } for t in tutors]

    return JsonResponse({'results': results})
