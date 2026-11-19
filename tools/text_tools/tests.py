import json

from django.test import Client, TestCase

from core.tool_registry import get_tool_by_slug

from .forms import SlugForm
from .slug_utils import generate_slug

SLUG_GENERATOR_URL = "/tools/slug_generator/"
SLUGIFY_API_URL = "/tools/slug_generator/api/slugify/"


class SlugUtilsTests(TestCase):
    def test_basic_text(self):
        self.assertEqual(generate_slug("Hello, World!"), "hello-world")

    def test_collapses_whitespace_and_punctuation(self):
        self.assertEqual(generate_slug("  Hello   \n\t World!!!  "), "hello-world")
        self.assertEqual(generate_slug("It's a test"), "its-a-test")

    def test_strips_accents(self):
        self.assertEqual(
            generate_slug("Crème Brûlée à la carte"),
            "creme-brulee-a-la-carte",
        )

    def test_underscore_separator(self):
        self.assertEqual(generate_slug("Hello World", separator="_"), "hello_world")

    def test_max_length_does_not_leave_trailing_separator(self):
        slug = generate_slug("Hello wonderful world", max_length=16)
        self.assertEqual(slug, "hello-wonderful")
        self.assertLessEqual(len(slug), 16)

    def test_allow_unicode(self):
        self.assertEqual(generate_slug("你好 世界", allow_unicode=True), "你好-世界")
        self.assertEqual(generate_slug("你好 世界"), "")

    def test_punctuation_only_returns_empty_slug(self):
        self.assertEqual(generate_slug("!!! ??? ---"), "")

    def test_invalid_separator_raises(self):
        with self.assertRaises(ValueError):
            generate_slug("Hello World", separator="/")

    def test_invalid_max_length_raises(self):
        for value in (0, 201, True, "20"):
            with self.subTest(max_length=value):
                with self.assertRaises(ValueError):
                    generate_slug("Hello World", max_length=value)


class SlugFormTests(TestCase):
    def test_valid_form_computes_slug(self):
        form = SlugForm({"text": "Hello World", "separator": "-"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["slug"], "hello-world")

    def test_punctuation_only_is_invalid(self):
        form = SlugForm({"text": "!!!"})
        self.assertFalse(form.is_valid())
        self.assertIn("does not contain any letters or numbers", str(form.errors))

    def test_unicode_requires_opt_in(self):
        form = SlugForm({"text": "你好 世界", "allow_unicode": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["slug"], "你好-世界")

    def test_max_length_is_enforced(self):
        form = SlugForm({"text": "Hello wonderful world", "max_length": "16"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["slug"], "hello-wonderful")

    def test_max_length_out_of_range_is_invalid(self):
        form = SlugForm({"text": "Hello", "max_length": "500"})
        self.assertFalse(form.is_valid())
        self.assertIn("max_length", form.errors)


class SlugGeneratorViewTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_get_renders_tool(self):
        response = self.client.get(SLUG_GENERATOR_URL)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Slug Generator")
        self.assertContains(response, 'id="slug-form"')
        self.assertContains(response, 'id="slug-input"')
        self.assertContains(response, 'id="slug-separator"')
        self.assertContains(response, 'id="slug-allow-unicode"')

    def test_post_returns_slug(self):
        response = self.client.post(
            SLUG_GENERATOR_URL,
            {
                "text": "Hello, World!",
                "separator": "-",
                "max_length": "",
                "allow_unicode": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "hello-world")

    def test_post_uses_underscore_separator(self):
        response = self.client.post(
            SLUG_GENERATOR_URL,
            {
                "text": "Hello World",
                "separator": "_",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "hello_world")

    def test_post_keeps_unicode_when_requested(self):
        response = self.client.post(
            SLUG_GENERATOR_URL,
            {
                "text": "你好 世界",
                "separator": "-",
                "allow_unicode": "on",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "你好-世界")

    def test_post_rejects_punctuation_only_text(self):
        response = self.client.post(SLUG_GENERATOR_URL, {"text": "!!!"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "That text does not contain any letters or numbers",
        )

    def test_post_requires_text(self):
        response = self.client.post(SLUG_GENERATOR_URL, {"text": ""})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")


class SlugifyApiTests(TestCase):
    def setUp(self):
        self.client = Client()

    def post_json(self, payload):
        return self.client.post(
            SLUGIFY_API_URL,
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_json_success(self):
        response = self.post_json({"text": "Hello, World!"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "success", "slug": "hello-world", "length": 11},
        )

    def test_json_underscore_and_max_length(self):
        response = self.post_json(
            {
                "text": "Hello wonderful world",
                "separator": "_",
                "max_length": 16,
            }
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slug"], "hello_wonderful")

    def test_json_unicode(self):
        response = self.post_json(
            {"text": "你好 世界", "allow_unicode": True}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slug"], "你好-世界")

    def test_form_encoded_success(self):
        response = self.client.post(
            SLUGIFY_API_URL,
            {"text": "Hello World", "separator": "-"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slug"], "hello-world")

    def test_missing_text(self):
        response = self.post_json({})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], "error")

    def test_non_string_text(self):
        response = self.post_json({"text": 123})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Text must be a string", response.json()["message"])

    def test_invalid_separator(self):
        response = self.post_json({"text": "Hello", "separator": "/"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], "error")

    def test_max_length_out_of_range(self):
        response = self.post_json({"text": "Hello", "max_length": 500})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], "error")

    def test_punctuation_only(self):
        response = self.post_json({"text": "!!!"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("does not contain any letters or numbers", response.json()["message"])

    def test_invalid_json(self):
        response = self.client.post(
            SLUGIFY_API_URL,
            data="{not valid json",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "Invalid JSON payload.")

    def test_non_object_json(self):
        response = self.client.post(
            SLUGIFY_API_URL,
            data="[]",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "Invalid JSON payload.")

    def test_get_not_allowed(self):
        response = self.client.get(SLUGIFY_API_URL)
        self.assertEqual(response.status_code, 405)


class SlugGeneratorRegistryTests(TestCase):
    def test_tool_is_registered(self):
        tool = get_tool_by_slug("slug_generator")
        self.assertIsNotNone(tool)
        self.assertEqual(tool.name, "Slug Generator")
        self.assertEqual(tool.category, "Text")
        self.assertEqual(tool.urlconf, "tools.text_tools.urls")
