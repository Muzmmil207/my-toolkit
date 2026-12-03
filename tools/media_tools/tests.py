import io
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.tool_registry import get_registered_tools
from .forms_resizer import MAX_FILES, ImageResizeForm
from .imaging import ImageResizeError, resize_image, target_dimensions


def make_image_bytes(width=800, height=600, fmt="PNG", mode="RGB"):
    color = (200, 30, 30, 255) if mode == "RGBA" else (200, 30, 30)
    buffer = io.BytesIO()
    Image.new(mode, (width, height), color).save(buffer, format=fmt)
    return buffer.getvalue()


def upload(name="photo.png", data=None, content_type="image/png"):
    if data is None:
        data = make_image_bytes()
    return SimpleUploadedFile(name, data, content_type=content_type)


class MediaToolsRegistryTests(TestCase):
    def test_tool_is_registered(self):
        tool = next(t for t in get_registered_tools() if t.slug == "image_resizer")
        self.assertEqual(tool.name, "Image Resizer")
        self.assertEqual(tool.category, "Media")
        self.assertEqual(tool.urlconf, "tools.media_tools.urls_resizer")

    def test_mounted_at_slug(self):
        self.assertEqual(reverse("image_tools:index"), "/tools/image_resizer/")


class TargetDimensionsTests(TestCase):
    def test_fit_inside_box(self):
        self.assertEqual(target_dimensions(800, 600, 400, 400), (400, 300))

    def test_width_only(self):
        self.assertEqual(target_dimensions(800, 600, 400, None), (400, 300))

    def test_height_only(self):
        self.assertEqual(target_dimensions(800, 600, None, 300), (400, 300))

    def test_no_upscale_by_default(self):
        self.assertEqual(target_dimensions(200, 150, 400, 400), (200, 150))

    def test_allow_upscale(self):
        self.assertEqual(target_dimensions(200, 150, 400, 400, allow_upscale=True), (400, 300))

    def test_exact_stretch(self):
        self.assertEqual(
            target_dimensions(800, 600, 400, 100, keep_aspect=False),
            (400, 100),
        )

    def test_requires_a_dimension(self):
        with self.assertRaises(ValueError):
            target_dimensions(800, 600, None, None)


class ResizeImageTests(TestCase):
    def test_png_resize_keeps_format(self):
        result = resize_image(upload(), target_w=400, target_h=400)
        self.assertEqual((result.width, result.height), (400, 300))
        self.assertEqual(result.format, "PNG")
        self.assertTrue(result.filename.endswith(".png"))
        self.assertTrue(result.content.startswith(b"\x89PNG"))

    def test_alpha_flattened_for_jpeg(self):
        source = upload("logo.png", make_image_bytes(mode="RGBA"))
        result = resize_image(source, target_w=200, output_format="jpeg")
        self.assertEqual(result.format, "JPEG")
        self.assertTrue(result.filename.endswith(".jpg"))
        self.assertTrue(result.content.startswith(b"\xff\xd8"))

    def test_bmp_falls_back_to_png(self):
        source = upload("scan.bmp", make_image_bytes(fmt="BMP"), "image/bmp")
        result = resize_image(source, target_w=100)
        self.assertEqual(result.format, "PNG")

    def test_webp_output(self):
        result = resize_image(upload(), target_w=100, output_format="webp")
        self.assertEqual(result.format, "WEBP")
        self.assertTrue(result.filename.endswith(".webp"))

    def test_no_upscale_by_default(self):
        source = upload("small.png", make_image_bytes(width=200, height=150))
        result = resize_image(source, target_w=400)
        self.assertEqual((result.width, result.height), (200, 150))

    def test_allow_upscale(self):
        source = upload("small.png", make_image_bytes(width=200, height=150))
        result = resize_image(source, target_w=400, allow_upscale=True)
        self.assertEqual((result.width, result.height), (400, 300))

    def test_exif_orientation_is_applied(self):
        image = Image.new("RGB", (100, 50), (10, 10, 10))
        exif = image.getexif()
        exif[274] = 6
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", exif=exif)
        source = upload("rotated.jpg", buffer.getvalue(), "image/jpeg")

        result = resize_image(source, target_w=25)
        self.assertEqual((result.width, result.height), (25, 50))

    def test_unreadable_file(self):
        with self.assertRaises(ImageResizeError):
            resize_image(upload("broken.png", b"not an image"))

    def test_unsupported_format(self):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10)).save(buffer, format="GIF")
        with self.assertRaises(ImageResizeError) as ctx:
            resize_image(upload("anim.gif", buffer.getvalue(), "image/gif"))
        self.assertIn("Unsupported", str(ctx.exception))


