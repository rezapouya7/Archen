# PATH: /Archen/orders/migrations/0007_order_badge_number_not_blank.py
#
# Enforce the "blank badge number means NULL" invariant in the database.
#
# The data step must run BEFORE the constraint is added: existing rows may hold
# '' from bulk_update / admin imports that bypassed Order.save(), and the
# constraint would otherwise abort the migration on a live deployment.

from django.db import migrations, models


def normalise_blank_badge_numbers(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    Order.objects.filter(badge_number='').update(badge_number=None)


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0006_order_is_priority'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='order',
            options={'ordering': ['-id']},
        ),
        migrations.RunPython(
            normalise_blank_badge_numbers,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name='order',
            constraint=models.CheckConstraint(
                condition=models.Q(('badge_number', ''), _negated=True),
                name='orders_order_badge_number_not_blank',
            ),
        ),
    ]
