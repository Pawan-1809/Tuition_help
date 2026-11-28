# URLs ki routing yahan par hai

"""
Account URL Configuration
"""

from django.urls import path
from . import views, places, recovery

app_name = 'accounts'

urlpatterns = [
    path('places/', places.place_search, name='places'),

    path('login/', views.login_view, name='login'),
    path('signup/', views.register_view, name='signup'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),

    path('phone/login/', views.phone_login_view, name='phone_login'),
    path('phone/verify/', views.verify_otp_view, name='verify_otp'),
    path('phone/register/', views.phone_register_view, name='phone_register'),
    path('password/reset/', recovery.start_reset, name='start_reset'),
    path('password/reset/verify/', recovery.confirm_phone, {'purpose': recovery.RESET}, name='reset_confirm'),
    path('recovery/mobile/', recovery.enroll_phone, name='enroll_phone'),
    path('recovery/mobile/verify/', recovery.confirm_phone, {'purpose': recovery.ENROLL}, name='enroll_confirm'),

    path('redirect/', views.redirect_after_login, name='redirect_after_login'),

    path('choose-role/', views.social_signup_view, name='social_signup'),

    path('onboarding/<int:step>/', views.onboarding_view, name='onboarding'),

    path('profile/', views.profile_view, name='profile'),

    path('delete/', views.delete_account_view, name='delete_account'),
]
