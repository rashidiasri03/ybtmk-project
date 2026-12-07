"""
View modul Aset Kenderaan (Fleet Readiness).
Peraturan akses & kiraan KPI: home/kenderaan.py (satu sumber untuk semua peranan).
"""
import datetime
import mimetypes
import os
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Sum
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
import uuid
from urllib.parse import quote

from django.templatetags.static import static
from django.urls import reverse
from django.utils.safestring import mark_safe

from . import kenderaan as kd
from . import kenderaan_excel as kx
from . import qr as qrkod
from .forms import (AsetKenderaanForm, ItemSemakanFormSet, RekodPenyelenggaraanForm, SemakanKesiagaanForm,
                    SyarikatServisForm, TetapanKesiagaanForm)
from .medan_profiling import padam_fail_lama
from .menu_utama import peranan_pengguna
from .models import (AsetKenderaan, FacilityProfile, ItemSemakanKesiagaan, MaklumatAsas, RekodPenyelenggaraan,
                     SemakanKesiagaan, SyarikatServisKenderaan, TetapanKesiagaan)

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


def _aset_3d():
    """URL fail statik model 3D (Kenney Car Kit, CC0). None jika fail tidak dapat dirujuk -> paparan 2D sahaja."""
    try:
        return {'tekstur': static('home/model3d/Textures/colormap.png'),
                'model': {jenis: static(f'home/model3d/{fail}') for jenis, fail in kd.MODEL_3D.items()}}
    except Exception:
        return None


def _halaman_visual(request, pilihan_pk=None):
    """Paparan master-detail dengan visual 3D (JKN, butiran kenderaan & 'Paparan Kenderaan' untuk semua peranan)."""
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

    tetapan = TetapanKesiagaan.semasa()
    semua = kd.lampir_kesiagaan(list(asas_qs), tetapan=tetapan)
    ikut_pk = {k.pk: k for k in semua}
    senarai = kd.tanda_kebenaran([ikut_pk[k.pk] for k in senarai if k.pk in ikut_pk], user)
    sejarah, pemapar = {}, None
    if dipilih:
        dipilih = ikut_pk.get(dipilih.pk, dipilih)
        dipilih.boleh_ubah = kd.boleh_ubah(user, dipilih)
        dipilih.kontrak = kd.status_kontrak(dipilih.syarikat_servis)
        if not hasattr(dipilih, 'kesiagaan'):
            kd.lampir_kesiagaan([dipilih], tetapan=tetapan)
        setahun = kd.hari_ini_malaysia() - datetime.timedelta(days=365)
        rekod = dipilih.rekod_penyelenggaraan.select_related('direkod_oleh')
        sejarah = {
            'semakan': list(dipilih.semakan.select_related('disemak_oleh')[:10]),
            'rekod': list(rekod[:20]),
            'bil_rekod': rekod.count(),
            'kos_setahun': rekod.filter(tarikh__gte=setahun).aggregate(j=Sum('kos'))['j'],
            'ada_item': bool(kd.item_untuk(dipilih)),
        }
        aset = _aset_3d()
        if aset:
            pemapar = kd.data_3d(dipilih, semua, tetapan, lambda pk: reverse('home:detail_kenderaan', args=[pk]), aset)
    lat, lng = _koordinat(dipilih)

    konteks = _konteks_asas(request)
    konteks.update({
        'kenderaan': senarai,
        'jumlah_paparan': len(senarai),
        'selected_k': dipilih,
        'lat': lat, 'lng': lng,
        'kpi': kd.ringkasan_kpi(asas_qs),
        'rk': kd.ringkasan_kesiagaan(semua),
        'tetapan': tetapan,
        'sejarah': sejarah,
        'boleh_tetapan': peranan_pengguna(user) == 'superuser',
        'fasiliti_list': (asas_qs.values_list('profil_fasiliti__maklumat_asas__nama_fasiliti', flat=True)
                          .distinct().order_by('profil_fasiliti__maklumat_asas__nama_fasiliti')),
        'carian_semasa': nilai['q'],
        'fasiliti_semasa': nilai['fasiliti'],
        'penapis': nilai,
        'pemapar': pemapar,
    })
    return render(request, 'home/aset_kenderaan_visual.html', konteks)


