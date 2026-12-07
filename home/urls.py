from django.urls import path
from . import views, views_kenderaan

app_name = 'home'

urlpatterns = [
    path('', views.LandingPageView.as_view(), name='landing'),
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('bahagian/', views.bahagian_view, name='bahagian'),
    path('tm/', views.tm_portal, name='tm_portal'),
    path('profiling/<int:pk>/modul/', views.pilih_modul, name='pilih_modul'),
    path('profiling/<int:pk>/lawatan/', views.kemaskini_status_lawatan, name='kemaskini_lawatan'),
    
    # Superadmin panel
    path('superadmin/', views.superadmin, name='superadmin'),
    
    # User management (admin only)
    path('urus-pengguna/', views.urus_pengguna, name='urus_pengguna'),
    path('urus-pengguna/tambah/', views.tambah_pengguna, name='tambah_pengguna'),
    path('urus-pengguna/<int:user_id>/edit/', views.edit_pengguna, name='edit_pengguna'),
    path('urus-pengguna/<int:user_id>/padam/', views.padam_pengguna, name='padam_pengguna'),
    
    # User self-profile
    path('profil/', views.profil_saya, name='profil_saya'),
    path('profil/edit/', views.edit_profil, name='edit_profil'),
    
    # Hospital & Klinik Profiling (Asas)
    path('profiling/', views.bahagian_fasiliti, name='bahagian_fasiliti'),
    path('profiling/senarai/', views.senarai_fasiliti, name='senarai_fasiliti'),
    path('profiling/tambah/', views.tambah_fasiliti, name='tambah_fasiliti'),
    path('profiling/<int:pk>/edit/', views.edit_fasiliti, name='edit_fasiliti'),
    path('profiling/<int:pk>/padam/', views.padam_fasiliti, name='padam_fasiliti'),
    path('profiling/dashboard/', views.dashboard_fasiliti, name='dashboard_fasiliti'),
    path('profiling/<int:pk>/detail/', views.detail_fasiliti, name='detail_fasiliti'),
    path('profiling/<int:pk>/api/', views.fasiliti_api_detail, name='fasiliti_api_detail'),
    path('profiling/<int:pk>/status/', views.tukar_status_fasiliti, name='tukar_status_fasiliti'),
    path('profiling/peta/', views.peta_fasiliti, name='peta_fasiliti'),
    path('profiling/peta-tm/', views.peta_tm, name='peta_tm'),
    
    # Borang Ringkas (soalan terpilih)
    path('profiling/ringkas/tambah/', views.tambah_fasiliti_ringkas, name='tambah_fasiliti_ringkas'),
    path('profiling/ringkas/<int:pk>/edit/', views.edit_fasiliti_ringkas, name='edit_fasiliti_ringkas'),

    # LALUAN PENGURUSAN SOALAN DINAMIK (ADMIN)
    path('urus-soalan-tambahan/', views.urus_soalan_tambahan, name='urus_soalan_tambahan'),
    path('padam-soalan-tambahan/<int:pk>/', views.padam_soalan_tambahan, name='padam_soalan_tambahan'),

    # Laluan Aset Kenderaan
    path('aset-kenderaan/', views_kenderaan.aset_kenderaan_list, name='aset_kenderaan_list'),
    path('aset-kenderaan/pemuka/', views_kenderaan.pemuka_kenderaan, name='pemuka_kenderaan'),
    path('aset-kenderaan/paparan/', views_kenderaan.paparan_kenderaan, name='paparan_kenderaan'),
    path('aset-kenderaan/eksport/', views_kenderaan.eksport_kenderaan, name='eksport_kenderaan'),
    path('aset-kenderaan/import/', views_kenderaan.import_kenderaan, name='import_kenderaan'),
    path('aset-kenderaan/import/templat/', views_kenderaan.templat_import_kenderaan, name='templat_import_kenderaan'),
    path('aset-kenderaan/qr/', views_kenderaan.qr_kenderaan, name='qr_kenderaan'),
    path('aset-kenderaan/liputan/', views_kenderaan.peta_liputan, name='peta_liputan'),
    path('aset-kenderaan/<int:pk>/detail/', views_kenderaan.detail_kenderaan, name='detail_kenderaan'),
    path('aset-kenderaan/tambah/', views_kenderaan.tambah_kenderaan, name='tambah_kenderaan'),
    path('aset-kenderaan/<int:pk>/edit/', views_kenderaan.edit_kenderaan, name='edit_kenderaan'),
    path('aset-kenderaan/<int:pk>/padam/', views_kenderaan.padam_kenderaan, name='padam_kenderaan'),
    path('aset-kenderaan/<int:pk>/semakan/', views_kenderaan.semakan_kesiagaan, name='semakan_kesiagaan'),
    path('aset-kenderaan/<int:pk>/penyelenggaraan/tambah/', views_kenderaan.rekod_penyelenggaraan, name='tambah_rekod_penyelenggaraan'),
    path('aset-kenderaan/<int:pk>/penyelenggaraan/<int:rekod_pk>/edit/', views_kenderaan.rekod_penyelenggaraan, name='edit_rekod_penyelenggaraan'),
    path('aset-kenderaan/penyelenggaraan/<int:rekod_pk>/padam/', views_kenderaan.padam_rekod_penyelenggaraan, name='padam_rekod_penyelenggaraan'),
    path('aset-kenderaan/penyelenggaraan/<int:rekod_pk>/invois/', views_kenderaan.invois_penyelenggaraan, name='invois_penyelenggaraan'),
    path('aset-kenderaan/tugasan/', views_kenderaan.tugasan_kenderaan, name='tugasan_kenderaan'),
    path('aset-kenderaan/tetapan/', views_kenderaan.tetapan_kesiagaan, name='tetapan_kesiagaan'),
    path('aset-kenderaan/syarikat-servis/', views_kenderaan.senarai_syarikat_servis, name='senarai_syarikat_servis'),
    path('aset-kenderaan/syarikat-servis/tambah/', views_kenderaan.borang_syarikat_servis, name='tambah_syarikat_servis'),
    path('aset-kenderaan/syarikat-servis/<int:pk>/edit/', views_kenderaan.borang_syarikat_servis, name='edit_syarikat_servis'),
    path('aset-kenderaan/syarikat-servis/<int:pk>/padam/', views_kenderaan.padam_syarikat_servis, name='padam_syarikat_servis'),

    # ══════════════════════════════════════════════════════════════════
    # 7 MODUL PROFILING BAHARU
    # ══════════════════════════════════════════════════════════════════
    path('profiling/latar-belakang/<int:pk>/edit/', views.edit_latar_belakang, name='edit_latar_belakang'),
    path('profiling/infrastruktur/<int:pk>/edit/', views.edit_infrastruktur, name='edit_infrastruktur'),
    path('profiling/aset-perubatan/<int:pk>/edit/', views.edit_aset_perubatan, name='edit_aset_perubatan'),
    path('profiling/sumber-manusia/<int:pk>/edit/', views.edit_pengurusan_sumber_manusia, name='edit_pengurusan_sumber_manusia'),
    path('profiling/perkhidmatan/<int:pk>/edit/', views.edit_penyampaian_perkhidmatan, name='edit_penyampaian_perkhidmatan'),
    path('profiling/kewangan-perancangan/<int:pk>/edit/', views.edit_kewangan_perancangan, name='edit_kewangan_perancangan'),
    path('profiling/digital/<int:pk>/edit/', views.edit_sistem_digital, name='edit_sistem_digital'),

    # Templat dokumen & semakan storan fail (Cloudflare R2)
    path('templat/<int:pk>/muat-turun/', views.muat_turun_templat, name='muat_turun_templat'),
    path('templat/urus/', views.urus_templat, name='urus_templat'),
    path('profiling/<int:pk>/fail/<str:kluster>/<str:medan>/', views.fail_profil, name='fail_profil'),
    path('profiling/<int:pk>/fail/<str:kluster>/<str:medan>/pratonton/', views.pratonton_fail_profil, name='pratonton_fail_profil'),
    path('superadmin/semak-storan/', views.semak_storan, name='semak_storan'),

    # Masalah ketiadaan Shell render & Firewall Bluehost
    path('auto-fix-db/', views.auto_fix_db, name='auto_fix_db'),
]