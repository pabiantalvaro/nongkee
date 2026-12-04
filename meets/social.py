from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import FriendRequest, Meet, Participation, StudentProfile
from .profiles import StudentForm, catalogue, contact_data, next_class, photo_url, profile_data, profile_for
from .timetable import get_user_status
from .views import active_meet, create_modal_context

SSO_MESSAGE = "SSO UI belum terhubung. Status mahasiswa Anda masih Belum terverifikasi."


def wants_json(request):
    return request.headers.get("Accept") == "application/json"


def name(user):
    return user.first_name or user.username.split("@")[0]


def _active_meets_by_user(user_ids):
    """Map user_id to their earliest active Meet summary for accepted friends."""
    if not user_ids:
        return {}
    today = timezone.localdate()
    joined_prefetch = Prefetch(
        "participants",
        queryset=Participation.objects.filter(status=Participation.Status.JOINED, user_id__in=user_ids),
    )
    meets = (
        Meet.objects.filter(date__gte=today)
        .filter(Q(host_id__in=user_ids) | Q(participants__user_id__in=user_ids, participants__status=Participation.Status.JOINED))
        .prefetch_related(joined_prefetch)
        .distinct()
    )
    by_user = {}
    for meet in meets:
        if not active_meet(meet):
            continue
        summary = {
            "id": meet.pk,
            "title": meet.title,
            "room": meet.room,
            "date": meet.date.isoformat(),
            "window": meet.get_window_display(),
        }
        participant_ids = {p.user_id for p in meet.participants.all()}
        if meet.host_id in user_ids:
            participant_ids.add(meet.host_id)
        for uid in participant_ids:
            by_user.setdefault(uid, summary)
    return by_user


def connections(user):
    own = profile_for(user)
    own_interests = {s.casefold() for s in own.interests}
    rows = list(
        FriendRequest.objects.filter(Q(sender=user) | Q(recipient=user))
        .select_related("sender__student", "recipient__student")
        .defer("sender__student__avatar", "recipient__student__avatar")
        .order_by("-pk")
    )
    friend_ids = {
        (row.recipient_id if row.sender_id == user.pk else row.sender_id)
        for row in rows
        if row.accepted
    }
    meets_by_user = _active_meets_by_user(friend_ids)
    people = []
    for row in rows:
        other = row.recipient if row.sender_id == user.pk else row.sender
        peer = other.student
        entry = {
            "id": row.pk,
            "name": name(other),
            "handle": peer.handle,
            "avatar": photo_url(peer),
            "shared_classes": sorted(set(peer.classes).intersection(own.classes)),
            "shared_interests": [i for i in peer.interests if i.casefold() in own_interests],
            "status": "Friends" if row.accepted else "Terkirim" if row.sender_id == user.pk else "Permintaan masuk",
        }
        if row.accepted:
            contact = contact_data(peer, other.email)
            entry["major"] = peer.major
            entry["bio"] = peer.bio
            entry["custom_status"] = peer.custom_status
            entry["contact"] = contact
            entry["live_status"] = get_user_status(other)
            entry["next_class"] = next_class(peer.classes)
            entry["active_meet"] = meets_by_user.get(other.pk)
        people.append(entry)
    return people


def _whatsapp_link(raw):
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) < 7:
        return ""
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return f"https://wa.me/{digits}"


def friend_profile_context(user, pk):
    """Build full friend profile & contact payload for an accepted friendship."""
    row = get_object_or_404(
        FriendRequest.objects.filter(Q(sender=user) | Q(recipient=user), accepted=True)
        .select_related("sender__student", "recipient__student")
        .defer("sender__student__avatar", "recipient__student__avatar"),
        pk=pk,
    )
    own = profile_for(user)
    own_classes = set(own.classes)
    own_interests = {s.casefold() for s in own.interests}
    other = row.recipient if row.sender_id == user.pk else row.sender
    peer = other.student
    contact = contact_data(peer, other.email)
    contact["whatsapp_url"] = _whatsapp_link(peer.whatsapp)
    active_map = _active_meets_by_user({other.pk})
    return {
        "id": row.pk,
        "name": name(other),
        "handle": peer.handle,
        "avatar": photo_url(peer),
        "major": peer.major,
        "bio": peer.bio,
        "custom_status": peer.custom_status,
        "live_status": get_user_status(other),
        "next_class": next_class(peer.classes),
        "active_meet": active_map.get(other.pk),
        "classes": peer.classes,
        "shared_classes": sorted(own_classes.intersection(peer.classes)),
        "interests": peer.interests,
        "shared_interests": [i for i in peer.interests if i.casefold() in own_interests],
        "contact": contact,
        "has_contact": any(contact[k] for k in ("whatsapp", "line_id", "instagram_handle", "github_handle", "website_url", "email")),
    }


def friend_suggestions(user, limit=6):
    """Return active non-connected users who share classes or interests with user."""
    own = profile_for(user)
    own_classes = set(own.classes)
    own_interests = {s.casefold() for s in own.interests}
    if not own_classes and not own_interests:
        return []
    existing_ids = set(
        FriendRequest.objects.filter(sender=user).values_list("recipient_id", flat=True)
    ) | set(
        FriendRequest.objects.filter(recipient=user).values_list("sender_id", flat=True)
    )
    existing_ids.add(user.pk)
    candidates = (
        StudentProfile.objects.filter(user__is_active=True)
        .exclude(user_id__in=existing_ids)
        .select_related("user")
        .defer("avatar")
    )
    matches = []
    for peer in candidates:
        shared_classes = sorted(own_classes.intersection(peer.classes))
        shared_interests = [i for i in peer.interests if i.casefold() in own_interests]
        if shared_classes or shared_interests:
            matches.append({
                "name": name(peer.user),
                "handle": peer.handle,
                "avatar": photo_url(peer),
                "shared_classes": shared_classes,
                "shared_interests": shared_interests,
            })
    matches.sort(key=lambda item: (-len(item["shared_classes"]), -len(item["shared_interests"]), item["name"].casefold()))
    return matches[:limit]