class ImageResizeFormTests(TestCase):
    def test_valid_with_width_only(self):
        form = ImageResizeForm(
            {"width": "400", "output_format": "keep", "keep_aspect": "on"},
            {"images": [upload()]},
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["width"], 400)
        self.assertEqual(form.cleaned_data["quality"], 85)
        self.assertTrue(form.cleaned_data["keep_aspect"])

    def test_requires_a_target_dimension(self):
        form = ImageResizeForm({}, {"images": [upload()]})
        self.assertFalse(form.is_valid())
        self.assertIn("Enter a width, a height, or both.", str(form.non_field_errors()))

    def test_stretch_requires_both_dimensions(self):
        form = ImageResizeForm({"width": "400"}, {"images": [upload()]})
        self.assertFalse(form.is_valid())
        self.assertIn("Provide both width and height", str(form.non_field_errors()))

    def test_rejects_too_many_files(self):
        files = [upload(f"photo{i}.png") for i in range(MAX_FILES + 1)]
        form = ImageResizeForm({"width": "400"}, {"images": files})
        self.assertFalse(form.is_valid())
        self.assertIn("at most", str(form.errors["images"]))

    def test_rejects_unsupported_extension(self):
        form = ImageResizeForm(
            {"width": "400"},
            {"images": [upload("notes.txt", b"hello", "text/plain")]},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("not a supported image type", str(form.errors["images"]))

    @patch("tools.media_tools.forms_resizer.MAX_FILE_BYTES", 10)
    def test_rejects_oversized_file(self):
        form = ImageResizeForm({"width": "400"}, {"images": [upload()]})
        self.assertFalse(form.is_valid())
        self.assertIn("larger than", str(form.errors["images"]))

    def test_rejects_empty_upload(self):
        form = ImageResizeForm({"width": "400"}, {})
        self.assertFalse(form.is_valid())
        self.assertIn("Choose at least one image", str(form.errors["images"]))


class ImageResizerViewTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_dir)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media_dir, True)
        self.client = Client()

    def _post(self, files=None, **overrides):
        data = {
            "images": files or [upload()],
            "width": "400",
            "keep_aspect": "on",
            "output_format": "keep",
            "quality": "85",
        }
        data.update(overrides)
        return self.client.post(reverse("image_tools:index"), data)

    def _token(self, response):
        return re.search(r"/run/([0-9a-f]{32})/", response.url).group(1)

    def test_index_get(self):
        response = self.client.get(reverse("image_tools:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Image Resizer")
        self.assertContains(response, "Resize Images")

    def test_post_creates_run(self):
        response = self._post()
        self.assertEqual(response.status_code, 302)
        token = self._token(response)

        detail = self.client.get(reverse("image_tools:detail", kwargs={"token": token}))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Resize complete")
        self.assertContains(detail, "photo.png")

        run_dir = Path(self.media_dir) / "image_resizer" / token
        self.assertTrue((run_dir / "manifest.json").is_file())
        self.assertTrue(any(run_dir.glob("*.png")))

    def test_gallery_lists_saved_runs(self):
        token = self._token(self._post())
        response = self.client.get(reverse("image_tools:index"))
        self.assertContains(response, "Gallery")
        self.assertContains(response, reverse("image_tools:detail", kwargs={"token": token}))

    def test_runs_are_not_pruned(self):
        token = self._token(self._post())
        run_dir = Path(self.media_dir) / "image_resizer" / token

        self.client.get(reverse("image_tools:index"))
        self.assertTrue(run_dir.is_dir())

    def test_download_file_inline_and_attachment(self):
        token = self._token(self._post())
        url = reverse("image_tools:file", kwargs={"token": token, "index": 0})

        inline = self.client.get(url)
        self.assertEqual(inline.status_code, 200)
        self.assertEqual(inline["Content-Type"], "image/png")
        self.assertTrue(inline["Content-Disposition"].startswith("inline"))
        body = b"".join(inline.streaming_content)
        inline.close()
        self.assertTrue(body.startswith(b"\x89PNG"))

        attachment = self.client.get(url, {"download": "1"})
        self.assertTrue(attachment["Content-Disposition"].startswith("attachment"))
        attachment.close()

    def test_zip_download(self):
        token = self._token(self._post())
        response = self.client.get(reverse("image_tools:zip", kwargs={"token": token}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")

        archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
        response.close()
        self.assertEqual(archive.namelist(), ["photo.png"])

    def test_zip_deduplicates_names(self):
        files = [upload("photo.png"), upload("photo.png")]
        token = self._token(self._post(files=files))
        response = self.client.get(reverse("image_tools:zip", kwargs={"token": token}))

        archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
        response.close()
        self.assertEqual(sorted(archive.namelist()), ["photo-2.png", "photo.png"])

    def test_unknown_token_returns_404(self):
        response = self.client.get(reverse("image_tools:detail", kwargs={"token": "0" * 32}))
        self.assertEqual(response.status_code, 404)

    def test_unreadable_file_shows_error(self):
        response = self._post(files=[upload("broken.png", b"not an image")])
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "could be processed")

    def test_missing_dimensions_shows_form_error(self):
        response = self.client.post(
            reverse("image_tools:index"),
            {"images": [upload()], "output_format": "keep"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a width, a height, or both.")
