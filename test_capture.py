import asyncio
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from capture import FILES, ROOT
from test_connector import connect, recall


def exercise(folder):
    base = Path(folder)
    project = base/"Jane's project"
    project.mkdir()
    home = base/'local'
    env = dict(os.environ, MEMORY_HOME=str(home))
    for app, path in FILES.items():
        command = [str(ROOT/'memory'),'hooks',app,str(project),'--space','demo','--enable']
        subprocess.run(command, env=env, check=True, capture_output=True)
        original = (project/path).read_text()
        assert subprocess.run(command,env=env,capture_output=True).returncode != 0
        assert (project/path).read_text()==original
        hooks = json.loads(original)['hooks']
        cursor = app=='cursor'
        def fire(i,other=False,**extra):
            name = list(hooks)[i]
            spec = hooks[name][0]
            script = spec if cursor else spec['hooks'][0]
            cwd = str(base if other else project)
            event = dict(hook_event_name=name, session_id='s',turn_id='t',conversation_id='c',
                         generation_id='g',cwd=cwd,workspace_roots=[cwd],**extra)
            if app=='claude' and i:
                del event['turn_id']
            response = subprocess.check_output(script['command'], shell=True, env=env, cwd=project,
                                               text=True, input=json.dumps(event))
            assert json.loads(response)==({'continue':True} if cursor and i==0 else {})
        fire(0,True,prompt='out of scope')
        fire(1,text='wrong',last_assistant_message='wrong')
        fire(0,prompt=app+' telescope',attachments=[{'file_path':'excluded'}])
        fire(1,**{'text' if cursor else 'last_assistant_message':app+' Finch72'})
        fire(1,text='duplicate',last_assistant_message='duplicate')
        disable = command[:-1]+['--disable']
        (project/path).write_text(original+' ')
        assert subprocess.run(disable,env=env,capture_output=True).returncode != 0
        assert (project/path).read_text() == original+' '
        (project/path).write_text(original)
        subprocess.run(disable,env=env,check=True,capture_output=True)
        assert not (project/path).exists()
    with sqlite3.connect(home/'demo/demo.sqlite3') as db:
        assert db.execute('SELECT prompt,answer FROM turns ORDER BY id').fetchall()==[
                (app+' telescope',app+' Finch72') for app in FILES]
        assert not db.execute('SELECT * FROM pending').fetchall()


class Capture(unittest.IsolatedAsyncioTestCase):
    async def test_all_hooks(self):
        with tempfile.TemporaryDirectory() as folder:
            await asyncio.to_thread(exercise,folder)
            async with connect(str(Path(folder)/'local'),'demo') as client:
                result = await recall(client,'telescope Finch72')
                for app in FILES:
                    self.assertIn(app+' Finch72',str(result))


if __name__=='__main__':
    unittest.main()
