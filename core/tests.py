import importlib
import sys
from types import ModuleType
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import Client, TestCase, override_settings
from django.urls import clear_url_caches, path

from core.tool_registry import (
    ToolManifest,
    get_registered_tools,
    get_tool_by_slug,
    get_tool_categories,
    load_manifest_entry,
)


class PlatformSettingsTests(TestCase):
    """Verify local platform settings and filesystem structures."""

    def test_database_is_local_sqlite_in_data_dir(self):
        default_db = settings.DATABASES['default']
        self.assertEqual(default_db['ENGINE'], 'django.db.backends.sqlite3')
        from pathlib import Path
        db_path = Path(default_db['NAME'])
        self.assertEqual(db_path.parent.resolve(), settings.DATA_DIR.resolve())
        self.assertTrue(db_path.name.endswith('db.sqlite3'))

    def test_storage_directories_exist(self):
        self.assertTrue(settings.DATA_DIR.exists())
        self.assertTrue(settings.MEDIA_ROOT.exists())
        self.assertTrue(settings.TEMP_DIR.exists())

    def test_allowed_hosts_includes_loopback(self):
        self.assertIn('127.0.0.1', settings.ALLOWED_HOSTS)
        self.assertIn('localhost', settings.ALLOWED_HOSTS)


class HomePageScaffoldTests(TestCase):
    """Verify scaffold homepage rendering and empty state."""

    def setUp(self):
        self.client = Client()

    @override_settings(TOOL_MANIFESTS=[])
    def test_empty_state_homepage(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('my_toolkit', content)
        self.assertIn('No tools registered yet', content)
        self.assertIn('tools/', content)

    def test_tailwind_cdn_present(self):
        response = self.client.get('/')
        content = response.content.decode('utf-8')
        expected_script = '<script src="https://cdn.tailwindcss.com?plugins=forms,container-queries"></script>'
        self.assertIn(expected_script, content)

    def test_stitch_design_assets_and_command_palette(self):
        response = self.client.get('/')
        content = response.content.decode('utf-8')
        self.assertIn('Inter', content)
        self.assertIn('JetBrains+Mono', content)
        self.assertIn('Material+Symbols+Outlined', content)
        self.assertIn('tailwind.config =', content)
        self.assertIn('id="command-palette-backdrop"', content)
        self.assertIn('css/app.css', content)
        self.assertIn('js/app.js', content)


class ToolRegistryTests(TestCase):
    """Test ToolManifest validation and dynamic discovery."""

    def setUp(self):
        # Create a mock urlconf module for tests
        self.test_urls_module_name = 'tools.mock_test_urls'
        mock_module = ModuleType(self.test_urls_module_name)
        mock_module.urlpatterns = [
            path('', lambda request: HttpResponse("Tool Root"), name='tool-index'),
        ]
        sys.modules[self.test_urls_module_name] = mock_module

    def tearDown(self):
        sys.modules.pop(self.test_urls_module_name, None)

    def test_manifest_validation_valid(self):
        manifest = ToolManifest(
            slug='test_tool',
            name='Test Tool',
            description='A test tool description.',
            category='Testing',
            keywords=('test', 'mock'),
            urlconf=self.test_urls_module_name,
            order=10,
        )
        # Should not raise
        manifest.clean()

    def test_manifest_validation_invalid_slug(self):
        invalid_slugs = ['', 'Test Tool', 'test/tool', 'test!tool', 'tool_Name']
        for bad_slug in invalid_slugs:
            with self.subTest(slug=bad_slug):
                manifest = ToolManifest(
                    slug=bad_slug,
                    name='Tool',
                    description='Desc',
                    category='Cat',
                    urlconf=self.test_urls_module_name,
                )
                with self.assertRaises(ImproperlyConfigured):
                    manifest.clean()

    def test_manifest_validation_invalid_urlconf(self):
        manifest = ToolManifest(
            slug='broken_urlconf',
            name='Broken URLconf',
            description='Desc',
            category='Cat',
            urlconf='tools.nonexistent_urls_module_123',
        )
        with self.assertRaises(ImproperlyConfigured):
            manifest.clean()

    def test_load_manifest_entry_invalid_format(self):
        with self.assertRaises(ImproperlyConfigured):
            load_manifest_entry('invalid_format_without_colon')

    def test_load_single_tool_manifest(self):
        mock_manifest_mod = ModuleType('tools.mock_app.manifest')
        single_tool = ToolManifest(
            slug='single_tool',
            name='Single Tool',
            description='Single tool description',
            category='Utilities',
            urlconf=self.test_urls_module_name,
        )
        mock_manifest_mod.TOOL = single_tool
        sys.modules['tools.mock_app.manifest'] = mock_manifest_mod

        try:
            loaded = load_manifest_entry('tools.mock_app.manifest:TOOL')
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].slug, 'single_tool')
        finally:
            sys.modules.pop('tools.mock_app.manifest', None)

    def test_load_multi_tool_manifest_iterable(self):
        mock_manifest_mod = ModuleType('tools.multi_app.manifest')
        tool1 = ToolManifest(
            slug='tool_one',
            name='Tool One',
            description='First tool in multi-tool app',
            category='Media',
            urlconf=self.test_urls_module_name,
            order=2,
        )
        tool2 = ToolManifest(
            slug='tool_two',
            name='Tool Two',
            description='Second tool in multi-tool app',
            category='Media',
            urlconf=self.test_urls_module_name,
            order=1,
        )
        mock_manifest_mod.TOOLS = [tool1, tool2]
        sys.modules['tools.multi_app.manifest'] = mock_manifest_mod

        try:
            loaded = load_manifest_entry('tools.multi_app.manifest:TOOLS')
            self.assertEqual(len(loaded), 2)
            self.assertEqual([t.slug for t in loaded], ['tool_one', 'tool_two'])
        finally:
            sys.modules.pop('tools.multi_app.manifest', None)

    def test_duplicate_slug_detection(self):
        mock_mod = ModuleType('tools.dups.manifest')
        tool_a = ToolManifest(
            slug='duplicate_slug',
            name='Tool A',
            description='First',
            category='Testing',
            urlconf=self.test_urls_module_name,
        )
        tool_b = ToolManifest(
            slug='duplicate_slug',
            name='Tool B',
            description='Second with same slug',
            category='Testing',
            urlconf=self.test_urls_module_name,
        )
        mock_mod.TOOLS = [tool_a, tool_b]
        sys.modules['tools.dups.manifest'] = mock_mod

        try:
            with override_settings(TOOL_MANIFESTS=['tools.dups.manifest:TOOLS']):
                with self.assertRaises(ImproperlyConfigured) as ctx:
                    get_registered_tools()
                self.assertIn("Duplicate tool slug detected: 'duplicate_slug'", str(ctx.exception))
        finally:
            sys.modules.pop('tools.dups.manifest', None)

    def test_ordering_and_categories(self):
        mock_mod = ModuleType('tools.ordered.manifest')
        t1 = ToolManifest(slug='b_tool', name='B Tool', description='d', category='Text', urlconf=self.test_urls_module_name, order=50)
        t2 = ToolManifest(slug='a_tool', name='A Tool', description='d', category='Media', urlconf=self.test_urls_module_name, order=10)
        t3 = ToolManifest(slug='c_tool', name='C Tool', description='d', category='Media', urlconf=self.test_urls_module_name, order=50)
        mock_mod.TOOLS = [t1, t2, t3]
        sys.modules['tools.ordered.manifest'] = mock_mod

        try:
            with override_settings(TOOL_MANIFESTS=['tools.ordered.manifest:TOOLS']):
                registered = get_registered_tools()
                self.assertEqual([t.slug for t in registered], ['a_tool', 'b_tool', 'c_tool'])
                categories = get_tool_categories()
                self.assertEqual(categories, ['Media', 'Text'])
                self.assertEqual(get_tool_by_slug('a_tool').name, 'A Tool')
                self.assertIsNone(get_tool_by_slug('unknown_tool'))
        finally:
            sys.modules.pop('tools.ordered.manifest', None)


