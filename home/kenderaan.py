"""
Modul Aset Kenderaan - SATU sumber untuk peraturan akses dan kiraan KPI.

Peranan (lihat menu_utama.peranan_pengguna):
  superuser : semua kenderaan, boleh tambah/ubah/padam, urus syarikat servis
  admin     : semua kenderaan, boleh tambah/ubah, urus syarikat servis (tidak boleh padam)
  jkn       : kenderaan fasiliti seliaan sahaja, boleh tambah/ubah (lupus = tukar status)
  tm        : semua kenderaan, baca sahaja
  pengguna  : seperti JKN (fasiliti yang diperuntukkan sahaja)
"""
import datetime
import re

from django.db.models import Count, Q, Value
from django.db.models.functions import Replace, Upper

from .menu_utama import peranan_pengguna
from .models import AsetKenderaan, FacilityProfile

HARI_AMARAN_KONTRAK = 60          # kontrak "hampir tamat" jika tamat dalam tempoh ini
TAHUN_MINIMUM = 1970              # had bawah tahun diterima


def fasiliti_seliaan(user):
    """Nama fasiliti yang diperuntukkan kepada pengguna (JKN / pengguna biasa)."""
    return list(getattr(getattr(user, 'profile', None), 'assigned_facility_names', None) or [])


def lihat_semua(user):
    return peranan_pengguna(user) in ('superuser', 'admin', 'tm')


def skop_kenderaan(user):
    """Kenderaan yang boleh DILIHAT oleh pengguna."""
    qs = AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis', 'dikemaskini_oleh')
    if lihat_semua(user):
        return qs
    return qs.filter(profil_fasiliti__maklumat_asas__nama_fasiliti__in=fasiliti_seliaan(user))


def skop_fasiliti_daftar(user):
    """Fasiliti yang boleh dipilih semasa mendaftar / mengemas kini kenderaan."""
    peranan = peranan_pengguna(user)
    qs = FacilityProfile.objects.select_related('maklumat_asas').order_by('maklumat_asas__nama_fasiliti')
    if peranan in ('superuser', 'admin'):
        return qs
    if peranan == 'tm':
        return qs.none()
    return qs.filter(maklumat_asas__nama_fasiliti__in=fasiliti_seliaan(user))


def boleh_tambah(user):
    peranan = peranan_pengguna(user)
    return peranan in ('superuser', 'admin') or (peranan != 'tm' and bool(fasiliti_seliaan(user)))


def boleh_ubah(user, kenderaan):
    peranan = peranan_pengguna(user)
    if peranan in ('superuser', 'admin'):
        return True
    if peranan == 'tm':
        return False
    asas = getattr(kenderaan.profil_fasiliti, 'maklumat_asas', None)
    return bool(asas) and asas.nama_fasiliti in fasiliti_seliaan(user)


def boleh_padam(user):
    """Padam rekod hanya untuk Superuser. Kenderaan yang tidak lagi digunakan: tukar status ke Lupus."""
    return peranan_pengguna(user) == 'superuser'


def boleh_urus_syarikat(user):
    return peranan_pengguna(user) in ('superuser', 'admin')


def normal_plat(no):
    """Bentuk perbandingan no. pendaftaran: huruf besar, tanpa ruang/sengkang (WAA 1234 == waa1234)."""
    return re.sub(r'[\s\-]+', '', (no or '')).upper()


def kemas_plat(no):
    """Bentuk simpanan: huruf besar, satu ruang antara bahagian."""
    return re.sub(r'\s+', ' ', (no or '').strip()).upper()


def dengan_plat_normal(qs):
    """Tambah anotasi plat_normal (huruf besar, tanpa ruang/sengkang) - dikira oleh pangkalan data."""
    return qs.annotate(plat_normal=Replace(Replace(Upper('no_pendaftaran'), Value(' '), Value('')), Value('-'), Value('')))


def status_kontrak(syarikat, hari_ini=None):
    """'tiada' | 'tamat' | 'hampir_tamat' | 'aktif'"""
    if not syarikat:
        return 'tiada'
    hari_ini = hari_ini or datetime.date.today()
    baki = (syarikat.tarikh_tamat - hari_ini).days
    if baki < 0:
        return 'tamat'
    if baki <= HARI_AMARAN_KONTRAK:
        return 'hampir_tamat'
    return 'aktif'


