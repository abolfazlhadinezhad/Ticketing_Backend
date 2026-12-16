from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import FAQCategory, FAQPost, PostState


class FAQCatalogTests(APITestCase):
    def test_seed_public_search_and_pagination(self):
        call_command("seed_faq", verbosity=0)
        call_command("seed_faq", verbosity=0)
        featured = self.client.get(reverse("faq-featured")).json()
        self.assertEqual(featured["count"], 3)
        response = self.client.get(reverse("faq-posts"), {"page_size": 1})
        self.assertEqual(len(response.json()["results"]), 1)
        self.assertIsNotNone(response.json()["next"])
        response = self.client.get(reverse("faq-posts"), {"q": "مرورگر", "category": "technology"})
        self.assertEqual(response.json()["count"], 1)
        item = response.json()["results"][0]
        self.assertEqual(item["category"]["slug"], "technology")
        detail = self.client.get(reverse("faq-post", args=[item["slug"]])).json()
        self.assertIn("مرورگر", detail["body"])

    def test_nonpublic_questions_and_empty_categories_are_hidden(self):
        category = FAQCategory.objects.create(slug="private", name="Private")
        post = FAQPost.objects.create(
            slug="draft", category=category, question="Draft", excerpt="Draft", body="Hidden",
            is_featured=True,
        )
        self.assertEqual(self.client.get(reverse("faq-post", args=[post.slug])).status_code, 404)
        self.assertEqual(self.client.get(reverse("faq-featured")).json()["count"], 0)
        self.assertEqual(self.client.get(reverse("faq-categories")).json(), [])
        post.state = PostState.PUBLISHED
        post.save(update_fields=["state"])
        self.assertEqual(self.client.get(reverse("faq-post", args=[post.slug])).status_code, 200)
        post.state = PostState.HIDDEN
        post.save(update_fields=["state"])
        self.assertEqual(self.client.get(reverse("faq-post", args=[post.slug])).status_code, 404)
