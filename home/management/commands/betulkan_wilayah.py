"""
Arahan: betulkan_wilayah

Selaraskan medan Wilayah SEMUA fasiliti mengikut Negeri masing-masing
(peraturan dalam MaklumatAsas.NEGERI_KE_WILAYAH).

  python manage.py betulkan_wilayah            -> papar senarai perubahan sahaja (tiada data diubah)
  python manage.py betulkan_wilayah --simpan   -> simpan perubahan ke pangkalan data

Tarikh "Dikemaskini" fasiliti TIDAK diubah oleh arahan ini.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from home.models import MaklumatAsas


class Command(BaseCommand):
    help = 'Selaraskan Wilayah semua fasiliti mengikut Negeri (tambah --simpan untuk menyimpan).'

    def add_arguments(self, parser):
        parser.add_argument('--simpan', action='store_true',
                            help='Simpan perubahan. Tanpa pilihan ini, perubahan hanya dipaparkan.')

    def handle(self, *args, **options):
        simpan = options['simpan']
        label_negeri = dict(MaklumatAsas.NEGERI_CHOICES)
        label_wilayah = dict(MaklumatAsas.WILAYAH_CHOICES)

        perubahan = []
        jumlah = 0
        for ma in MaklumatAsas.objects.order_by('negeri', 'nama_fasiliti').only('id', 'nama_fasiliti', 'negeri', 'wilayah'):
            jumlah += 1
            betul = MaklumatAsas.wilayah_untuk(ma.negeri)
            if (ma.wilayah or '') != betul:
                perubahan.append((ma.pk, ma.nama_fasiliti, ma.negeri, ma.wilayah or '', betul))

        self.stdout.write(f'Jumlah fasiliti disemak: {jumlah}')
        self.stdout.write(f'Fasiliti yang Wilayahnya perlu dibetulkan: {len(perubahan)}\n')

        for pk, nama, negeri, lama, baru in perubahan:
            self.stdout.write(
                f'  [ID {pk:>4}] {nama[:45]:<45} | Negeri: {label_negeri.get(negeri, negeri or "(kosong)"):<18}'
                f' | Wilayah: {label_wilayah.get(lama, lama or "(kosong)")} -> {label_wilayah.get(baru, baru or "(kosong)")}'
            )

        if not perubahan:
            self.stdout.write(self.style.SUCCESS('Semua Wilayah sudah selaras dengan Negeri. Tiada perubahan diperlukan.'))
            return

        if not simpan:
            self.stdout.write(self.style.WARNING(
                '\nTIADA data diubah (mod semakan). Jika senarai di atas betul, jalankan:\n'
                '  python manage.py betulkan_wilayah --simpan'
            ))
            return

        with transaction.atomic():
            for pk, _nama, _negeri, _lama, baru in perubahan:
                # update() tidak menyentuh updated_at, jadi tarikh "Dikemaskini" kekal
                MaklumatAsas.objects.filter(pk=pk).update(wilayah=baru)

        self.stdout.write(self.style.SUCCESS(f'\nSelesai. {len(perubahan)} fasiliti telah dibetulkan.'))