def ringkasan_kpi(qs, hari_ini=None):
    """
    Angka kad KPI - semuanya dikira dari pangkalan data (tiada nombor tetap).
    Kenderaan berstatus Lupus dikecualikan daripada semua KPI operasi.
    """
    hari_ini = hari_ini or datetime.date.today()
    had = hari_ini + datetime.timedelta(days=HARI_AMARAN_KONTRAK)
    operasi = qs.exclude(status='lupus')
    k = operasi.aggregate(
        jumlah=Count('pk'),
        beroperasi=Count('pk', filter=Q(status='aktif')),
        servis=Count('pk', filter=Q(status='servis')),
        rosak=Count('pk', filter=Q(status='rosak')),
        ambulan=Count('pk', filter=Q(jenis_kenderaan='ambulan')),
        ambulan_beroperasi=Count('pk', filter=Q(jenis_kenderaan='ambulan', status='aktif')),
        kontrak_tamat=Count('pk', filter=Q(syarikat_servis__tarikh_tamat__lt=hari_ini)),
        kontrak_hampir=Count('pk', filter=Q(syarikat_servis__tarikh_tamat__gte=hari_ini, syarikat_servis__tarikh_tamat__lte=had)),
        tanpa_kontrak=Count('pk', filter=Q(syarikat_servis__isnull=True)),
    )
    k['lupus'] = qs.filter(status='lupus').count()
    k['perlu_penyelenggaraan'] = k['servis'] + k['rosak']
    k['kadar_ambulan'] = round(k['ambulan_beroperasi'] * 100 / k['ambulan']) if k['ambulan'] else None
    k['kadar_operasi'] = round(k['beroperasi'] * 100 / k['jumlah']) if k['jumlah'] else None
    return k


def tapis_kenderaan(qs, params):
    """Penapis dari parameter GET (jenis, status, negeri, kontrak, q). Pulangkan (qs, nilai_semasa)."""
    hari_ini = datetime.date.today()
    nilai = {k: (params.get(k) or '').strip() for k in ('jenis', 'status', 'negeri', 'kontrak', 'q', 'fasiliti')}
    if nilai['jenis'] in dict(AsetKenderaan.JENIS):
        qs = qs.filter(jenis_kenderaan=nilai['jenis'])
    else:
        nilai['jenis'] = ''
    if nilai['status'] in dict(AsetKenderaan.STATUS):
        qs = qs.filter(status=nilai['status'])
    else:
        nilai['status'] = ''
    if nilai['negeri']:
        qs = qs.filter(profil_fasiliti__maklumat_asas__negeri=nilai['negeri'])
    if nilai['fasiliti']:
        qs = qs.filter(profil_fasiliti__maklumat_asas__nama_fasiliti=nilai['fasiliti'])
    if nilai['kontrak'] == 'tamat':
        qs = qs.filter(syarikat_servis__tarikh_tamat__lt=hari_ini)
    elif nilai['kontrak'] == 'hampir_tamat':
        qs = qs.filter(syarikat_servis__tarikh_tamat__gte=hari_ini,
                       syarikat_servis__tarikh_tamat__lte=hari_ini + datetime.timedelta(days=HARI_AMARAN_KONTRAK))
    elif nilai['kontrak'] == 'tiada':
        qs = qs.filter(syarikat_servis__isnull=True)
    else:
        nilai['kontrak'] = ''
    if nilai['q']:
        q = nilai['q'][:100]
        syarat = (Q(no_pendaftaran__icontains=q) | Q(model_kenderaan__icontains=q) | Q(no_chasis__icontains=q)
                  | Q(profil_fasiliti__maklumat_asas__nama_fasiliti__icontains=q)
                  | Q(syarikat_servis__nama_syarikat__icontains=q))
        plat = normal_plat(q)
        if plat:  # "WAA1234" juga menjumpai "WAA 1234"
            qs = dengan_plat_normal(qs)
            syarat |= Q(plat_normal__contains=plat)
        qs = qs.filter(syarat)
    return qs, nilai


def tanda_kebenaran(senarai, user):
    """Lekatkan atribut boleh_ubah pada setiap kenderaan (untuk butang dalam templat)."""
    for k in senarai:
        k.boleh_ubah = boleh_ubah(user, k)
        k.kontrak = status_kontrak(k.syarikat_servis)
    return senarai
