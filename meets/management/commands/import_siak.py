import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from meets.siak import build_timetable
from meets.timetable import TIMETABLE, timetable


class Command(BaseCommand):
    help = ('Ganti jadwal Kelas Kosong (meets/data/timetable.json) dengan halaman SIAK '
            '"Jadwal Kuliah Keseluruhan" yang disimpan sebagai HTML. Beri satu file per program studi.')

    def add_arguments(self, parser):
        parser.add_argument('files', nargs='+', help='File .htm/.html hasil Ctrl+S dari SIAK')
        parser.add_argument('--dry-run', action='store_true', help='Tampilkan ringkasan tanpa menulis file')

    def handle(self, files, dry_run, **options):
        pages = []
        for name in files:
            path = Path(name)
            if not path.is_file():
                raise CommandError(f'File tidak ditemukan: {path}')
            pages.append(path.read_text(encoding='utf-8', errors='replace'))
        old = timetable()
        try:
            new, problems = build_timetable(pages, old['casual'])
        except ValueError as error:
            raise CommandError(str(error))
        if not new['classes']:
            raise CommandError('Tidak ada jadwal yang terbaca. Pastikan file berasal dari halaman Jadwal Kuliah Keseluruhan.')

        added = sorted(set(new['academic']) - set(old['academic']))
        removed = sorted(set(old['academic']) - set(new['academic']))
        self.stdout.write(f"{len(new['classes'])} jadwal kelas di {len(new['academic'])} ruang "
                          f"(sebelumnya {len(old['classes'])} jadwal di {len(old['academic'])} ruang).")
        if added:
            self.stdout.write(f'Ruang baru ({len(added)}): ' + ', '.join(added))
        if removed:
            self.stdout.write(f'Ruang dihapus karena tidak ada di SIAK ({len(removed)}): ' + ', '.join(removed))
        for problem in problems:
            self.stderr.write(f'Dilewati, format tidak dikenali: {problem}')

        if dry_run:
            self.stdout.write('Dry run: timetable.json tidak diubah.')
            return
        with TIMETABLE.open('w', encoding='utf-8', newline='\n') as target:
            target.write('{\n')
            target.write(f'  "academic": {json.dumps(new["academic"], ensure_ascii=False)},\n')
            target.write(f'  "casual": {json.dumps(new["casual"], ensure_ascii=False)},\n')
            target.write('  "classes": [\n')
            target.write(',\n'.join('    ' + json.dumps(entry, ensure_ascii=False, separators=(',', ':'))
                                    for entry in new['classes']))
            target.write('\n  ]\n}\n')
        timetable.cache_clear()
        self.stdout.write(self.style.SUCCESS(f'{TIMETABLE} diperbarui. Restart server agar jadwal baru dipakai.'))
