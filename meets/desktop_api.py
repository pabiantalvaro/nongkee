from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import SlotForm
from .models import Meet, UserProfile
from .timetable import BUILDINGS, initial_slot, next_class, room_options
from .views import active_meet, detail_context, meet_queryset

User = get_user_model()


def _profile_payload(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return {
        'name': profile.display_name or user.username,
        'email': user.email,
        'handle': user.username,
        'avatar': profile.avatar_url,
        'banner': profile.banner_url,
        'custom_status': profile.custom_status,
        'classes': profile.enrolled_classes or [],
        'interests': profile.interests or [],
        'next_class': next_class(profile.enrolled_classes or []),
    }


def _display_name(user):
    profile = getattr(user, 'profile', None)
    return (profile.display_name if profile and profile.display_name else None) or user.username


@require_GET
def state(request):
    """Shared JSON state endpoint for the Tkinter desktop client (nongkee-desktop)."""
    date, window = initial_slot()
    if request.GET:
        form = SlotForm(request.GET)
        building = request.GET.get('building', '')
        if not form.is_valid() or building not in dict(BUILDINGS + [('casual', 'Casual')]):
            return JsonResponse({'error': 'Pilih tanggal Senin–Sabtu dan slot yang valid.'}, status=400)
        return JsonResponse({
            'rooms': room_options(
                **form.cleaned_data,
                building=building,
                include_casual=request.GET.get('picker') == '1',
            )
        })

    user = request.user
    meets = []
    for meet in meet_queryset().filter(date__gte=timezone.localdate()):
        if not active_meet(meet):
            continue
        info = detail_context(meet, user)
        meets.append({
            'id': meet.pk,
            'title': meet.title,
            'topic': meet.get_topic_display(),
            'room': meet.room,
            'date': meet.date.isoformat(),
            'window': meet.window,
            'host': _display_name(meet.host),
            'is_host': info['is_host'],
            'mode': meet.join_mode,
            'status': info['member'].status if info['member'] else '',
            'attendees': [_display_name(meet.host)] + [_display_name(p.user) for p in info['attendees']],
            'requests': [{'id': p.pk, 'name': _display_name(p.user)} for p in info['pending']] if info['is_host'] else [],
        })

    return JsonResponse({
        'csrf': get_token(request),
        'user': _profile_payload(user) if user.is_authenticated else None,
        'google_enabled': False,
        'meets': meets,
        'date': date.isoformat(),
        'window': window,
        'windows': Meet.Window.values,
        'topics': Meet.Topic.values,
        'buildings': BUILDINGS,
    })


@require_POST
def account(request, action):
    """Account auth actions for Tkinter desktop client."""
    if action == 'logout':
        logout(request)
    elif action == 'login':
        form = AuthenticationForm(request, data=request.POST)
        if not form.is_valid():
            return JsonResponse({'error': form.errors.as_text()}, status=400)
        login(request, form.get_user())
    elif action == 'signup':
        form = UserCreationForm(request.POST)
        if not form.is_valid():
            return JsonResponse({'error': form.errors.as_text()}, status=400)
        user = form.save()
        UserProfile.objects.get_or_create(user=user, defaults={'display_name': user.username})
        login(request, user)
    else:
        return JsonResponse({'error': 'Unknown action'}, status=404)
    return JsonResponse({'csrf': get_token(request)})
