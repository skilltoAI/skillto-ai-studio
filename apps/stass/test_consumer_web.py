"""Exercise the STASS browser endpoint without credentials or a network connection."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from starlette.requests import Request

import web_ui


class StorefrontTests(unittest.TestCase):
    def test_local_only_no_store_and_private_errors(self):
        async def post(endpoint, host='localhost', peer='127.0.0.1'):
            body = b'{"library":"stcomp","query":"demo"}'

            async def receive():
                return {'type': 'http.request', 'body': body}

            request = Request({
                'type': 'http', 'method': 'POST', 'scheme': 'http', 'path': '/STASS/api/v1/ai-assets/storefront',
                'path_params': {'path': 'api/v1/ai-assets/storefront'}, 'client': (peer, 9000),
                'query_string': b'', 'server': (host, 8080),
                'headers': [(b'host', host.encode()), (b'content-type', b'application/json'),
                            (b'content-length', str(len(body)).encode())],
            }, receive)
            response = await endpoint(request)
            content = b''.join([chunk async for chunk in response.body_iterator])
            self.assertEqual(response.headers['cache-control'], 'no-store')
            return response.status_code, json.loads(content)

        modules = {'browser_profiles': SimpleNamespace(BrowserProfiles=None), 'rewrite_voice': SimpleNamespace()}
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ), patch.dict(sys.modules, modules), \
                patch('consumer_catalog.search', return_value={'items': []}) as search:
            endpoint = web_ui.create_endpoint(None, None, None,
                SimpleNamespace(MotionMixin=type('Motion', (), {})),
                SimpleNamespace(WorkbenchMixin=type('Workbench', (), {})), Path(temp))
            self.assertEqual(asyncio.run(post(endpoint, host='other.test'))[0], 403)
            self.assertEqual(asyncio.run(post(endpoint, peer='192.0.2.1'))[0], 403)
            search.assert_not_called()
            self.assertEqual(asyncio.run(post(endpoint)), (200, {'items': []}))
            search.assert_called_once_with({'library': 'stcomp', 'query': 'demo'})
            search.side_effect = ValueError('private diagnostic')
            status, error = asyncio.run(post(endpoint))
            self.assertEqual(status, 503)
            self.assertNotIn('private', error['error'])
            endpoint.close()
