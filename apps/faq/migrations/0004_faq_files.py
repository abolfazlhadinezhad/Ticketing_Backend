import uuid

import django.db.models.deletion
from django.db import migrations, models

import apps.faq.file_validation


class Migration(migrations.Migration):
    dependencies = [("faq", "0003_faqvote")]

    operations = [
        migrations.AddField(
            model_name="faqpost",
            name="cover_image",
            field=models.FileField(
                blank=True,
                upload_to=apps.faq.file_validation.cover_path,
                validators=[apps.faq.file_validation.validate_cover],
            ),
        ),
        migrations.CreateModel(
            name="FAQAttachment",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("file", models.FileField(upload_to=apps.faq.file_validation.attachment_path)),
                ("file_name", models.CharField(max_length=120)),
                ("mime_type", models.CharField(max_length=40)),
                ("size", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "answer",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="attachments",
                        to="faq.faqanswer",
                    ),
                ),
            ],
            options={"ordering": ["created_at", "id"]},
        ),
    ]
