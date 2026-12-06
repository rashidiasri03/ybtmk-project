# Fasa K1 Aset Kenderaan: status "Dalam Penyelenggaraan" + jejak audit (siapa & bila dikemas kini).
# Hanya MENAMBAH lajur (boleh kosong). Tiada data sedia ada diubah atau dipadam.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('home', '0033_tahun_dibina_nota_pinjaman_dan_sm_teks'),
    ]

    operations = [
        migrations.AddField(
            model_name='asetkenderaan',
            name='dikemaskini_oleh',
            field=models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='asetkenderaan',
            name='dikemaskini_pada',
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        # Pilihan sahaja (tiada perubahan pada pangkalan data): label baharu + 'servis'
        migrations.AlterField(
            model_name='asetkenderaan',
            name='status',
            field=models.CharField(choices=[('aktif', 'Beroperasi'), ('servis', 'Dalam Penyelenggaraan'), ('rosak', 'Rosak'), ('lupus', 'Lupus')],
                                   default='aktif', max_length=20),
        ),
    ]
