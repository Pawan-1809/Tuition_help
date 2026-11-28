"""
Tuition Connect — Root URL Configuration
"""

from django.contrib import admin
from django.conf import settings
from apps.accounts.views import profile_photo
from django.urls import path, include
from django.http import JsonResponse
from django.shortcuts import render


def health_check(request):
    """Simple health check endpoint for Docker."""
    return JsonResponse({'status': 'healthy', 'app': 'Tuition Connect'})


def home_view(request):
    """Landing page."""
    from apps.accounts.models import TutorProfile
    from django.contrib.auth import get_user_model
    User = get_user_model()
    
    total_tutors = 0
    total_users = 0
    
    try:
        total_tutors = TutorProfile.public().count()
        total_users = User.objects.filter(role='parent', is_active=True).count()
    except Exception:
        # Failsafe if hitting home_view during fresh deploy before tables exist
        pass

    context = {
        'registration_fee': settings.RAZORPAY_REGISTRATION_FEE,
        'total_tutors': total_tutors,
        'total_users': total_users,
    }
    return render(request, 'home.html', context)


urlpatterns = [
    path('media/profile_photos/<path:filename>', profile_photo, name='profile_photo'),
    # Home
    path('', home_view, name='home'),

    # Health check
    path('health/', health_check, name='health_check'),

    # Django Admin fallback
    path('django-admin/', admin.site.urls),

    # Authentication (allauth + custom)
    path('accounts/', include('apps.accounts.urls', namespace='accounts')),
    path('accounts/', include('allauth.urls')),

    # Tutors directory
    path('tutors/', include('apps.tutors.urls', namespace='tutors')),

    # Payments
    path('payments/', include('apps.payments.urls', namespace='payments')),

    # Dashboard moved to /admin/
    path('admin/', include('apps.dashboard.urls', namespace='dashboard')),

    # Chat
    path('chat/', include('apps.chat.urls', namespace='chat')),
]

# Admin site customization
admin.site.site_header = 'Tuition Connect Administration'
admin.site.site_title = 'Tuition Connect Admin'
admin.site.index_title = 'Dashboard'
