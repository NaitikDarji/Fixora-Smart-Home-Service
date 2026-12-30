from django.db import migrations, models


def set_existing_payment_statuses(apps, schema_editor):
    Booking = apps.get_model('booking', 'Booking')
    Booking.objects.filter(payment_method='Cash Payment').update(
        payment_status='Pay on Service',
    )


class Migration(migrations.Migration):

    dependencies = [
        ('booking', '0006_delete_passwordresetotp'),
    ]

    operations = [
        migrations.AddField(
            model_name='booking',
            name='payment_status',
            field=models.CharField(
                choices=[
                    ('Pending Online Payment', 'Pending Online Payment'),
                    ('Pay on Service', 'Pay on Service'),
                    ('Paid', 'Paid'),
                    ('Failed', 'Failed'),
                ],
                default='Pending Online Payment',
                max_length=30,
            ),
        ),
        migrations.RunPython(
            set_existing_payment_statuses,
            migrations.RunPython.noop,
        ),
    ]
