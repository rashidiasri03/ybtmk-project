"""
Semak kualiti data Aset Kenderaan (BACA SAHAJA - tiada data diubah).

    python manage.py semak_data_kenderaan

Melaporkan: no. pendaftaran berulang, tahun diterima tidak munasabah, fasiliti pangkalan tanpa GPS,
kenderaan tanpa syarikat penyelenggaraan, kontrak tamat / hampir tamat, rekod yang belum pernah dikemas kini.
"""
import datetime
from collections import defaultdict

from django.core.management.base import BaseCommand

from home.kenderaan import HARI_AMARAN_KONTRAK, TAHUN_MINIMUM, normal_plat, status_kontrak
from home.models import AsetKenderaan


class Command(BaseCommand):
    help = 'Laporan kualiti data Aset Kenderaan (baca sahaja).'

    def handle(self, *args, **opsyen):
        semua = list(AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis').order_by('pk'))
        tahun_ini = datetime.date.today().year

        def nama(k):
            asas = getattr(k.profil_fasiliti, 'maklumat_asas', None)
            return asas.nama_fasiliti if asas else f'Fasiliti ID {k.profil_fasiliti_id}'

        def tajuk(teks, bil):
            gaya = self.style.WARNING if bil else self.style.SUCCESS
            self.stdout.write(gaya(f'\n{teks}: {bil}'))

        self.stdout.write(f'Jumlah rekod kenderaan: {len(semua)} '
                          f'(Lupus: {sum(1 for k in semua if k.status == "lupus")})')

        kumpulan = defaultdict(list)
        for k in semua:
            kumpulan[normal_plat(k.no_pendaftaran)].append(k)
        pendua = {p: ks for p, ks in kumpulan.items() if len(ks) > 1}
        tajuk('No. pendaftaran berulang', len(pendua))
        for p, ks in pendua.items():
            self.stdout.write(f'  {p}: ' + '; '.join(f'ID {k.pk} "{k.no_pendaftaran}" di {nama(k)}' for k in ks))

        salah_tahun = [k for k in semua if not (TAHUN_MINIMUM <= (k.tahun_diterima or 0) <= tahun_ini)]
        tajuk(f'Tahun diterima di luar {TAHUN_MINIMUM}-{tahun_ini}', len(salah_tahun))
        for k in salah_tahun:
            self.stdout.write(f'  ID {k.pk} {k.no_pendaftaran}: {k.tahun_diterima} ({nama(k)})')

        tanpa_gps = sorted({nama(k) for k in semua
                            if not (getattr(k.profil_fasiliti, 'maklumat_asas', None)
                                    and k.profil_fasiliti.maklumat_asas.latitud and k.profil_fasiliti.maklumat_asas.longitud)})
        tajuk('Fasiliti pangkalan tanpa koordinat GPS', len(tanpa_gps))
        for n in tanpa_gps:
            self.stdout.write(f'  {n}')

        operasi = [k for k in semua if k.status != 'lupus']
        tanpa_syarikat = [k for k in operasi if not k.syarikat_servis]
        tajuk('Kenderaan (bukan lupus) tanpa syarikat penyelenggaraan', len(tanpa_syarikat))

        tamat = [k for k in operasi if status_kontrak(k.syarikat_servis) == 'tamat']
        hampir = [k for k in operasi if status_kontrak(k.syarikat_servis) == 'hampir_tamat']
        tajuk('Kenderaan dengan kontrak penyelenggaraan TAMAT', len(tamat))
        tajuk(f'Kenderaan dengan kontrak tamat dalam {HARI_AMARAN_KONTRAK} hari', len(hampir))

        belum = [k for k in semua if not k.dikemaskini_pada]
        tajuk('Rekod belum dikemas kini sejak jejak audit diaktifkan', len(belum))
        self.stdout.write('\nSelesai. Tiada data diubah.')
