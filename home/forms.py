import datetime

from django import forms

from .kenderaan import TAHUN_MINIMUM, dengan_plat_normal, kemas_plat, normal_plat, skop_fasiliti_daftar
from .models import AsetKenderaan, SyarikatServisKenderaan

_KELAS = 'w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm focus:ring-2 focus:ring-blue-400 outline-none'


class AsetKenderaanForm(forms.ModelForm):
    class Meta:
        model = AsetKenderaan
        fields = ['profil_fasiliti', 'jenis_kenderaan', 'model_kenderaan', 'no_pendaftaran', 'no_chasis', 'tahun_diterima', 'status', 'syarikat_servis']
        labels = {
            'profil_fasiliti': 'Fasiliti (Pangkalan Kenderaan)',
            'jenis_kenderaan': 'Jenis Kenderaan',
            'model_kenderaan': 'Model Kenderaan',
            'no_pendaftaran': 'No. Pendaftaran',
            'no_chasis': 'No. Enjin / Chasis',
            'tahun_diterima': 'Tahun Diterima',
            'status': 'Status Operasi',
            'syarikat_servis': 'Syarikat Penyelenggaraan',
        }
        help_texts = {
            'status': 'Kenderaan yang tidak lagi digunakan: pilih "Lupus" (rekod disimpan untuk sejarah).',
        }
        widgets = {
            'profil_fasiliti': forms.Select(attrs={'class': _KELAS}),
            'jenis_kenderaan': forms.Select(attrs={'class': _KELAS}),
            'model_kenderaan': forms.TextInput(attrs={'class': _KELAS, 'placeholder': 'Cth: Toyota Hiace'}),
            'no_pendaftaran': forms.TextInput(attrs={'class': _KELAS + ' uppercase', 'placeholder': 'Cth: WAA 1234'}),
            'no_chasis': forms.TextInput(attrs={'class': _KELAS}),
            'tahun_diterima': forms.NumberInput(attrs={'class': _KELAS, 'placeholder': 'Cth: 2018'}),
            'status': forms.Select(attrs={'class': _KELAS}),
            'syarikat_servis': forms.Select(attrs={'class': _KELAS}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        tahun_ini = datetime.date.today().year
        self.fields['tahun_diterima'].widget.attrs.update(min=TAHUN_MINIMUM, max=tahun_ini)

        # Fasiliti ikut peranan: Superuser/Admin semua; JKN fasiliti seliaan sahaja (lihat kenderaan.py)
        if user is not None:
            self.fields['profil_fasiliti'].queryset = skop_fasiliti_daftar(user)
        self.fields['profil_fasiliti'].label_from_instance = (
            lambda obj: obj.maklumat_asas.nama_fasiliti if obj.maklumat_asas else f'Fasiliti ID {obj.id}')

        self.fields['syarikat_servis'].queryset = SyarikatServisKenderaan.objects.order_by('nama_syarikat')
        self.fields['syarikat_servis'].empty_label = '— Tiada / belum dilantik —'
        self.fields['syarikat_servis'].label_from_instance = (
            lambda s: f'{s.nama_syarikat} (kontrak tamat {s.tarikh_tamat:%d/%m/%Y})')

    def clean_no_pendaftaran(self):
        no = kemas_plat(self.cleaned_data.get('no_pendaftaran'))
        if not normal_plat(no):
            raise forms.ValidationError('Sila isi no. pendaftaran kenderaan.')
        pendua = dengan_plat_normal(AsetKenderaan.objects.all()).filter(plat_normal=normal_plat(no))
        if self.instance.pk:
            pendua = pendua.exclude(pk=self.instance.pk)
        lain = pendua.select_related('profil_fasiliti__maklumat_asas').first()
        if lain:
            asas = getattr(lain.profil_fasiliti, 'maklumat_asas', None)
            tempat = asas.nama_fasiliti if asas else 'fasiliti lain'
            raise forms.ValidationError(f'No. pendaftaran {lain.no_pendaftaran} sudah didaftarkan di {tempat}.')
        return no

    def clean_tahun_diterima(self):
        tahun = self.cleaned_data.get('tahun_diterima')
        tahun_ini = datetime.date.today().year
        if tahun is not None and not (TAHUN_MINIMUM <= tahun <= tahun_ini):
            raise forms.ValidationError(f'Tahun mesti antara {TAHUN_MINIMUM} dan {tahun_ini}.')
        return tahun

    def clean_model_kenderaan(self):
        return (self.cleaned_data.get('model_kenderaan') or '').strip()


class SyarikatServisForm(forms.ModelForm):
    class Meta:
        model = SyarikatServisKenderaan
        fields = ['nama_syarikat', 'tempoh_kontrak', 'tarikh_mula', 'tarikh_tamat']
        labels = {
            'nama_syarikat': 'Nama Syarikat',
            'tempoh_kontrak': 'Tempoh Kontrak',
            'tarikh_mula': 'Tarikh Mula Kontrak',
            'tarikh_tamat': 'Tarikh Tamat Kontrak',
        }
        widgets = {
            'nama_syarikat': forms.TextInput(attrs={'class': _KELAS, 'placeholder': 'Cth: Syarikat ABC Sdn. Bhd.'}),
            'tempoh_kontrak': forms.TextInput(attrs={'class': _KELAS, 'placeholder': 'Cth: 3 Tahun'}),
            'tarikh_mula': forms.DateInput(attrs={'class': _KELAS, 'type': 'date'}, format='%Y-%m-%d'),
            'tarikh_tamat': forms.DateInput(attrs={'class': _KELAS, 'type': 'date'}, format='%Y-%m-%d'),
        }

    def clean_nama_syarikat(self):
        return (self.cleaned_data.get('nama_syarikat') or '').strip()

    def clean(self):
        data = super().clean()
        mula, tamat = data.get('tarikh_mula'), data.get('tarikh_tamat')
        if mula and tamat and tamat < mula:
            self.add_error('tarikh_tamat', 'Tarikh tamat mesti selepas tarikh mula.')
        return data
