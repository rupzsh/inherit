import asyncio
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import asynccontextmanager
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from providers import KEYS, parse, request
from store import ROOT


@asynccontextmanager
async def connect(home, space):
    params = StdioServerParameters(command=str(ROOT/'memory'), args=['mcp','--space',space],
                                  env={'MEMORY_HOME':home})
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            yield client


async def recall(client, query):
    result = await client.call_tool('recall', {'query':query})
    assert not result.isError, result
    return json.loads(result.content[0].text)


class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_mcp(self):
        with tempfile.TemporaryDirectory() as home:
            def run(*args):
                return subprocess.check_output([str(ROOT/'memory'), *args],
                        env=dict(os.environ, MEMORY_HOME=home), text=True)
            async with connect(home, 'red') as client:
                tools = await client.list_tools()
                self.assertEqual({t.name for t in tools.tools}, {'recall','remember'})
                self.assertEqual(await recall(client,'bird'), [])
                result = await client.call_tool('remember', {'text':'My bird is named Fern72.'})
                self.assertFalse(result.isError)
                self.assertIn('Fern72', str(await recall(client, 'bird')))
            async with connect(home, 'blue') as client:
                self.assertEqual(await recall(client, 'bird'), [])
            async with connect(home, 'red') as client:
                self.assertIn('Fern72', str(await recall(client, 'bird')))
                await asyncio.to_thread(run, 'forget','1','--space','red')
                self.assertEqual(await recall(client,'bird'), [])
                await asyncio.to_thread(run, 'remember','Our new bird is Robin87','--space','red')
                self.assertIn('Robin87', str(await recall(client,'bird')))
            self.assertEqual(os.stat(home+'/red/red.sqlite3').st_mode & 0o077, 0)

    def test_adapters(self):
        with patch.dict(os.environ, {k:'fake-test-token' for k in KEYS.values()}):
            for provider in [*KEYS, 'local', 'ollama']:
                url, headers, body = request(provider,'example',8888,'hello',[{'excerpt':'Fern'}])
                self.assertIn('Fern',json.dumps(body))
                self.assertNotIn('fake-test-token',url+json.dumps(body))
                if provider in KEYS:
                    self.assertTrue(url.startswith('https://'))
                    self.assertIn('fake-test-token',str(headers))
                else:
                    self.assertTrue(url.startswith('http://127.0.0.1:8888/'))
                    self.assertFalse(headers)
        for name, data in [('openai',{'choices':[{'message':{'content':'yes'}}]}),
                           ('gemini',{'candidates':[{'content':{'parts':[{'text':'yes'}]}}]}),
                           ('anthropic',{'content':[{'type':'text','text':'yes'}]}),
                           ('ollama',{'message':{'content':'yes'}})]:
            self.assertEqual(parse(name,data),'yes')


if __name__=='__main__':
    unittest.main()
