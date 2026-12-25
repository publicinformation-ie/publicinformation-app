from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("publicbody", "0055_alter_foilawtranslation_unique_together_and_more"),
    ]

    operations = [
        UnaccentExtension(),
    ]
