import json
import sys
import yaml
import re
import requests
import subprocess


def _get_all_actions(data):
    match data:
        case dict():
            for key, value in data.items():
                if key == 'uses':
                    yield value
                yield from _get_all_actions(value)
        case list():
            for value in data:
                yield from _get_all_actions(value)


def _get_last_release(action):
    data = json.loads(subprocess.run([
        'gh', 'release', 'list', '-R', action,
        '--exclude-drafts',
        '--exclude-pre-releases',
        '--json', 'name,tagName,isLatest',
        '--jq', '.[] | select(.isLatest)',
    ], check=True, stdout=subprocess.PIPE, text=True).stdout)
    return data['name'], data['tagName']


def _get_tag_commit_hash(repo, tag):
    data = json.loads(subprocess.run([
        'gh', 'api', f'repos/{repo}/git/refs/tags/{tag}',
        '--jq', '.object',
    ], check=True, stdout=subprocess.PIPE, text=True).stdout)
    sha = data['sha']
    if data['type'] == 'tag':
        data = json.loads(subprocess.run([
            'gh', 'api', f'repos/{repo}/git/tags/{sha}',
            '--jq', '.object',
        ], check=True, stdout=subprocess.PIPE, text=True).stdout)
        sha = data['sha']
    return sha


def main():
    with open(sys.argv[1], 'r') as f:
        workflow = yaml.safe_load(f)

    actions = set(_get_all_actions(workflow))

    subs = {}
    for action in actions:
        name, pin = action.split('@')
        owner, repo, *other = name.split('/')
        repo = f'{owner}/{repo}'
        path = '/'.join(other)
        if path:
            continue
        latest_version, latest_tag = _get_last_release(repo)
        sha = _get_tag_commit_hash(repo, latest_tag)
        latest = f'{name}@{sha}  # {latest_version}'
        print(f'{action} → {latest}')
        subs[name] = latest

    with open(sys.argv[1], 'r') as f:
        src = f.read()

    def repl(m):
        name = m.group(1)
        sub = subs.get(m.group(1), None)
        sub = f'uses: {sub}' if sub is not None else m.group(0)
        print(f'{m.group(0)} → {sub}')
        return sub

    src = re.sub(r'uses:\s+(\S+)@\w+(\s+#\s+v\S+)?', repl, src)

    with open(sys.argv[1], 'w') as f:
        f.write(src)

if __name__ == '__main__':
    main()
