"""
Menu utama sistem YBTMK - SATU sumber untuk:
  * menu sisi (_sidebar.html) di halaman biasa, dan
  * laci gelongsor ☰ (_laci_menu.html) di halaman skrin penuh (Peta, Pilih Modul, borang modul).

Untuk menambah / membuang pautan, ubah fungsi bina_menu() sahaja.
Menu yang disembunyikan BUKAN kawalan keselamatan: setiap view tetap perlu menyemak peranan.
"""
from django.urls import NoReverseMatch, reverse

# Halaman (nama URL) yang menyalakan setiap pautan menu
_PADANAN = {
    'superadmin': {'superadmin'},
    'tambah_pengguna': {'tambah_pengguna'},
    'urus_pengguna': {'urus_pengguna', 'edit_pengguna'},
    'urus_soalan_tambahan': {'urus_soalan_tambahan'},
    'semak_storan': {'semak_storan'},
    'tm_portal': {'tm_portal'},
    'peta_fasiliti': {'peta_fasiliti'},
    'peta_tm': {'peta_tm'},
    'dashboard_fasiliti': {'dashboard_fasiliti'},
    'bahagian': {'bahagian', 'bahagian_fasiliti'},
    'senarai_fasiliti': {
        'senarai_fasiliti', 'detail_fasiliti', 'pilih_modul', 'edit_fasiliti',
        'edit_latar_belakang', 'edit_infrastruktur', 'edit_aset_perubatan', 'edit_pengurusan_sumber_manusia',
        'edit_penyampaian_perkhidmatan', 'edit_kewangan_perancangan', 'edit_sistem_digital',
    },
    'tambah_fasiliti': {'tambah_fasiliti'},
    'aset_kenderaan_list': {'aset_kenderaan_list', 'paparan_kenderaan', 'detail_kenderaan', 'tambah_kenderaan', 'edit_kenderaan',
                            'semakan_kesiagaan', 'tambah_rekod_penyelenggaraan', 'edit_rekod_penyelenggaraan',
                            'import_kenderaan', 'qr_kenderaan'},
    'peta_liputan': {'peta_liputan'},
    'pemuka_kenderaan': {'pemuka_kenderaan'},
    'tugasan_kenderaan': {'tugasan_kenderaan'},
    'tetapan_kesiagaan': {'tetapan_kesiagaan'},
    'urus_templat': {'urus_templat'},
    'senarai_syarikat_servis': {'senarai_syarikat_servis', 'tambah_syarikat_servis', 'edit_syarikat_servis'},
    'profil_saya': {'profil_saya', 'edit_profil'},
}


def _pautan(url_name, label, ikon, url_semasa, url=None):
    try:
        href = url or reverse(f'home:{url_name}')
    except NoReverseMatch:
        return None
    return {
        'label': label,
        'ikon': ikon,
        'url': href,
        'aktif': url_semasa in _PADANAN.get(url_name, {url_name}),
    }


def peranan_pengguna(user):
    """Kod peranan: superuser / admin / jkn / tm / pengguna."""
    if user.is_superuser:
        return 'superuser'
    profil = getattr(user, 'profile', None)
    if getattr(profil, 'is_top_management', False):
        return 'tm'
    if user.is_staff:
        return 'admin'
    if getattr(profil, 'is_jkn', False):
        return 'jkn'
    return 'pengguna'


LABEL_PERANAN = {
    'superuser': 'Superadmin', 'admin': 'Admin', 'jkn': 'JKN', 'tm': 'Top Management', 'pengguna': 'Pengguna',
}


def bina_menu(user, url_semasa=''):
    """Senarai kumpulan menu untuk pengguna ini: [{'tajuk': ..., 'item': [...]}, ...]."""
    if not user.is_authenticated:
        return []
    peranan = peranan_pengguna(user)
    p = lambda *a, **kw: _pautan(*a, url_semasa=url_semasa, **kw)
    kumpulan = []

    if peranan == 'superuser':
        kumpulan.append(('Superadmin', [
            p('superadmin', 'Panel Utama', 'fa-tachometer-alt'),
            p('tambah_pengguna', 'Tambah Pengguna', 'fa-user-plus'),
            p('urus_pengguna', 'Urus Pengguna', 'fa-users-cog'),
            p('urus_soalan_tambahan', 'Urus Soalan Dinamik', 'fa-layer-group'),
            p('semak_storan', 'Semak Storan Fail', 'fa-hdd'),
        ]))

    if peranan == 'tm':
        kumpulan.append(('Utama', [
            p('tm_portal', 'Laman Utama', 'fa-home'),
            p('peta_tm', 'Peta Fasiliti', 'fa-map-marked-alt'),
            p('dashboard_fasiliti', 'Dashboard Profiling', 'fa-chart-bar'),
        ]))
    else:
        # Peta (views.peta_fasiliti) hanya untuk Superadmin & Admin; JKN/pengguna lain akan ditolak di sana
        kumpulan.append(('Utama', [
            p('peta_fasiliti', 'Peta Fasiliti', 'fa-map-marked-alt') if peranan in ('superuser', 'admin') else None,
            p('dashboard_fasiliti', 'Dashboard Profiling', 'fa-chart-bar'),
            p('bahagian', 'Pilih Bahagian', 'fa-th-large'),
        ]))

    profiling = [p('senarai_fasiliti', 'Senarai Fasiliti', 'fa-hospital-alt')]
    if peranan in ('superuser', 'admin'):   # ditutup untuk JKN (keputusan 5A)
        profiling.append(p('tambah_fasiliti', 'Tambah Fasiliti', 'fa-plus-circle'))
    aset = p('aset_kenderaan_list', 'Aset Kenderaan', 'fa-ambulance')
    profiling.append(aset)
    if peranan == 'tm':
        # Bagi TM, laman Aset Kenderaan IALAH Pemuka Kesiagaan - satu pautan sahaja
        if aset and url_semasa == 'pemuka_kenderaan':
            aset['aktif'] = True
    else:
        profiling.append(p('pemuka_kenderaan', 'Pemuka Kesiagaan', 'fa-chart-line'))
        profiling.append(p('tugasan_kenderaan', 'Tugasan Kenderaan', 'fa-clipboard-check'))
    profiling.append(p('peta_liputan', 'Liputan Ambulans', 'fa-map-marked'))
    kumpulan.append(('Profiling', profiling))

    if peranan in ('superuser', 'admin'):
        pengurusan = [p('urus_templat', 'Urus Templat', 'fa-file-excel'),
                      p('senarai_syarikat_servis', 'Syarikat Servis Kenderaan', 'fa-tools')]
        if peranan == 'admin':
            # Admin boleh urus akaun biasa/JKN/TM (akaun Superadmin & Admin lain dilindungi - lihat views)
            pengurusan += [p('urus_pengguna', 'Urus Pengguna', 'fa-users-cog'),
                           p('tambah_pengguna', 'Tambah Pengguna', 'fa-user-plus')]
        if peranan == 'superuser':
            pengurusan.append(p('tetapan_kesiagaan', 'Tetapan Kesiagaan', 'fa-sliders-h'))
            pengurusan.append(p('django_admin', 'Django Admin', 'fa-shield-alt', url='/admin/'))
        kumpulan.append(('Pengurusan', pengurusan))

    kumpulan.append(('Akaun', [p('profil_saya', 'Profil Saya', 'fa-user-circle')]))

    return [{'tajuk': t, 'item': [i for i in items if i]} for t, items in kumpulan]
