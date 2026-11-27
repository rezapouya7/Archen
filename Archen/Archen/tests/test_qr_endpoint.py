# PATH: /Archen/Archen/tests/test_qr_endpoint.py
"""
QR endpoint must not reflect caller input as markup.

``orders.qr_image_svg`` is unauthenticated. Its failure branch interpolated the
raw URL segment into an SVG <text> node, so a crafted request produced
``<text ...><img src=x onerror=alert(1)></text>`` in the response body.
"""

import sys
from unittest import mock

from django.test import TestCase

QR_URL = '/orders/qr/{code}.svg'


class QrFallbackEscapingTests(TestCase):
    """Force the fallback branch and assert the payload is escaped."""

    def setUp(self):
        # Make the real generator fail deterministically so the fallback runs.
        patcher = mock.patch.dict(sys.modules, {'qrcode': None})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_markup_payload_is_escaped(self):
        payload = '%3Cimg%20src%3Dx%20onerror%3Dalert(1)%3E'
        response = self.client.get(QR_URL.format(code=payload))

        self.assertEqual(response.status_code, 200)
        body = response.content.decode('utf-8', 'ignore')

        self.assertNotIn('<img src=x onerror=alert(1)>', body,
                         'raw markup was reflected into the SVG response')
        self.assertIn('&lt;img', body, 'payload should be present but escaped')

    def test_quote_and_ampersand_are_escaped(self):
        # NOTE: "/" cannot appear in the <str:> URL segment, so the payload is
        # written without a closing tag; escaping is what we assert on.
        payload = '%22%3E%3Cscript%3Ea%26b%3C'
        body = self.client.get(QR_URL.format(code=payload)).content.decode('utf-8', 'ignore')
        self.assertNotIn('<script>', body)
        self.assertIn('&amp;', body)
        self.assertIn('&quot;', body)

    def test_fallback_is_still_well_formed_svg(self):
        body = self.client.get(QR_URL.format(code='ABC123')).content.decode('utf-8', 'ignore')
        self.assertTrue(body.lstrip().startswith('<?xml'))
        self.assertIn('<svg', body)
        self.assertIn('ABC123', body)
        self.assertIn('QR placeholder', body)

    def test_content_type_is_svg(self):
        response = self.client.get(QR_URL.format(code='ABC123'))
        self.assertIn('image/svg+xml', response['Content-Type'])


class QrGenerationTests(TestCase):
    """The happy path must still produce a real QR code."""

    def test_returns_generated_svg(self):
        response = self.client.get(QR_URL.format(code='serial-001'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('image/svg+xml', response['Content-Type'])
        body = response.content.decode('utf-8', 'ignore')
        self.assertIn('<svg', body)
        self.assertNotIn('QR placeholder', body)