class DynamicToolIntegrationTests(TestCase):
    """Test integration of registered tools with homepage and routing."""

    def setUp(self):
        self.tool_urls_module = 'tools.demo.urls'
        mock_urls = ModuleType(self.tool_urls_module)
        mock_urls.urlpatterns = [
            path('', lambda req: HttpResponse("Hello from Demo Tool"), name='index'),
        ]
        sys.modules[self.tool_urls_module] = mock_urls

        self.demo_manifest_module = 'tools.demo.manifest'
        mock_manifest = ModuleType(self.demo_manifest_module)
        mock_manifest.TOOLS = [
            ToolManifest(
                slug='demo_resizer',
                name='Demo Image Resizer',
                description='Quickly resize images locally.',
                category='Image',
                keywords=('resize', 'media'),
                urlconf=self.tool_urls_module,
                order=1,
            ),
            ToolManifest(
                slug='demo_converter',
                name='Demo Audio Converter',
                description='Convert audio files locally.',
                category='Audio',
                keywords=('audio', 'convert'),
                urlconf=self.tool_urls_module,
                order=2,
            ),
        ]
        sys.modules[self.demo_manifest_module] = mock_manifest

    def tearDown(self):
        sys.modules.pop(self.tool_urls_module, None)
        sys.modules.pop(self.demo_manifest_module, None)
        clear_url_caches()

    def test_registered_tools_displayed_on_homepage(self):
        with override_settings(TOOL_MANIFESTS=['tools.demo.manifest:TOOLS']):
            response = self.client.get('/')
            self.assertEqual(response.status_code, 200)
            content = response.content.decode('utf-8')
            self.assertIn('Demo Image Resizer', content)
            self.assertIn('Demo Audio Converter', content)
            self.assertIn('/tools/demo_resizer/', content)
            self.assertIn('/tools/demo_converter/', content)

    def test_category_and_search_filter(self):
        with override_settings(TOOL_MANIFESTS=['tools.demo.manifest:TOOLS']):
            # Filter by category
            res_cat = self.client.get('/?category=Audio')
            self.assertEqual(res_cat.status_code, 200)
            cat_tool_names = [t.name for t in res_cat.context['tools']]
            self.assertIn('Demo Audio Converter', cat_tool_names)
            self.assertNotIn('Demo Image Resizer', cat_tool_names)

            # Filter by keyword query
            res_q = self.client.get('/?q=resize')
            self.assertEqual(res_q.status_code, 200)
            q_tool_names = [t.name for t in res_q.context['tools']]
            self.assertIn('Demo Image Resizer', q_tool_names)
            self.assertNotIn('Demo Audio Converter', q_tool_names)

    def test_tool_route_execution(self):
        with override_settings(TOOL_MANIFESTS=['tools.demo.manifest:TOOLS']):
            # Reload root urls to mount the dynamic tool urls
            import my_toolkit.urls
            importlib.reload(my_toolkit.urls)
            clear_url_caches()

            response = self.client.get('/tools/demo_resizer/')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content.decode('utf-8'), 'Hello from Demo Tool')

        # Reset urls back after test
        import my_toolkit.urls
        importlib.reload(my_toolkit.urls)
        clear_url_caches()


class PlatformViewsTests(TestCase):
    """Verify core platform views (saved results, categories)."""

    def setUp(self):
        self.client = Client()

    def test_saved_results_renders(self):
        response = self.client.get('/saved-results/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('Saved Results', content)
        self.assertIn('No saved results yet', content)

    def test_category_view_renders(self):
        response = self.client.get('/category/Media/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('Media Tools', content)


class StarterTemplatesTests(TestCase):
    """Verify that all 4 reusable tool workspace starter templates compile and render without errors."""

    def test_starter_templates_render(self):
        from django.template.loader import render_to_string
        starter_templates = [
            'tool_starter_templates/file_batch_workspace.html',
            'tool_starter_templates/text_media_workspace.html',
            'tool_starter_templates/url_inspector_workspace.html',
            'tool_starter_templates/transcript_viewer_workspace.html',
        ]
        for tmpl in starter_templates:
            with self.subTest(template=tmpl):
                rendered = render_to_string(tmpl, {})
                self.assertIn('my_toolkit', rendered)
                self.assertIn('Workspace', rendered)
