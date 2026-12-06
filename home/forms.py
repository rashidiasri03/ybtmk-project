import datetime
import os

from django import forms
from django.core.files.uploadedfile import UploadedFile

from .kenderaan import (TAHUN_MINIMUM, dengan_plat_normal, hari_ini_malaysia, kemas_plat, normal_plat,
                        skop_fasiliti_daftar)
from .models import (AsetKenderaan, ItemSemakanKesiagaan, RekodPenyelenggaraan, SyarikatServisKenderaan,
                     TetapanKesiagaan)

_KELAS = 'w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm focus:ring-2 focus:ring-blue-400 outline-none'


class AsetKenderaanForm(forms.ModelForm):
    class Meta:
        model = AsetKenderaan
        fields = ['profil_fasiliti', 'jenis_kenderaan', 'model_kenderaan', 'no_pendaftaran', 'no_chasis', 'tahun_diterima', 'status',
                  'syarikat_servis', 'odometer_km', 'tarikh_servis_terakhir', 'tarikh_servis_seterusnya', 'km_servis_seterusnya']
        labels = {
            'profil_fasiliti': 'Fasiliti (Pangkalan Kenderaan)',
            'jenis_kenderaan': 'Jenis Kenderaan',
            'model_kenderaan': 'Model Kenderaan',
            'no_pendaftaran': 'No. Pendaftaran',
            'no_chasis': 'No. Enjin / Chasis',
            'tahun_diterima': 'Tahun Diterima',
            'status': 'Status Operasi',
            'syarikat_servis': 'Syarikat Penyelenggaraan',
            'odometer_km': 'Bacaan Odometer Semasa (km)',
            'tarikh_servis_terakhir': 'Tarikh Servis Berkala Terakhir',
            'tarikh_servis_seterusnya': 'Tarikh Servis Seterusnya',
            'km_servis_seterusnya': 'Servis Seterusnya pada (km)',
        }
        help_texts = {
            'status': 'Kenderaan yang tidak lagi digunakan: pilih "Lupus" (rekod disimpan untuk sejarah).',
            'odometer_km': 'Juga dikemas kini secara automatik bila semakan kesiagaan atau rekod servis dimasukkan.',
            'tarikh_servis_seterusnya': 'Isi tarikh dan/atau km. Status kesiagaan akan memberi amaran bila hampir atau melepasi tempoh.',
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
            'odometer_km': forms.NumberInput(attrs={'class': _KELAS, 'min': 0, 'placeholder': 'Cth: 125400'}),
            'tarikh_servis_terakhir': forms.DateInput(attrs={'class': _KELAS, 'type': 'date'}, format='%Y-%m-%d'),
            'tarikh_servis_seterusnya': forms.DateInput(attrs={'class': _KELAS, 'type': 'date'}, format='%Y-%m-%d'),
            'km_servis_seterusnya': forms.NumberInput(attrs={'class': _KELAS, 'min': 0, 'placeholder': 'Cth: 130000'}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        tahun_ini = hari_ini_malaysia().year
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
        tahun_ini = hari_ini_malaysia().year
        if tahun is not None and not (TAHUN_MINIMUM <= tahun <= tahun_ini):
            raise forms.ValidationError(f'Tahun mesti antara {TAHUN_MINIMUM} dan {tahun_ini}.')
        return tahun

    def clean_model_kenderaan(self):
        return (self.cleaned_data.get('model_kenderaan') or '').strip()

    def clean_tarikh_servis_terakhir(self):
        tarikh = self.cleaned_data.get('tarikh_servis_terakhir')
        if tarikh and tarikh > hari_ini_malaysia():
            raise forms.ValidationError('Tarikh servis terakhir tidak boleh pada masa hadapan.')
        return tarikh


SAMBUNGAN_INVOIS = ('.pdf', '.jpg', '.jpeg', '.png', '.xlsx', '.xls', '.docx', '.doc')
SAIZ_MAKS_INVOIS = 10 * 1024 * 1024


class SemakanKesiagaanForm(forms.Form):
    """Borang senarai semak - medan item_<id> dibina dari item aktif bagi jenis kenderaan."""
    odometer_km = forms.IntegerField(label='Bacaan Odometer (km)', required=False, min_value=0,
                                     widget=forms.NumberInput(attrs={'class': _KELAS, 'inputmode': 'numeric', 'placeholder': 'Pilihan'}))
    catatan = forms.CharField(label='Catatan / Tindakan Susulan', required=False,
                              widget=forms.Textarea(attrs={'class': _KELAS, 'rows': 3}))

    def __init__(self, *args, kenderaan=None, item=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.kenderaan = kenderaan
        self.item = list(item or [])
        for i in self.item:
            self.fields[f'item_{i.pk}'] = forms.ChoiceField(
                label=i.nama, choices=[('ok', 'OK'), ('gagal', 'Tidak OK')], widget=forms.RadioSelect,
                error_messages={'required': 'Sila pilih OK atau Tidak OK.'})

    def baris_item(self):
        """[(item, medan terikat)] ikut kategori untuk templat."""
        return [(i, self[f'item_{i.pk}']) for i in self.item]

    def clean_odometer_km(self):
        km = self.cleaned_data.get('odometer_km')
        semasa = getattr(self.kenderaan, 'odometer_km', None)
        if km is not None and semasa is not None and km < semasa:
            raise forms.ValidationError(f'Bacaan tidak boleh kurang daripada bacaan terakhir ({semasa:,} km).')
        return km

    def keputusan(self):
        return [{'item': i.pk, 'nama': i.nama, 'kategori': i.kategori, 'wajib': i.wajib,
                 'ok': self.cleaned_data.get(f'item_{i.pk}') == 'ok'} for i in self.item]


class RekodPenyelenggaraanForm(forms.ModelForm):
    tarikh_servis_seterusnya = forms.DateField(label='Tarikh Servis Seterusnya', required=False,
                                               widget=forms.DateInput(attrs={'class': _KELAS, 'type': 'date'}, format='%Y-%m-%d'))
    km_servis_seterusnya = forms.IntegerField(label='Servis Seterusnya pada (km)', required=False, min_value=0,
                                              widget=forms.NumberInput(attrs={'class': _KELAS, 'min': 0}))
    kembali_beroperasi = forms.BooleanField(label='Kenderaan kembali beroperasi selepas kerja ini', required=False)

    class Meta:
        model = RekodPenyelenggaraan
        fields = ['tarikh', 'jenis', 'odometer_km', 'kos', 'bengkel', 'butiran', 'fail_invois']
        labels = {
            'tarikh': 'Tarikh', 'jenis': 'Jenis Kerja', 'odometer_km': 'Bacaan Odometer (km)', 'kos': 'Kos (RM)',
            'bengkel': 'Bengkel / Syarikat', 'butiran': 'Butiran Kerja', 'fail_invois': 'Invois / Laporan (pilihan)',
        }
        widgets = {
            'tarikh': forms.DateInput(attrs={'class': _KELAS, 'type': 'date'}, format='%Y-%m-%d'),
            'jenis': forms.Select(attrs={'class': _KELAS}),
            'odometer_km': forms.NumberInput(attrs={'class': _KELAS, 'min': 0}),
            'kos': forms.NumberInput(attrs={'class': _KELAS, 'min': 0, 'step': '0.01'}),
            'bengkel': forms.TextInput(attrs={'class': _KELAS}),
            'butiran': forms.Textarea(attrs={'class': _KELAS, 'rows': 3}),
            'fail_invois': forms.ClearableFileInput(attrs={'class': 'text-sm', 'accept': ','.join(SAMBUNGAN_INVOIS)}),
        }

    def clean_tarikh(self):
        tarikh = self.cleaned_data.get('tarikh')
        if tarikh and tarikh > hari_ini_malaysia():
            raise forms.ValidationError('Tarikh tidak boleh pada masa hadapan.')
        return tarikh

    def clean_kos(self):
        kos = self.cleaned_data.get('kos')
        if kos is not None and kos < 0:
            raise forms.ValidationError('Kos tidak boleh negatif.')
        return kos

    def clean_fail_invois(self):
        fail = self.cleaned_data.get('fail_invois')
        if isinstance(fail, UploadedFile):  # hanya fail yang baru dimuat naik
            samb = os.path.splitext(fail.name)[1].lower()
            if samb not in SAMBUNGAN_INVOIS:
                raise forms.ValidationError('Jenis fail tidak dibenarkan. Hanya PDF, imej (JPG/PNG), Excel atau Word.')
            if fail.size > SAIZ_MAKS_INVOIS:
                raise forms.ValidationError('Saiz fail melebihi 10 MB.')
        return fail


class TetapanKesiagaanForm(forms.ModelForm):
    class Meta:
        model = TetapanKesiagaan
        fields = ['hari_sah_semakan', 'hari_amaran_servis', 'km_amaran_servis']
        labels = {
            'hari_sah_semakan': 'Semakan ambulans sah selama (hari)',
            'hari_amaran_servis': 'Amaran servis sebelum tarikh (hari)',
            'km_amaran_servis': 'Amaran servis sebelum jarak (km)',
        }
        widgets = {f: forms.NumberInput(attrs={'class': _KELAS, 'min': 1}) for f in fields}

    def clean(self):
        data = super().clean()
        for f in ('hari_sah_semakan', 'hari_amaran_servis', 'km_amaran_servis'):
            if data.get(f) is not None and data[f] < 1:
                self.add_error(f, 'Nilai mesti sekurang-kurangnya 1.')
        return data


class ItemSemakanForm(forms.ModelForm):
    class Meta:
        model = ItemSemakanKesiagaan
        fields = ['nama', 'kategori', 'jenis_kenderaan', 'wajib', 'aktif', 'susunan']
        widgets = {
            'nama': forms.TextInput(attrs={'class': _KELAS}),
            'kategori': forms.Select(attrs={'class': _KELAS}),
            'jenis_kenderaan': forms.Select(attrs={'class': _KELAS}),
            'susunan': forms.NumberInput(attrs={'class': _KELAS, 'min': 0, 'style': 'width:5rem'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['jenis_kenderaan'].choices = [('', 'Semua jenis')] + list(AsetKenderaan.JENIS)
        self.fields['nama'].required = False  # baris kosong tambahan dibenarkan; disemak dalam clean()

    def clean(self):
        data = super().clean()
        if not self.cleaned_data.get('DELETE') and self.has_changed() and not (data.get('nama') or '').strip():
            self.add_error('nama', 'Sila isi nama item.')
        return data


ItemSemakanFormSet = forms.modelformset_factory(ItemSemakanKesiagaan, form=ItemSemakanForm, extra=3, can_delete=True)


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
