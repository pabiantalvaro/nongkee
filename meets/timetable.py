import json
import re
from datetime import datetime, time, timedelta
from functools import cache
from pathlib import Path

from django.db import models
from django.utils import timezone

from .models import Meet, Participation, RoomUse

DAYS = ('Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu')
BUILDINGS = [('new', 'Gedung Baru'), ('old', 'Gedung Lama'), ('lab', 'Lab'), ('', 'Semua')]
TIMETABLE = Path(__file__).with_name('data') / 'timetable.json'
ROOM_CODE = re.compile(r'\bA\d\.\d{2}\b')


@cache
def timetable():
    with TIMETABLE.open(encoding='utf-8') as source:
        return json.load(source)


def room_keys(room):
    # A combined lab shares its individual rooms with other timetable entries.
    return tuple(sorted(set(ROOM_CODE.findall(room)))) or (room,)


def local_time(date, value):
    return timezone.make_aware(datetime.combine(date, time.fromisoformat(value)))


def local_start(date, window):
    return local_time(date, window.split('-')[0])


def local_end(date, window):
    return local_time(date, window.split('-')[1])


def initial_slot():
    now = timezone.localtime()
    date = now.date()
    if date.weekday() < len(DAYS):
        for window in Meet.Window.values:
            if local_start(date, window) > now:
                return date, window
    date += timedelta(days=1)
    if date.weekday() == 6:
        date += timedelta(days=1)
    return date, Meet.Window.MORNING


def scheduled_classes(date, window):
    start, end = window.split('-')
    day = DAYS[date.weekday()]
    return {
        key: entry
        for entry in timetable()['classes']
        if entry['day'] == day and entry['start_time'] < end and entry['end_time'] > start
        for key in room_keys(entry['room'])
    }


def next_uses(date, window):
    """Earliest later start (HH:MM) on the same day for each room key, from classes and Nongkee meets."""
    end = window.split('-')[1]
    day = DAYS[date.weekday()]
    starts = {}
    later = [
        (entry['start_time'], key)
        for entry in timetable()['classes']
        if entry['day'] == day and entry['start_time'] >= end
        for key in room_keys(entry['room'])
    ]
    later += [
        (meet_window.split('-')[0], key)
        for key, meet_window in RoomUse.objects.filter(date=date).values_list('room_key', 'window')
        if meet_window.split('-')[0] >= end
    ]
    for start, key in later:
        if key not in starts or start < starts[key]:
            starts[key] = start
    return starts


def room_options(date, window, building, include_casual=False):
    data = timetable()
    classes = scheduled_classes(date, window)
    meet_rooms = dict(RoomUse.objects.filter(date=date, window=window).values_list('room_key', 'meet__title'))
    upcoming = next_uses(date, window)
    rooms = []
    for name in data['academic']:
        normalized = name.lower().replace('.', '')
        in_building = {
            'new': 'ged baru' in normalized or 'gd baru' in normalized,
            'old': 'gd lama' in normalized or 'ged lama' in normalized,
            'lab': 'lab' in normalized,
            '': True,
        }
        if in_building.get(building):
            keys = room_keys(name)
            entry = next((classes[key] for key in keys if key in classes), None)
            meet_title = next((meet_rooms[key] for key in keys if key in meet_rooms), '')
            busy = bool(entry or meet_title)
            free_until = '' if busy else min((upcoming[key] for key in keys if key in upcoming), default='')
            rooms.append({'name': name, 'class': entry, 'meet': meet_title, 'busy': busy, 'free_until': free_until})
    if include_casual and building in ('', 'casual'):
        rooms.extend({'name': name, 'casual': True, 'busy': False} for name in data['casual'])
    # Free rooms first, the longest-free ones on top ('' means free until the end of the day), then by name.
    rooms.sort(key=lambda room: room['name'].casefold())
    rooms.sort(key=lambda room: room.get('free_until') or '99:99', reverse=True)
    rooms.sort(key=lambda room: room['busy'])
    return rooms


def get_user_status(user, target_time=None):
    """Return live campus status ('meet', 'class', or 'free') for a user."""
    now = target_time or timezone.localtime()
    now_date = now.date()
    now_time = now.strftime('%H:%M')
    day_idx = now_date.weekday()
    day_label = DAYS[day_idx] if day_idx < len(DAYS) else 'Minggu'

    user_meets = Meet.objects.filter(
        models.Q(host=user) | models.Q(participants__user=user, participants__status=Participation.Status.JOINED),
        date=now_date,
    ).distinct()
    for meet in user_meets:
        if local_start(meet.date, meet.window) <= now <= local_end(meet.date, meet.window):
            return {
                'state': 'meet',
                'badge': 'Sedang Meet',
                'badge_class': 'status-meet',
                'title': meet.title,
                'location': meet.room,
                'time': meet.get_window_display(),
                'meet_id': meet.pk,
            }

    student = getattr(user, 'student', None)
    classes = (student.classes if student else None) or []
    if classes:
        for entry in timetable()['classes']:
            full_label = f"{entry['course_name']} · {entry['class_name']}"
            if entry['day'] == day_label and (full_label in classes or entry['class_name'] in classes):
                if entry['start_time'] <= now_time <= entry['end_time']:
                    return {
                        'state': 'class',
                        'badge': 'Sedang Kuliah',
                        'badge_class': 'status-class',
                        'title': entry['course_name'],
                        'location': entry['room'],
                        'time': f"{entry['start_time']}–{entry['end_time']}",
                    }

    custom = (student.custom_status if student else '') or ''
    return {
        'state': 'free',
        'badge': 'Free',
        'badge_class': 'status-free',
        'title': custom or 'Free / Siap Nongkee',
        'location': '',
        'time': '',
    }
