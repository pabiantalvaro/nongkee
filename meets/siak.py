"""Read the SIAK "Jadwal Kuliah Keseluruhan" page (saved as HTML) into timetable.json entries."""
import html
import re

from .timetable import DAYS

ROW = re.compile(r'<tr[^>]*>(.*?)</tr>', re.S)
CELL = re.compile(r'<td([^>]*)>(.*?)</td>', re.S)
ITEM = re.compile(r'<li[^>]*>(.*?)</li>', re.S)
COURSE = re.compile(r'<strong>.*?</strong>\s*-\s*(.*?)\s*\(\d+\s*SKS', re.S)
# "Selasa, 10:00-11:40 (A6.10 (Ged Baru))" or with dots: "Kamis, 15.00-15.50 (A1.10 (Ged Baru))"
SLOT = re.compile(r'^(\w+),\s*(\d{1,2})[.:](\d{2})\s*-\s*(\d{1,2})[.:](\d{2})\s*\((.*)\)$')


def text(fragment):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', fragment))).strip()


def parse_siak(page):
    """Return (classes, problems): timetable entries and schedule lines that could not be read."""
    start = page.find('<table')
    if start < 0:
        raise ValueError('Tabel jadwal tidak ditemukan. Simpan halaman "Jadwal Kuliah Keseluruhan" dari SIAK.')
    table = page[start:page.find('</table>', start)]
    classes, problems, course = [], [], None
    for row in ROW.findall(table):
        cells = CELL.findall(row)
        if len(cells) == 1 and 'colspan' in cells[0][0]:
            match = COURSE.search(cells[0][1])
            course = text(match.group(1)) if match else text(cells[0][1])
            continue
        if len(cells) != 6 or course is None:
            continue
        class_name = text(cells[1][1]).removeprefix('Kelas ').strip()
        lecturers = [name for name in (text(item) for item in ITEM.findall(cells[5][1])) if name]
        for item in ITEM.findall(cells[4][1]):
            line = text(item)
            match = SLOT.match(line)
            if not match or match.group(1) not in DAYS:
                problems.append(f'{course} ({class_name}): {line}')
                continue
            day, h1, m1, h2, m2, room = match.groups()
            classes.append({
                'day': day, 'start_time': f'{int(h1):02}:{m1}', 'end_time': f'{int(h2):02}:{m2}',
                'room': room.strip(), 'course_name': course, 'class_name': class_name, 'lecturers': lecturers,
            })
    return classes, problems


def build_timetable(pages, casual):
    """Combine several SIAK pages (one per study program) into one timetable, without duplicates."""
    seen, classes, problems = set(), [], []
    for page in pages:
        found, bad = parse_siak(page)
        problems += bad
        for entry in found:
            key = tuple(entry[field] for field in ('day', 'start_time', 'end_time', 'room', 'course_name', 'class_name'))
            if key not in seen:
                seen.add(key)
                classes.append(entry)
    classes.sort(key=lambda entry: (DAYS.index(entry['day']), entry['start_time'], entry['room'], entry['course_name']))
    academic = sorted({entry['room'] for entry in classes}, key=str.casefold)
    return {'academic': academic, 'casual': casual, 'classes': classes}, problems
