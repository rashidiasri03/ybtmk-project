# Langkah 3: medan baharu ikut dokumen soalan + besarkan medan pilihan berganda Sumber Manusia
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('home', '0032_alter_templatdokumen_tajuk'),
    ]

    operations = [
        # 2.1 ii. Tahun Fasiliti Dibina
        migrations.AddField(
            model_name='klusterinfrastruktur',
            name='tahun_dibina',
            field=models.IntegerField(blank=True, null=True),
        ),
        # 4.1 v. Catatan kakitangan pinjaman ("Ya - Nyatakan")
        migrations.AddField(
            model_name='klustersumbermanusia',
            name='nota_kakitangan_pinjaman',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        # 4.2 Pilihan berganda: dari 255 aksara kepada teks tanpa had (data sedia ada kekal)
        migrations.AlterField(
            model_name='klustersumbermanusia',
            name='bilangan_shift',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='klustersumbermanusia',
            name='corak_penugasan',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='klustersumbermanusia',
            name='pengurusan_jadual',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='klustersumbermanusia',
            name='proses_cuti',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='klustersumbermanusia',
            name='isu_penjadualan',
            field=models.TextField(blank=True),
        ),
    ]
