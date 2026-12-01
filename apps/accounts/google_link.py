from allauth.account.internal.flows.login import record_authentication
from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.helpers import complete_social_login
from django import forms
from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods


class ConfirmLinkForm(forms.Form):
    password = forms.CharField(label='Current Tuition Connect password', strip=False,
                               widget=forms.PasswordInput(attrs={'class': 'neu-input', 'autocomplete': 'current-password'}))


@never_cache
@sensitive_post_parameters('password')
@require_http_methods(['GET', 'POST'])
def confirm_google_link(request):
    pending = request.session.get('pending_google_link')
    if not pending or pending['expires'] < timezone.now().timestamp():
        request.session.pop('pending_google_link', None)
        messages.info(request, 'Choose Continue with Google to start a fresh sign-in.')
        return redirect('accounts:login')
    form = ConfirmLinkForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        user = authenticate(request, username=pending['email'], password=form.cleaned_data['password'])
        if user and user.pk == pending['user_id']:
            request.session.pop('pending_google_link')
            login(request, user)
            record_authentication(request, user, method='password')
            provider = get_adapter().get_provider(request, 'google')
            identity = provider.sociallogin_from_response(request, {
                'sub': pending['sub'], 'email': pending['email'], 'email_verified': True,
            })
            identity.state = {'process': 'connect', 'next': reverse('accounts:redirect_after_login')}
            return complete_social_login(request, identity)
        form.add_error('password', 'Enter the current password for this Tuition Connect account.')
    return render(request, 'accounts/confirm_google_link.html', {'form': form, 'email': pending['email']})