@login_required
def aset_kenderaan_list(request):
    """Laman utama Aset Kenderaan. Superuser/Admin: jadual operasi. TM: Pemuka Kesiagaan. JKN: paparan visual."""
    peranan = peranan_pengguna(request.user)
    if peranan == 'tm':
        return pemuka_kenderaan(request)
    if peranan not in ('superuser', 'admin'):
        return _halaman_visual(request)

    asas_qs = kd.skop_kenderaan(request.user)
    tetapan = TetapanKesiagaan.semasa()
    semua = kd.lampir_kesiagaan(list(asas_qs), tetapan=tetapan)
    ikut_pk = {k.pk: k for k in semua}
    senarai, nilai = kd.tapis_kenderaan(asas_qs, request.GET)
    senarai = senarai.order_by('profil_fasiliti__maklumat_asas__nama_fasiliti', 'no_pendaftaran')
    ditapis = [ikut_pk[pk] for pk in senarai.values_list('pk', flat=True) if pk in ikut_pk]
    tahap = request.GET.get('kesiagaan', '')
    nilai['kesiagaan'] = tahap if tahap in dict(kd.TAHAP_KESIAGAAN) else ''
    if nilai['kesiagaan']:
        ditapis = [k for k in ditapis if k.kesiagaan['tahap'] == nilai['kesiagaan']]
    halaman = Paginator(ditapis, SAIZ_HALAMAN).get_page(request.GET.get('halaman'))
    halaman.object_list = kd.tanda_kebenaran(list(halaman.object_list), request.user)

    parameter = request.GET.copy()
    parameter.pop('halaman', None)
    konteks = _konteks_asas(request)
    konteks.update({
        'halaman': halaman,
        'jumlah_tapisan': halaman.paginator.count,
        'kpi': kd.ringkasan_kpi(asas_qs),
        'rk': kd.ringkasan_kesiagaan(semua),
        'pilihan_kesiagaan': kd.TAHAP_KESIAGAAN,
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
def paparan_kenderaan(request):
    """Paparan visual 3D + senarai & penapis - untuk semua peranan (ikut skop masing-masing)."""
    return _halaman_visual(request)


@login_required
def pemuka_kenderaan(request):
    """
    Pemuka Kesiagaan Armada: ringkasan eksekutif untuk semua peranan, ikut skop (JKN: fasiliti seliaan sahaja).
    Baca sahaja. Semua angka dikira terus dari pangkalan data - lihat kenderaan.data_pemuka.
    """
    asas_qs = kd.skop_kenderaan(request.user)
    tetapan = TetapanKesiagaan.semasa()
    semua = kd.lampir_kesiagaan(list(asas_qs), tetapan=tetapan)
    hari_ini = kd.hari_ini_malaysia()
    dalam_skop = asas_qs.values('pk')
    kos = list(RekodPenyelenggaraan.objects.filter(kenderaan__in=dalam_skop, tarikh__gte=kd.mula_tempoh_kos(hari_ini),
                                                   tarikh__lte=hari_ini).values_list('tarikh', 'kos'))
    mula_semakan = datetime.datetime.combine(kd.mula_tempoh_semakan(hari_ini), datetime.time.min, tzinfo=kd._zon_malaysia())
    semakan = list(SemakanKesiagaan.objects.filter(kenderaan__in=dalam_skop, tarikh__gte=mula_semakan)
                   .values_list('tarikh', flat=True))
    konteks = _konteks_asas(request)
    konteks.update({
        'p': kd.data_pemuka(semua, kos, semakan, dict(MaklumatAsas.NEGERI_CHOICES), tetapan, hari_ini),
        'kpi': kd.ringkasan_kpi(asas_qs, hari_ini),
        'tetapan': tetapan,
        'boleh_tetapan': peranan_pengguna(request.user) == 'superuser',
        'dikira_pada': datetime.datetime.now(kd._zon_malaysia()).strftime('%d/%m/%Y %H:%M'),
    })
    return render(request, 'home/pemuka_kenderaan.html', konteks)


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
        if k.odometer_km is not None:
            k.odometer_dikemaskini = kd.hari_ini_malaysia()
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
        if 'odometer_km' in form.changed_data:
            k.odometer_dikemaskini = kd.hari_ini_malaysia() if k.odometer_km is not None else None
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


# ── Semakan kesiagaan, log penyelenggaraan, tugasan, tetapan (Fasa K2) ──

def _kenderaan_boleh_ubah(request, pk):
    """(kenderaan, None) jika dibenarkan, atau (None, redirect) jika ditolak."""
    k = get_object_or_404(AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis'), pk=pk)
    if kd.boleh_ubah(request.user, k):
        return k, None
    if peranan_pengguna(request.user) == 'tm':
        messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
    else:
        messages.error(request, 'Akses Ditolak: Anda hanya dibenarkan mengemas kini kenderaan fasiliti seliaan anda sahaja.')
    return None, redirect('home:aset_kenderaan_list')


@login_required
def semakan_kesiagaan(request, pk):
    k, ditolak = _kenderaan_boleh_ubah(request, pk)
    if ditolak:
        return ditolak
    item = kd.item_untuk(k)
    if not item:
        messages.error(request, 'Tiada item senarai semak aktif untuk jenis kenderaan ini. Sila hubungi Superuser.')
        return redirect('home:detail_kenderaan', pk=k.pk)
    form = SemakanKesiagaanForm(request.POST or None, kenderaan=k, item=item)
    if request.method == 'POST' and form.is_valid():
        keputusan = form.keputusan()
        with transaction.atomic():
            semakan = SemakanKesiagaan.objects.create(
                kenderaan=k, disemak_oleh=request.user, odometer_km=form.cleaned_data.get('odometer_km'),
                keputusan=keputusan, lulus_wajib=all(i['ok'] for i in keputusan if i['wajib']),
                bil_gagal=sum(1 for i in keputusan if not i['ok']), catatan=(form.cleaned_data.get('catatan') or '').strip())
            if k.kemas_odometer(semakan.odometer_km):
                k.dikemaskini_oleh = request.user
                k.save(update_fields=['odometer_km', 'odometer_dikemaskini', 'dikemaskini_oleh'])
        hasil = kd.kira_kesiagaan(k, semakan, TetapanKesiagaan.semasa())
        if not semakan.lulus_wajib:
            messages.error(request, f'Semakan disimpan. {len(semakan.item_gagal(wajib=True))} item WAJIB gagal - '
                                    'kenderaan ini kini TIDAK SIAGA sehingga semakan baharu lulus.')
        else:
            messages.success(request, f'Semakan disimpan. Status kesiagaan: {hasil["label"]}.')
        return redirect('home:detail_kenderaan', pk=k.pk)
    konteks = _konteks_asas(request)
    kategori = dict(ItemSemakanKesiagaan.KATEGORI)
    kumpulan = {}
    for i, medan in form.baris_item():
        kumpulan.setdefault(kategori.get(i.kategori, i.kategori), []).append((i, medan))
    konteks.update({'k': k, 'form': form, 'kumpulan_item': list(kumpulan.items()),
                    'semakan_lepas': k.semakan.select_related('disemak_oleh').first()})
    return render(request, 'home/semakan_kesiagaan.html', konteks)


def _gunakan_rekod_pada_kenderaan(k, rekod, data, user):
    """Kemas kini kenderaan dari rekod penyelenggaraan (odometer, servis terakhir/seterusnya, status)."""
    ubah = False
    if k.kemas_odometer(rekod.odometer_km, rekod.tarikh):
        ubah = True
    if rekod.jenis == 'berkala' and (k.tarikh_servis_terakhir is None or rekod.tarikh >= k.tarikh_servis_terakhir):
        k.tarikh_servis_terakhir = rekod.tarikh
        ubah = True
    if data.get('tarikh_servis_seterusnya'):
        k.tarikh_servis_seterusnya = data['tarikh_servis_seterusnya']
        ubah = True
    if data.get('km_servis_seterusnya') is not None:
        k.km_servis_seterusnya = data['km_servis_seterusnya']
        ubah = True
    if data.get('kembali_beroperasi') and k.status in ('servis', 'rosak'):
        k.status = 'aktif'
        ubah = True
    if ubah:
        k.dikemaskini_oleh = user
        k.save()
    return ubah


@login_required
def rekod_penyelenggaraan(request, pk, rekod_pk=None):
    """Tambah (rekod_pk kosong) atau kemas kini rekod penyelenggaraan."""
    k, ditolak = _kenderaan_boleh_ubah(request, pk)
    if ditolak:
        return ditolak
    rekod = get_object_or_404(RekodPenyelenggaraan, pk=rekod_pk, kenderaan=k) if rekod_pk else None
    awal = {} if rekod else {'tarikh': kd.hari_ini_malaysia(), 'odometer_km': k.odometer_km,
                             'bengkel': k.syarikat_servis.nama_syarikat if k.syarikat_servis else ''}
    fail_asal = (rekod.fail_invois.storage, rekod.fail_invois.name) if rekod and rekod.fail_invois else None
    form = RekodPenyelenggaraanForm(request.POST or None, request.FILES or None, instance=rekod, initial=awal)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            r = form.save(commit=False)
            r.kenderaan = k
            if not rekod:
                r.direkod_oleh = request.user
            r.save()
            _gunakan_rekod_pada_kenderaan(k, r, form.cleaned_data, request.user)
        if fail_asal and fail_asal[1] != (r.fail_invois.name if r.fail_invois else ''):
            padam_fail_lama([fail_asal])  # invois lama diganti / dibuang
        messages.success(request, f'Rekod {r.get_jenis_display().lower()} {"dikemas kini" if rekod else "disimpan"}.')
        return redirect('home:detail_kenderaan', pk=k.pk)
    konteks = _konteks_asas(request)
    konteks.update({'k': k, 'form': form, 'rekod': rekod})
    return render(request, 'home/form_penyelenggaraan.html', konteks)


@login_required
def padam_rekod_penyelenggaraan(request, rekod_pk):
    r = get_object_or_404(RekodPenyelenggaraan.objects.select_related('kenderaan'), pk=rekod_pk)
    if not kd.boleh_padam(request.user):
        messages.error(request, 'Hanya Superuser boleh memadam rekod penyelenggaraan. Rekod yang salah boleh dikemas kini.')
        return redirect('home:detail_kenderaan', pk=r.kenderaan_id)
    if request.method == 'POST':
        fail = [(r.fail_invois.storage, r.fail_invois.name)] if r.fail_invois else []
        r.delete()
        padam_fail_lama(fail)
        messages.success(request, 'Rekod penyelenggaraan dipadam.')
    return redirect('home:detail_kenderaan', pk=r.kenderaan_id)


@login_required
def invois_penyelenggaraan(request, rekod_pk):
    """Buka invois - sesiapa yang boleh melihat kenderaan itu (termasuk TM)."""
    r = get_object_or_404(RekodPenyelenggaraan, pk=rekod_pk)
    if not kd.skop_kenderaan(request.user).filter(pk=r.kenderaan_id).exists():
        messages.error(request, 'Akses Ditolak.')
        return redirect('home:aset_kenderaan_list')
    f = r.fail_invois
    try:
        wujud = bool(f and f.name) and f.storage.exists(f.name)
    except Exception:
        wujud = False
    if not wujud:
        return HttpResponse('<div style="font-family:sans-serif;max-width:520px;margin:60px auto;text-align:center">'
                            '<h2>Fail tidak dijumpai</h2><p>Sila muat naik semula invois melalui rekod penyelenggaraan.</p>'
                            '<p><a href="javascript:history.back()">&larr; Kembali</a></p></div>', status=404)
    nama = re.sub(r'[^\w.\- ]+', '_', os.path.basename(f.name))
    muat_turun = request.GET.get('muat_turun') == '1'
    if getattr(settings, 'GUNA_R2', False):
        parameter = {'ResponseContentDisposition': f'{"attachment" if muat_turun else "inline"}; filename="{nama}"'}
        jenis_mime = mimetypes.guess_type(nama)[0]
        if jenis_mime and not muat_turun:
            parameter['ResponseContentType'] = jenis_mime
        return redirect(f.storage.url(f.name, parameters=parameter))
    return FileResponse(f.open('rb'), as_attachment=muat_turun, filename=nama)


@login_required
def tugasan_kenderaan(request):
    """Senarai kenderaan yang memerlukan tindakan (dalam skop pengguna), paling kritikal dahulu."""
    tetapan = TetapanKesiagaan.semasa()
    semua = kd.lampir_kesiagaan(list(kd.skop_kenderaan(request.user)), tetapan=tetapan)
    perlu = kd.susun_ikut_keutamaan([k for k in semua if k.kesiagaan['tahap'] in ('tidak_siaga', 'tindakan')])
    kd.tanda_kebenaran(perlu, request.user)
    konteks = _konteks_asas(request)
    konteks.update({'tugasan': perlu, 'rk': kd.ringkasan_kesiagaan(semua), 'tetapan': tetapan,
                    'boleh_tetapan': peranan_pengguna(request.user) == 'superuser'})
    return render(request, 'home/tugasan_kenderaan.html', konteks)


@login_required
def tetapan_kesiagaan(request):
    if peranan_pengguna(request.user) != 'superuser':
        messages.error(request, 'Tetapan Kesiagaan untuk Superuser sahaja.')
        return redirect('home:aset_kenderaan_list')
    tetapan = TetapanKesiagaan.semasa()
    form = TetapanKesiagaanForm(request.POST or None, instance=tetapan, prefix='had')
    formset = ItemSemakanFormSet(request.POST or None, queryset=ItemSemakanKesiagaan.objects.all(), prefix='item')
    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            t = form.save(commit=False)
            t.dikemaskini_oleh = request.user
            t.save()
            formset.save()
        messages.success(request, 'Tetapan kesiagaan disimpan. Status semua kenderaan dikira semula mengikut tetapan baharu.')
        return redirect('home:tetapan_kesiagaan')
    konteks = _konteks_asas(request)
    konteks.update({'form': form, 'formset': formset, 'tetapan': tetapan})
    return render(request, 'home/tetapan_kesiagaan.html', konteks)


# ══════════════════════════════════════════════════════════════════
# Fasa K4: Excel (eksport / templat / import), Kod QR, Peta Liputan
# ══════════════════════════════════════════════════════════════════
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
_SESI_IMPORT = 'import_kenderaan'


def _senarai_ditapis(request, kecuali_lupus=False):
    """Kenderaan dalam skop pengguna, ikut penapis GET yang sama seperti senarai (termasuk kesiagaan)."""
    asas_qs = kd.skop_kenderaan(request.user)
    semua = kd.lampir_kesiagaan(list(asas_qs), tetapan=TetapanKesiagaan.semasa())
    ikut_pk = {k.pk: k for k in semua}
    qs, nilai = kd.tapis_kenderaan(asas_qs, request.GET)
    qs = qs.order_by('profil_fasiliti__maklumat_asas__nama_fasiliti', 'no_pendaftaran')
    senarai = [ikut_pk[pk] for pk in qs.values_list('pk', flat=True) if pk in ikut_pk]
    tahap = request.GET.get('kesiagaan', '')
    nilai['kesiagaan'] = tahap if tahap in dict(kd.TAHAP_KESIAGAAN) else ''
    if nilai['kesiagaan']:
        senarai = [k for k in senarai if k.kesiagaan['tahap'] == nilai['kesiagaan']]
    if kecuali_lupus:
        senarai = [k for k in senarai if k.status != 'lupus']
    return senarai, nilai


def _penerangan_penapis(nilai):
    label = {'jenis': dict(AsetKenderaan.JENIS), 'status': dict(AsetKenderaan.STATUS), 'negeri': dict(MaklumatAsas.NEGERI_CHOICES),
             'kesiagaan': dict(kd.TAHAP_KESIAGAAN),
             'kontrak': {'tamat': 'Kontrak tamat', 'hampir_tamat': 'Kontrak hampir tamat', 'tiada': 'Tiada kontrak'}}
    bahagian = []
    for kunci, nama in (('q', 'Carian'), ('fasiliti', 'Fasiliti'), ('jenis', 'Jenis'), ('status', 'Status'), ('negeri', 'Negeri'),
                        ('kesiagaan', 'Kesiagaan'), ('kontrak', 'Kontrak')):
        if nilai.get(kunci):
            bahagian.append(f"{nama}: {label.get(kunci, {}).get(nilai[kunci], nilai[kunci])}")
    return ' · '.join(bahagian) or 'Tiada (semua kenderaan dalam skop)'


@login_required
def eksport_kenderaan(request):
    """Muat turun Excel senarai kenderaan - semua peranan, ikut skop & penapis semasa."""
    senarai, nilai = _senarai_ditapis(request)
    hari_ini = kd.hari_ini_malaysia()
    peranan = peranan_pengguna(request.user)
    maklumat = [
        ('Dijana pada', datetime.datetime.now(kd._zon_malaysia()).strftime('%d/%m/%Y %H:%M') + ' (waktu Malaysia)'),
        ('Dijana oleh', f"{request.user.get_full_name() or request.user.username} ({peranan})"),
        ('Skop', 'Semua fasiliti' if kd.lihat_semua(request.user) else 'Fasiliti seliaan: ' + ', '.join(kd.fasiliti_seliaan(request.user))),
        ('Penapis', _penerangan_penapis(nilai)),
        ('Bilangan kenderaan', len(senarai)),
        ('Nota', 'Kesiagaan dikira automatik oleh sistem pada masa fail dijana.'),
    ]
    respons = HttpResponse(kx.eksport_xlsx(senarai, maklumat, hari_ini), content_type=XLSX)
    respons['Content-Disposition'] = f'attachment; filename="kenderaan_{hari_ini:%Y%m%d}.xlsx"'
    return respons


def _fasiliti_dibenarkan(user):
    """{nama fasiliti: pk profil} yang pengguna boleh daftar kenderaan (profil tahun terkini jika ada beberapa)."""
    hasil = {}
    for pk, nama, tahun in (kd.skop_fasiliti_daftar(user).exclude(maklumat_asas__isnull=True)
                            .order_by('tahun', 'pk').values_list('pk', 'maklumat_asas__nama_fasiliti', 'tahun')):
        if nama:
            hasil[nama] = pk          # disusun ikut tahun: yang terakhir (terkini) menang
    return hasil


@login_required
def templat_import_kenderaan(request):
    if not kd.boleh_tambah(request.user):
        messages.error(request, 'Anda tidak mempunyai akses untuk mengimport kenderaan.')
        return redirect('home:aset_kenderaan_list')
    syarikat = list(SyarikatServisKenderaan.objects.order_by('nama_syarikat').values_list('nama_syarikat', flat=True))
    respons = HttpResponse(kx.templat_xlsx(sorted(_fasiliti_dibenarkan(request.user)), syarikat), content_type=XLSX)
    respons['Content-Disposition'] = 'attachment; filename="templat_import_kenderaan.xlsx"'
    return respons


@login_required
def import_kenderaan(request):
    """
    Import kenderaan dari Excel (Superadmin, Admin, JKN - fasiliti seliaan sahaja).
    Langkah 1: muat naik -> semak setiap baris -> pratonton (tiada apa disimpan).
    Langkah 2: "Sahkan" -> simpan baris yang lulus. Plat yang sudah wujud dilangkau.
    """
    user = request.user
    if not kd.boleh_tambah(user):
        messages.error(request, 'Anda tidak mempunyai akses untuk mengimport kenderaan.')
        return redirect('home:aset_kenderaan_list')
    konteks = _konteks_asas(request)
    konteks['maks_baris'] = kx.MAKS_BARIS_IMPORT

    if request.method == 'POST' and request.POST.get('tindakan') == 'batal':
        request.session.pop(_SESI_IMPORT, None)
        messages.info(request, 'Import dibatalkan. Tiada kenderaan disimpan.')
        return redirect('home:import_kenderaan')

    if request.method == 'POST' and request.POST.get('tindakan') == 'sahkan':
        sesi = request.session.get(_SESI_IMPORT)
        if not sesi or sesi.get('token') != request.POST.get('token') or sesi.get('pengguna') != user.pk:
            messages.error(request, 'Sesi import tamat atau tidak sah. Sila muat naik fail sekali lagi.')
            return redirect('home:import_kenderaan')
        dibenarkan = set(_fasiliti_dibenarkan(user).values())      # semak semula akses semasa menyimpan
        sedia_ada = set(kd.dengan_plat_normal(AsetKenderaan.objects.all()).values_list('plat_normal', flat=True))
        hari_ini = kd.hari_ini_malaysia()
        disimpan, dilangkau, ditolak = [], [], 0
        with transaction.atomic():
            for b in sesi['baris']:
                d = b['data']
                np_ = kd.normal_plat(d['no_pendaftaran'])
                if d['profil_fasiliti_id'] not in dibenarkan:
                    ditolak += 1
                    continue
                if np_ in sedia_ada:                               # didaftarkan orang lain selepas pratonton
                    dilangkau.append(d['no_pendaftaran'])
                    continue
                k = AsetKenderaan(
                    profil_fasiliti_id=d['profil_fasiliti_id'], jenis_kenderaan=d['jenis_kenderaan'], model_kenderaan=d['model_kenderaan'],
                    no_pendaftaran=d['no_pendaftaran'], no_chasis=d['no_chasis'], tahun_diterima=d['tahun_diterima'], status=d['status'],
                    syarikat_servis_id=d['syarikat_servis_id'], odometer_km=d['odometer_km'],
                    odometer_dikemaskini=hari_ini if d['odometer_km'] is not None else None,
                    tarikh_servis_terakhir=datetime.date.fromisoformat(d['tarikh_servis_terakhir']) if d['tarikh_servis_terakhir'] else None,
                    tarikh_servis_seterusnya=datetime.date.fromisoformat(d['tarikh_servis_seterusnya']) if d['tarikh_servis_seterusnya'] else None,
                    km_servis_seterusnya=d['km_servis_seterusnya'],
                )
                k.dikemaskini_oleh = user
                k.save()
                sedia_ada.add(np_)
                disimpan.append(d['no_pendaftaran'])
        request.session.pop(_SESI_IMPORT, None)
        request.session.pop('notis_kenderaan', None)
        mesej = f'{len(disimpan)} kenderaan berjaya diimport dari "{sesi.get("nama_fail", "fail")}".'
        if dilangkau:
            mesej += f' {len(dilangkau)} dilangkau kerana sudah didaftarkan: {", ".join(dilangkau[:10])}{"…" if len(dilangkau) > 10 else ""}.'
        if ditolak:
            mesej += f' {ditolak} ditolak kerana fasiliti bukan dalam skop anda.'
        messages.success(request, mesej)
        return redirect('home:aset_kenderaan_list')

    if request.method == 'POST':
        fail = request.FILES.get('fail')
        if not fail:
            messages.error(request, 'Sila pilih fail Excel (.xlsx).')
            return redirect('home:import_kenderaan')
        if not fail.name.lower().endswith('.xlsx'):
            messages.error(request, 'Hanya fail Excel .xlsx dibenarkan. Sila guna templat yang dimuat turun dari sistem.')
            return redirect('home:import_kenderaan')
        if fail.size > kx.MAKS_SAIZ_IMPORT:
            messages.error(request, 'Saiz fail melebihi 5 MB.')
            return redirect('home:import_kenderaan')
        dibenarkan = _fasiliti_dibenarkan(user)
        semua_nama = set(MaklumatAsas.objects.filter(facilityprofile__isnull=False).values_list('nama_fasiliti', flat=True))
        sedia_ada = {}
        for plat_n, nama in (kd.dengan_plat_normal(AsetKenderaan.objects.all())
                             .values_list('plat_normal', 'profil_fasiliti__maklumat_asas__nama_fasiliti')):
            sedia_ada[plat_n] = nama
        syarikat = dict(SyarikatServisKenderaan.objects.values_list('nama_syarikat', 'pk'))
        baris, ralat_fail = kx.baca_import(fail.read(), dibenarkan, semua_nama, sedia_ada, syarikat, kd.hari_ini_malaysia())
        if ralat_fail and not baris:
            messages.error(request, ralat_fail)
            return redirect('home:import_kenderaan')
        token = uuid.uuid4().hex
        request.session[_SESI_IMPORT] = {'token': token, 'pengguna': user.pk, 'nama_fail': fail.name[:120],
                                         'baris': [b for b in baris if b['status'] == 'ok']}
        konteks.update({'langkah': 'pratonton', 'baris': baris, 'ringkasan': kx.ringkasan_import(baris), 'token': token,
                        'ralat_fail': ralat_fail, 'nama_fail': fail.name})
        return render(request, 'home/import_kenderaan.html', konteks)

    konteks.update({'langkah': 'muat_naik', 'fasiliti_dibenarkan': sorted(_fasiliti_dibenarkan(user))})
    return render(request, 'home/import_kenderaan.html', konteks)


def _url_mutlak(request, laluan):
    """URL penuh untuk kod QR. Di pelayan sebenar sentiasa https (Render di belakang proksi melaporkan http)."""
    hos = request.get_host()
    skema = 'https' if request.is_secure() or not hos.split(':')[0] in ('localhost', '127.0.0.1') else 'http'
    return f'{skema}://{hos}{laluan}'


@login_required
def qr_kenderaan(request):
    """Helaian pelekat Kod QR (A4) -> imbas untuk terus ke Semakan Kesiagaan. Untuk pengguna yang boleh mengemas kini."""
    if not kd.boleh_tambah(request.user):
        messages.error(request, 'Pelekat QR hanya untuk pengguna yang boleh mengemas kini kenderaan.')
        return redirect('home:aset_kenderaan_list')
    senarai, nilai = _senarai_ditapis(request, kecuali_lupus=True)
    pk_pilih = request.GET.get('id', '')
    if pk_pilih.isdigit():
        senarai = [k for k in kd.lampir_kesiagaan(list(kd.skop_kenderaan(request.user).filter(pk=int(pk_pilih))))]
    senarai = [k for k in senarai if kd.boleh_ubah(request.user, k)]
    had = 120
    pelekat = []
    for k in senarai[:had]:
        url = _url_mutlak(request, reverse('home:semakan_kesiagaan', args=[k.pk]))
        asas = getattr(k.profil_fasiliti, 'maklumat_asas', None)
        pelekat.append({'k': k, 'url': url, 'fasiliti': asas.nama_fasiliti if asas else '',
                        'svg': mark_safe(qrkod.svg(url, saiz_modul=4))})   # SVG dijana sendiri: hanya nombor laluan
    konteks = _konteks_asas(request)
    konteks.update({'pelekat': pelekat, 'jumlah': len(senarai), 'had': had, 'penapis_teks': _penerangan_penapis(nilai),
                    'satu': pk_pilih.isdigit()})
    return render(request, 'home/qr_kenderaan.html', konteks)


@login_required
def peta_liputan(request):
    """Peta Liputan Ambulans - semua peranan ikut skop (JKN: fasiliti seliaan sahaja)."""
    user = request.user
    fp = FacilityProfile.objects.exclude(maklumat_asas__isnull=True)
    if not kd.lihat_semua(user):
        fp = fp.filter(maklumat_asas__nama_fasiliti__in=kd.fasiliti_seliaan(user))
    fasiliti = {}
    for nama, jenis, negeri, daerah, lat, lng in (fp.order_by('tahun', 'pk').values_list(
            'maklumat_asas__nama_fasiliti', 'maklumat_asas__jenis_fasiliti', 'maklumat_asas__negeri', 'maklumat_asas__daerah',
            'maklumat_asas__latitud', 'maklumat_asas__longitud')):
        if nama:   # satu rekod setiap nama fasiliti; profil tahun terkini menang
            fasiliti[nama] = {'nama': nama, 'jenis': jenis, 'negeri': negeri, 'daerah': daerah, 'lat': lat, 'lng': lng}
    kenderaan = kd.lampir_kesiagaan(list(kd.skop_kenderaan(user)), tetapan=TetapanKesiagaan.semasa())
    asas_url = reverse('home:paparan_kenderaan')
    data = kd.data_liputan(sorted(fasiliti.values(), key=lambda f: f['nama']), kenderaan, dict(MaklumatAsas.NEGERI_CHOICES),
                           dict(MaklumatAsas.FACILITY_TYPE_CHOICES), lambda nama: f'{asas_url}?fasiliti={quote(nama)}')
    konteks = _konteks_asas(request)
    konteks.update({'l': data, 'titik_json': {'titik': data['titik']}, 'kategori_warna': [
        ('penuh', '#0aac23'), ('sebahagian', '#fbb315'), ('tiada_siaga', '#dc3c3d'), ('tiada_ambulan', '#94a3b8')]})
    return render(request, 'home/peta_liputan.html', konteks)