@require_GET
def avatar(request, key):
    profile = get_object_or_404(StudentProfile.objects.only("avatar"), avatar_key=key)
    return HttpResponse(bytes(profile.avatar), content_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    person = profile_for(request.user)
    if request.method == "GET" and wants_json(request):
        return JsonResponse({"user": profile_data(request.user), "catalogue": list(catalogue())})
    data = request.POST.copy() if request.method == "POST" else None
    if data is not None:
        # Earlier clients only send the display name.
        data.setdefault("handle", person.handle)
        data.setdefault("interests", ", ".join(person.interests))
        for field in StudentForm.CONTACT_FIELDS:
            data.setdefault(field, getattr(person, field))
        if "classes" not in data and "classes_present" not in data:
            data.setlist("classes", person.classes)
    form = StudentForm(data, request.FILES if data is not None else None, profile=person)
    if data is not None and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error("handle", "Username ini sudah digunakan.")
        else:
            if wants_json(request):
                return JsonResponse(profile_data(request.user))
            messages.success(request, "Profil tersimpan.")
            return redirect("meets:profile")
    if data is not None and wants_json(request):
        return JsonResponse({"error": form.errors.as_text()}, status=400)
    return render(request, "meets/profile.html", {"form": form, "person": profile_data(request.user)})


@login_required
@require_POST
def verify(request):
    if wants_json(request):
        return JsonResponse({"message": SSO_MESSAGE})
    messages.info(request, SSO_MESSAGE)
    return redirect("meets:profile")


@login_required
@require_http_methods(["GET", "POST"])
def friends(request):
    error = ""
    if request.method == "POST":
        action = request.POST.get("action")
        with transaction.atomic():
            if action == "invite":
                handle = request.POST.get("handle", "").strip().lstrip("@").lower()
                peer = StudentProfile.objects.filter(handle=handle, user__is_active=True).only("user_id").first()
                if not peer or peer.user_id == request.user.pk:
                    error = "Masukkan username akun Nongkee lain yang terdaftar."
                elif FriendRequest.objects.filter(sender_id=peer.user_id, recipient=request.user).exists():
                    error = "Periksa daftar Friends untuk hubungan yang sudah ada."
                else:
                    FriendRequest.objects.get_or_create(sender=request.user, recipient_id=peer.user_id)
            elif action in ("accept", "dismiss", "unfriend"):
                key = request.POST.get("id", "")
                valid_key = key.isascii() and key.isdecimal() and len(key) <= 18
                if action == "unfriend":
                    rows = FriendRequest.objects.filter(pk=int(key), accepted=True) if valid_key else FriendRequest.objects.none()
                    changed, _ = rows.filter(Q(sender=request.user) | Q(recipient=request.user)).delete()
                else:
                    rows = FriendRequest.objects.filter(pk=int(key), accepted=False) if valid_key else FriendRequest.objects.none()
                    if action == "accept":
                        changed = rows.filter(recipient=request.user).update(accepted=True)
                    else:
                        changed, _ = rows.filter(Q(sender=request.user) | Q(recipient=request.user)).delete()
                if not changed:
                    error = "Teman tidak ditemukan." if action == "unfriend" else "Permintaan tidak ditemukan."
            else:
                error = "Tindakan tidak dikenal."
        if not error and not wants_json(request):
            messages.success(request, {
                "invite": "Undangan terkirim.",
                "accept": "Teman ditambahkan.",
                "dismiss": "Undangan ditutup.",
                "unfriend": "Teman dihapus.",
            }[action])
            return redirect("meets:friends")
    people = connections(request.user)
    if wants_json(request):
        return JsonResponse({"people": people, "error": error}, status=400 if error else 200)
    incoming = [p for p in people if p["status"] == "Permintaan masuk"]
    state_order = {"meet": 0, "class": 1, "free": 2}
    accepted = sorted(
        (p for p in people if p["status"] == "Friends"),
        key=lambda item: (state_order.get((item.get("live_status") or {}).get("state"), 3), item["name"].casefold()),
    )
    sent = [p for p in people if p["status"] == "Terkirim"]
    friend_detail = None
    selected_friend = request.GET.get("friend", "")
    if selected_friend.isascii() and selected_friend.isdecimal() and len(selected_friend) <= 18:
        friend_detail = friend_profile_context(request.user, int(selected_friend))
    return render(request, "meets/home.html", {
        "page": "friends",
        "people": people,
        "incoming": incoming,
        "accepted": accepted,
        "sent": sent,
        "suggestions": friend_suggestions(request.user),
        "my_status": get_user_status(request.user),
        "friend_detail": friend_detail,
        "friend_error": error,
        **create_modal_context(),
    })


@login_required
@require_GET
@never_cache
def friend_profile(request, pk):
    info = friend_profile_context(request.user, pk)
    if wants_json(request):
        return JsonResponse({"friend": info})
    return render(request, "meets/friend_detail.html", {"friend_detail": info})
