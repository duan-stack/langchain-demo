import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase, main
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import create_app
from settings import DEEPSEEK, Settings, load_settings


class FakeDeepSeek(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.last = (self.path, self.headers['Authorization'], body)
        question = body['messages'][-1]['content']
        failed = question == 'fail'
        message = {'role': 'assistant', 'content': '模拟回答', 'reasoning_content': 'private-text'}
        if body.get('tools') and question != 'no-search':
            def ref(url):
                return {'type': 'url_citation', 'url_citation': {
                    'url': url, 'title': '示例来源', 'start_index': 0, 'end_index': 2}}
            message['annotations'] = [ref('https://example.org/')] * 2 + [ref('javascript:alert(1)')]
            message['server_tool_calls'] = [{'calls': [{'status': 'completed', 'signature': 'private-text'}]}]
        data = {'id': 'chatcmpl-test', 'object': 'chat.completion', 'model': 'deepseek-flash',
                'created': 1700000000, 'choices': [{'message': message, 'index': 0, 'finish_reason': 'stop'}]}
        if failed:
            data = {'error': {'message': 'private-text'}}
        self.send_response(401 if failed else 200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())


class DemoTest(TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(('127.0.0.1', 0), FakeDeepSeek)
        cls.server = server
        Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        settings = Settings('deepseek-flash', f'http://127.0.0.1:{server.server_port}', 'test-key')
        cls.client = cls.enterClassContext(TestClient(create_app(settings)))

    def test_settings(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as tmp, patch.dict(os.environ, {}, clear=True):
            path = Path(tmp) / 'application.yml'
            self.assertFalse(load_settings(path).api_key)
            path.write_text('spring:\n  ai:\n    openai:\n      api-key: ${AI_API_KEY:from-java}\n'
                            '      chat:\n        model: ${AI_MODEL:example}\n', encoding='utf-8')
            config = load_settings(path)
            self.assertEqual(config.api_key, 'from-java')
            self.assertNotIn('from-java', repr(config))
            self.assertEqual(config.model, 'example')
            os.environ['AI_BASE_URL'] = 'https://api.deepseek.com.example.org'
            self.assertFalse(load_settings(path).api_key)
            os.environ['AI_API_KEY'] = 'override'
            self.assertEqual(load_settings(path).api_key, 'override')

    def test_home_and_model(self):
        self.assertIn('联网搜索', self.client.get('/').text)
        info = self.client.get('/api/model')
        self.assertNotIn('test-key', info.text)
        self.assertTrue(info.json()['configured'])

    def test_plain_chat(self):
        result = self.client.post('/api/chat', json={'message': '你好 {name}'})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['answer'], '模拟回答')
        path, auth, sent = self.server.last
        self.assertEqual((path, auth), ('/chat/completions', 'Bearer test-key'))
        self.assertEqual(sent['messages'][1]['content'], '你好 {name}')
        self.assertEqual(sent['thinking'], {'type': 'disabled'})
        self.assertNotIn('tools', sent)
        self.assertNotIn('private-text', result.text)

    def test_search_and_thinking(self):
        result = self.client.post('/api/chat', json={'message': 'search', 'web_search': True, 'thinking': True})
        self.assertEqual(result.status_code, 200, result.text)
        sent = self.server.last[2]
        self.assertEqual(sent['thinking'], {'type': 'enabled'})
        self.assertEqual(sent['tools'], [{'type': 'deepseek_web_search'}, {'type': 'deepseek_read_url'}])
        self.assertTrue(result.json()['web_used'])
        self.assertEqual(result.json()['sources'], [{'title': '示例来源', 'url': 'https://example.org/'}])
        self.assertNotIn('private-text', result.text)

    def test_no_search_claim_without_evidence(self):
        result = self.client.post('/api/chat', json={'message': 'no-search', 'web_search': True})
        self.assertFalse(result.json()['web_used'])

    def test_validation_and_missing_key(self):
        for msg in [' ', 'a' * 4001, None]:
            self.assertEqual(self.client.post('/api/chat', json={'message': msg}).status_code, 400)
        with TestClient(create_app(Settings('deepseek-flash', DEEPSEEK, ''))) as client:
            self.assertFalse(client.get('/api/model').json()['configured'])
            self.assertEqual(client.post('/api/chat', json={'message': 'test'}).status_code, 503)

    def test_upstream_failure(self):
        result = self.client.post('/api/chat', json={'message': 'fail'})
        self.assertEqual(result.status_code, 502)
        self.assertNotIn('private-text', result.text)


if __name__ == '__main__':
    main()
