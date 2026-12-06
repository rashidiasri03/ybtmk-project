"""
View modul Aset Kenderaan (Fleet Readiness).
Peraturan akses & kiraan KPI: home/kenderaan.py (satu sumber untuk semua peranan).
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from . import kenderaan as kd
from .forms import AsetKenderaanForm, SyarikatServisForm
from .menu_utama import peranan_pengguna
from .models import AsetKenderaan, MaklumatAsas, SyarikatServisKenderaan

SAIZ_HALAMAN = 50


def _koordinat(k):
    """(lat, lng) fasiliti pangkalan, atau (None, None) jika belum ada GPS - TIADA koordinat lalai."""
    asas = getattr(k.profil_fasiliti, 'maklumat_asas', None) if k else None
    if asas and asas.latitud and asas.longitud:
        return asas.latitud, asas.longitud
    return None, None


def _konteks_asas(request):
    user = request.user
    peranan = peranan_pengguna(user)
    return {
        'active_page': 'aset_kenderaan',
        'peranan': peranan,
        'is_tm': peranan == 'tm',
        'is_jkn': peranan == 'jkn',
        'is_admin': peranan in ('superuser', 'admin'),
        'boleh_tambah': kd.boleh_tambah(user),
        'boleh_padam': kd.boleh_padam(user),
        'boleh_urus_syarikat': kd.boleh_urus_syarikat(user),
        'hari_amaran_kontrak': kd.HARI_AMARAN_KONTRAK,
    }


def _halaman_visual(request, pilihan_pk=None):
    """Paparan master-detail (TM, JKN dan butiran kenderaan untuk semua peranan)."""
    user = request.user
    asas_qs = kd.skop_kenderaan(user)
    senarai, nilai = kd.tapis_kenderaan(asas_qs, request.GET)
    senarai = senarai.order_by('profil_fasiliti__maklumat_asas__nama_fasiliti', 'no_pendaftaran')

    if pilihan_pk is not None:
        # /aset-kenderaan/<pk>/detail/ : mesti dalam skop pengguna
        dipilih = asas_qs.filter(pk=pilihan_pk).first()
        if dipilih is None:
            if AsetKenderaan.objects.filter(pk=pilihan_pk).exists():
                messages.error(request, 'Akses Ditolak: Anda hanya dibenarkan melihat kenderaan fasiliti seliaan anda sahaja.')
            else:
                messages.error(request, 'Rekod kenderaan tidak dijumpai.')
            return redirect('home:aset_kenderaan_list')
    else:
        k_id = request.GET.get('id', '')
        dipilih = senarai.filter(pk=k_id).first() if k_id.isdigit() else None
        dipilih = dipilih or senarai.first()

    senarai = kd.tanda_kebenaran(list(senarai), user)
    if dipilih:
        dipilih.boleh_ubah = kd.boleh_ubah(user, dipilih)
        dipilih.kontrak = kd.status_kontrak(dipilih.syarikat_servis)
    lat, lng = _koordinat(dipilih)

    konteks = _konteks_asas(request)
    konteks.update({
        'kenderaan': senarai,
        'jumlah_paparan': len(senarai),
        'selected_k': dipilih,
        'lat': lat, 'lng': lng,
        'kpi': kd.ringkasan_kpi(asas_qs),
        'fasiliti_list': (asas_qs.values_list('profil_fasiliti__maklumat_asas__nama_fasiliti', flat=True)
                          .distinct().order_by('profil_fasiliti__maklumat_asas__nama_fasiliti')),
        'carian_semasa': nilai['q'],
        'fasiliti_semasa': nilai['fasiliti'],
        'penapis': nilai,
    })
    return render(request, 'home/aset_kenderaan_visual.html', konteks)


@login_required
def aset_kenderaan_list(request):
    """Pemuka Aset Kenderaan. Superuser/Admin: jadual operasi. TM/JKN: paparan master-detail."""
    if peranan_pengguna(request.user) not in ('superuser', 'admin'):
        return _halaman_visual(request)

    asas_qs = kd.skop_kenderaan(request.user)
    senarai, nilai = kd.tapis_kenderaan(asas_qs, request.GET)
    senarai = senarai.order_by('profil_fasiliti__maklumat_asas__nama_fasiliti', 'no_pendaftaran')
    halaman = Paginator(senarai, SAIZ_HALAMAN).get_page(request.GET.get('halaman'))
    halaman.object_list = kd.tanda_kebenaran(list(halaman.object_list), request.user)

    parameter = request.GET.copy()
    parameter.pop('halaman', None)
    konteks = _konteks_asas(request)
    konteks.update({
        'halaman': halaman,
        'jumlah_tapisan': halaman.paginator.count,
        'kpi': kd.ringkasan_kpi(asas_qs),
        'penapis': nilai,
        'ada_penapis': any(nilai.values()),
        'parameter_halaman': parameter.urlencode(),
        'pilihan_jenis': AsetKenderaan.JENIS,
        'pilihan_status': AsetKenderaan.STATUS,
        'pilihan_negeri': MaklumatAsas.NEGERI_CHOICES,
    })
    return render(request, 'home/aset_kenderaan_list.html', konteks)


@login_required
def detail_kenderaan(request, pk):
    return _halaman_visual(request, pilihan_pk=pk)


@login_required
def tambah_kenderaan(request):
    if not kd.boleh_tambah(request.user):
        if peranan_pengguna(request.user) == 'tm':
            messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
        else:
            messages.error(request, 'Akaun anda belum diperuntukkan mana-mana fasiliti. Sila hubungi Admin.')
        return redirect('home:aset_kenderaan_list')

    form = AsetKenderaanForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        k = form.save(commit=False)
        k.dikemaskini_oleh = request.user
        k.save()
        messages.success(request, f'Kenderaan {k.no_pendaftaran} berjaya didaftarkan.')
        return redirect('home:detail_kenderaan', pk=k.pk)
    konteks = _konteks_asas(request)
    konteks.update({'form': form, 'mode': 'tambah'})
    return render(request, 'home/form_kenderaan.html', konteks)


@login_required
def edit_kenderaan(request, pk):
    k = get_object_or_404(AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas'), pk=pk)
    if not kd.boleh_ubah(request.user, k):
        if peranan_pengguna(request.user) == 'tm':
            messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
        else:
            messages.error(request, 'Akses Ditolak: Anda hanya dibenarkan mengemas kini kenderaan fasiliti seliaan anda sahaja.')
        return redirect('home:aset_kenderaan_list')

    form = AsetKenderaanForm(request.POST or None, instance=k, user=request.user)
    if request.method == 'POST' and form.is_valid():
        k = form.save(commit=False)
        k.dikemaskini_oleh = request.user
        k.save()
        messages.success(request, f'Rekod kenderaan {k.no_pendaftaran} berjaya dikemas kini.')
        return redirect('home:detail_kenderaan', pk=k.pk)
    konteks = _konteks_asas(request)
    konteks.update({'form': form, 'mode': 'edit', 'kenderaan': k})
    return render(request, 'home/form_kenderaan.html', konteks)


@login_required
def padam_kenderaan(request, pk):
    k = get_object_or_404(AsetKenderaan, pk=pk)
    if not kd.boleh_padam(request.user):
        messages.error(request, 'Hanya Superuser boleh memadam rekod kenderaan. Jika kenderaan tidak lagi digunakan, tukar status kepada "Lupus".')
        return redirect('home:edit_kenderaan', pk=pk) if kd.boleh_ubah(request.user, k) else redirect('home:aset_kenderaan_list')
    if request.method == 'POST':
        no = k.no_pendaftaran
        k.delete()
        messages.success(request, f'Rekod kenderaan {no} berjaya dipadam.')
    return redirect('home:aset_kenderaan_list')


# ── Syarikat Penyelenggaraan (Admin & Superuser) ──────────────────

def _tolak_syarikat(request):
    if kd.boleh_urus_syarikat(request.user):
        return None
    messages.error(request, 'Halaman Syarikat Penyelenggaraan untuk Admin dan Superuser sahaja.')
    return redirect('home:aset_kenderaan_list')


@login_required
def senarai_syarikat_servis(request):
    ditolak = _tolak_syarikat(request)
    if ditolak:
        return ditolak
    syarikat = list(SyarikatServisKenderaan.objects.annotate(
        bil_kenderaan=Count('kenderaan_diselenggara')).order_by('tarikh_tamat', 'nama_syarikat'))
    for s in syarikat:
        s.kontrak = kd.status_kontrak(s)
    konteks = _konteks_asas(request)
    konteks.update({
        'syarikat': syarikat,
        'bil_tamat': sum(1 for s in syarikat if s.kontrak == 'tamat'),
        'bil_hampir': sum(1 for s in syarikat if s.kontrak == 'hampir_tamat'),
    })
    return render(request, 'home/syarikat_servis.html', konteks)


@login_required
def borang_syarikat_servis(request, pk=None):
    ditolak = _tolak_syarikat(request)
    if ditolak:
        return ditolak
    syarikat = get_object_or_404(SyarikatServisKenderaan, pk=pk) if pk else None
    form = SyarikatServisForm(request.POST or None, instance=syarikat)
    if request.method == 'POST' and form.is_valid():
        s = form.save()
        messages.success(request, f'Syarikat "{s.nama_syarikat}" berjaya {"dikemas kini" if pk else "ditambah"}.')
        return redirect('home:senarai_syarikat_servis')
    konteks = _konteks_asas(request)
    konteks.update({'form': form, 'syarikat_obj': syarikat,
                    'bil_kenderaan': syarikat.kenderaan_diselenggara.count() if syarikat else 0})
    return render(request, 'home/form_syarikat_servis.html', konteks)


@login_required
def padam_syarikat_servis(request, pk):
    ditolak = _tolak_syarikat(request)
    if ditolak:
        return ditolak
    s = get_object_or_404(SyarikatServisKenderaan, pk=pk)
    if request.method == 'POST':
        bil = s.kenderaan_diselenggara.count()
        nama = s.nama_syarikat
        s.delete()  # kenderaan berkaitan: syarikat_servis -> kosong (SET_NULL), kenderaan TIDAK dipadam
        messages.success(request, f'Syarikat "{nama}" dipadam. {bil} kenderaan kini tanpa syarikat penyelenggaraan.')
    return redirect('home:senarai_syarikat_servis')
