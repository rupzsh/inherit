"""Project-scoped input for local command hooks. No transcript access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import sys
from store import ROOT, Store, check

FILES = {'codex': '.codex/hooks.json', 'claude': '.claude/settings.local.json',
         'cursor': '.cursor/hooks.json'}


def config(app, project, space):
    cursor = app == 'cursor'
    names = ('beforeSubmitPrompt','afterAgentResponse') if cursor else ('UserPromptSubmit','Stop')
    result = {'hooks': {}}
    if cursor:
        result['version'] = 1
    for event in names:
        command = shlex.join([str(ROOT/'memory'), 'capture', app, str(project), space, event])
        script = {'type':'command', 'command':command, 'timeout':4}
        result['hooks'][event] = [script] if cursor else [{'hooks':[script]}]
    return result


def setup():
    parser = argparse.ArgumentParser(description='Print project hooks or create a new config with --enable')
    parser.add_argument('app', choices=FILES)
    parser.add_argument('project', type=Path)
    parser.add_argument('--space', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--enable', action='store_true')
    mode.add_argument('--disable', action='store_true')
    args = parser.parse_args(sys.argv[2:])
    project = args.project.resolve()
    if not project.is_dir() or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,47}',args.space):
        parser.error('Provide a project directory and a valid lowercase space name.')
    target = project / FILES[args.app]
    body = json.dumps(config(args.app,project,args.space), indent=2)+'\n'
    if target.parent.is_symlink() or target.is_symlink():
        parser.error('Refusing symlinked settings.')
    if args.disable:
        if not target.is_file() or target.read_bytes()!=body.encode():
            parser.error('Config missing or changed. Remove only the memory capture entries manually.')
        target.unlink()
        print('Removed capture settings. Restart the app. Saved conversations are unchanged.')
    elif args.enable:
        target.parent.mkdir(mode=0o700, exist_ok=True)
        try:
            with target.open('x') as out:
                out.write(body)
        except FileExistsError:
            parser.error(f'{target} exists. Run without --enable and merge the two hook entries manually.')
        print(f'Created {target}. Review and trust the hooks in the app. Keep this file local.')
    else:
        print(body,end='')


def capture(app, project, space, event, payload):
    if not re.fullmatch('[a-z0-9][a-z0-9_-]{0,47}',space) or app not in FILES:
        return
    if payload.get('hook_event_name', event) != event or payload.get('agent_id'):
        return
    cursor = app == 'cursor'
    roots = payload.get('workspace_roots') if cursor else [payload.get('cwd')]
    if not isinstance(roots,list) or len(roots)!=1 or not roots[0] or str(Path(roots[0]).resolve())!=project:
        return
    session = payload.get('conversation_id' if cursor else 'session_id')
    turn = payload.get('generation_id' if cursor else 'turn_id')
    # Claude Stop can omit the turn ID. Pair with the most recent pending prompt.
    if app=='claude':
        turn = 'latest'
    if not all(isinstance(x,str) and x for x in (turn,session)):
        return
    key = hashlib.sha256(json.dumps([app,project,session,turn]).encode()).hexdigest()
    store = Store(Path(os.environ['MEMORY_HOME'])/space, space)
    try:
        db = store.db
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('''CREATE TABLE IF NOT EXISTS pending (
                key TEXT PRIMARY KEY, text TEXT, created INTEGER DEFAULT (unixepoch()))''')
            db.execute('DELETE FROM pending WHERE created < unixepoch()-86400')
            if event in ('UserPromptSubmit','beforeSubmitPrompt'):
                db.execute('DELETE FROM pending WHERE key=?',(key,))
                try:
                    prompt = check(payload.get('prompt'))
                except ValueError:
                    return
                db.execute('INSERT INTO pending(key,text) VALUES (?,?)',(key,prompt))
            elif event in ('Stop','afterAgentResponse'):
                row = db.execute('SELECT text FROM pending WHERE key=?',(key,)).fetchone()
                if not row:
                    return
                db.execute('DELETE FROM pending WHERE key=?',(key,))
                try:
                    answer = check(payload.get('text' if cursor else 'last_assistant_message'))
                except ValueError:
                    return
                db.execute('INSERT INTO turns(prompt,answer) VALUES (?,?)',(row[0],answer))
    finally:
        store.close()


if __name__ == '__main__':
    if sys.argv[1]=='hooks':
        setup()
    else:
        try:
            payload = json.loads(sys.stdin.buffer.read(4_000_001))
            if isinstance(payload,dict):
                capture(*sys.argv[2:],payload)
        except (OSError,ValueError,TypeError,sqlite3.Error,RecursionError):
            print('Local memory skipped this event.',file=sys.stderr)
        print('{"continue":true}' if sys.argv[-1]=='beforeSubmitPrompt' else '{}')
