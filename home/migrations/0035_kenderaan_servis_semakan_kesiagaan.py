# Fasa K2 Aset Kenderaan: odometer & jadual servis, senarai semak kesiagaan, log penyelenggaraan, tetapan had.
# Hanya MENAMBAH lajur (boleh kosong) dan jadual baharu. Tiada data sedia ada diubah atau dipadam.
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

# Senarai semak asas (boleh diubah oleh Superuser di halaman Tetapan Kesiagaan).
# (nama, kategori, jenis_kenderaan ('' = semua jenis), wajib)
ITEM_ASAS = [
    ('Silinder oksigen mencukupi dan injap/regulator berfungsi', 'perubatan', 'ambulan', True),
    ('Defibrilator (AED) berfungsi dan bateri dicas', 'perubatan', 'ambulan', True),
    ('Pengusung (stretcher) dan tali pengikat dalam keadaan baik', 'perubatan', 'ambulan', True),
    ('Mesin sedutan (suction) berfungsi', 'perubatan', 'ambulan', True),
    ('Beg kecemasan / kit pertolongan cemas lengkap', 'perubatan', 'ambulan', True),
    ('Papan spinal dan kolar serviks tersedia', 'perubatan', 'ambulan', True),
    ('Kelengkapan kawalan jangkitan (sarung tangan, pelitup muka, cecair pembasmi kuman) mencukupi', 'perubatan', 'ambulan', False),
    ('Kebersihan kabin pesakit', 'perubatan', 'ambulan', False),
    ('Siren dan lampu kecemasan berfungsi', 'keselamatan', 'ambulan', True),
    ('Radio komunikasi / telefon berfungsi', 'keselamatan', 'ambulan', False),
    ('Alat pemadam api tersedia dan dalam tempoh sah', 'keselamatan', '', False),
    ('Lampu hadapan, belakang dan isyarat berfungsi', 'kenderaan', '', True),
    ('Brek berfungsi dengan baik', 'kenderaan', '', True),
    ('Tayar (bunga dan tekanan) baik, termasuk tayar ganti', 'kenderaan', '', True),
    ('Paras minyak enjin, air radiator dan minyak brek mencukupi', 'kenderaan', '', False),
    ('Bahan api sekurang-kurangnya separuh tangki', 'kenderaan', '', False),
]


def isi_item_asas(apps, schema_editor):
    Item = apps.get_model('home', 'ItemSemakanKesiagaan')
    if Item.objects.exists():
        return
    Item.objects.bulk_create([
        Item(nama=nama, kategori=kategori, jenis_kenderaan=jenis, wajib=wajib, aktif=True, susunan=(i + 1) * 10)
        for i, (nama, kategori, jenis, wajib) in enumerate(ITEM_ASAS)
    ])


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('home', '0034_kenderaan_status_servis_dan_audit'),
    ]

    operations = [
        migrations.AddField(
            model_name='asetkenderaan',
            name='km_servis_seterusnya',
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='asetkenderaan',
            name='odometer_dikemaskini',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='asetkenderaan',
            name='odometer_km',
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='asetkenderaan',
            name='tarikh_servis_seterusnya',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='asetkenderaan',
            name='tarikh_servis_terakhir',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name='ItemSemakanKesiagaan',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nama', models.CharField(max_length=200)),
                ('kategori', models.CharField(choices=[('perubatan', 'Peralatan Perubatan'), ('kenderaan', 'Keadaan Kenderaan'), ('keselamatan', 'Keselamatan & Komunikasi')], default='kenderaan', max_length=20)),
                ('jenis_kenderaan', models.CharField(blank=True, choices=[('kereta', 'Kereta'), ('van', 'Van'), ('ambulan', 'Ambulan'), ('bas', 'Bas'), ('lori', 'Lori')], max_length=20)),
                ('wajib', models.BooleanField(default=True)),
                ('aktif', models.BooleanField(default=True)),
                ('susunan', models.PositiveIntegerField(default=0)),
            ],
            options={
                'ordering': ['susunan', 'pk'],
            },
        ),
        migrations.CreateModel(
            name='TetapanKesiagaan',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('hari_sah_semakan', models.PositiveSmallIntegerField(default=7)),
                ('hari_amaran_servis', models.PositiveSmallIntegerField(default=14)),
                ('km_amaran_servis', models.PositiveIntegerField(default=1000)),
                ('dikemaskini_pada', models.DateTimeField(auto_now=True)),
                ('dikemaskini_oleh', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='SemakanKesiagaan',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tarikh', models.DateTimeField(default=django.utils.timezone.now)),
                ('odometer_km', models.PositiveIntegerField(blank=True, null=True)),
                ('keputusan', models.JSONField(default=list)),
                ('lulus_wajib', models.BooleanField(default=True)),
                ('bil_gagal', models.PositiveSmallIntegerField(default=0)),
                ('catatan', models.TextField(blank=True)),
                ('disemak_oleh', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('kenderaan', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='semakan', to='home.asetkenderaan')),
            ],
            options={
                'ordering': ['-tarikh', '-pk'],
            },
        ),
        migrations.CreateModel(
            name='RekodPenyelenggaraan',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tarikh', models.DateField()),
                ('jenis', models.CharField(choices=[('berkala', 'Servis Berkala'), ('pembaikan', 'Pembaikan / Kerosakan'), ('tayar', 'Tayar / Bateri'), ('lain', 'Lain-lain')], default='berkala', max_length=20)),
                ('odometer_km', models.PositiveIntegerField(blank=True, null=True)),
                ('kos', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('bengkel', models.CharField(blank=True, max_length=200)),
                ('butiran', models.TextField(blank=True)),
                ('fail_invois', models.FileField(blank=True, upload_to='kenderaan_invois/')),
                ('direkod_pada', models.DateTimeField(auto_now_add=True)),
                ('direkod_oleh', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('kenderaan', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='rekod_penyelenggaraan', to='home.asetkenderaan')),
            ],
            options={
                'ordering': ['-tarikh', '-pk'],
            },
        ),
        migrations.RunPython(isi_item_asas, migrations.RunPython.noop),
    ]
