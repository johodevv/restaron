"""Pin the venue's existing audit branch to its authorized release upstream.

No checkout/reset, database access, app imports or URL/credential output.
Check is read-only; repair backs up only the two tracking values before a fetch.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

BRANCH = 'codex/audit-improvements-20261101'
REMOTE = 'origin'
MERGE = 'refs/heads/' + BRANCH
REF = 'refs/remotes/origin/' + BRANCH
ALLOWED_URLS = {'https://github.com/johodevv/restaron',
                'https://github.com/johodevv/restaron.git',
                'git@github.com:johodevv/restaron.git'}


class TargetError(RuntimeError):
    pass


def git(root, *args, optional=False):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=180)
    if result.returncode:
        if optional and result.returncode == 1:
            return None
        # Stderr may contain an authentication URL; don't print it.
        raise TargetError('Git tekshiruvi bajarilmadi. Internet/GitHub kirishi va Git papka ruxsatini tekshiring.')
    return result.stdout.strip()


def inspect(root):
    root = Path(root).resolve()
    if Path(git(root, 'rev-parse', '--show-toplevel')).resolve() != root:
        raise TargetError('Loyihaning asosiy Git papkasini tanlang.')
    branch = git(root, 'symbolic-ref', '--quiet', '--short', 'HEAD')
    if branch != BRANCH:
        raise TargetError('Bu paket faqat ' + BRANCH + ' tarmogi uchun. Boshqa branch ozgartirilmadi.')
    if git(root, 'config', '--get', 'remote.origin.url') not in ALLOWED_URLS:
        raise TargetError('GitHub loyiha manzili mos emas. Hech narsa ozgartirilmadi.')
    state = {'branch': branch,
            'remote': git(root, 'config', '--local', '--get', 'branch.' + branch + '.remote', optional=True),
            'merge': git(root, 'config', '--local', '--get', 'branch.' + branch + '.merge', optional=True)}
    if any(value is not None and not re.fullmatch(r'[A-Za-z0-9/._-]+', value)
           for key, value in state.items()):
        raise TargetError('Git tracking qiymati mos emas. Hech narsa ozgartirilmadi.')
    return state


def repair(root, backup_dir, minimum_commit=None):
    root = Path(root).resolve()
    state = inspect(root)
    backup = Path(backup_dir).resolve()
    if backup == root or root not in backup.parents:
        raise TargetError('Git zaxirasi loyiha ichidagi alohida papkada bolishi kerak.')
    backup.mkdir(parents=True, exist_ok=True)
    record = backup / 'git_tracking_before.json'
    # Never overwrite the evidence from a previous attempt.
    with record.open('x', encoding='utf-8') as handle:
        json.dump(state, handle, ensure_ascii=True, indent=2)
    # Explicit refspec: a wrong old merge setting cannot select the old release.
    git(root, 'fetch', '--no-tags', REMOTE, '+' + MERGE + ':' + REF)
    git(root, 'rev-parse', '--verify', REF + '^{commit}')
    if minimum_commit:
        if not re.fullmatch(r'[0-9a-f]{40}', minimum_commit):
            raise TargetError('Paketning minimal commit qiymati mos emas.')
        git(root, 'merge-base', '--is-ancestor', minimum_commit, REF)
    git(root, 'branch', '--set-upstream-to=' + REMOTE + '/' + BRANCH, BRANCH)
    current = inspect(root)
    if current['remote'] != REMOTE or current['merge'] != MERGE:
        raise TargetError('Git upstream tasdiqlanmadi. Yangilash toxtatildi.')
    return git(root, 'rev-parse', '--short=12', REF)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'repair'))
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--backup-dir', type=Path)
    parser.add_argument('--minimum-commit')
    args = parser.parse_args()
    try:
        inspect(args.root)
        print('Yangilash manbasi: origin/' + BRANCH)
        if args.action == 'repair':
            if args.backup_dir is None:
                raise TargetError('Git tracking zaxira papkasi berilmagan.')
            revision = repair(args.root, args.backup_dir, args.minimum_commit)
            print('GitHub target tasdiqlandi: ' + revision)
        else:
            print('Target tekshirildi. Yangilashda tracking zaxiralanib shu tarmoqqa sozlanadi; hozir fayllar ozgarmadi.')
        return 0
    except TargetError as exc:
        print('XATO: ' + str(exc))
        return 1
    except (OSError, subprocess.TimeoutExpired):
        # No raw exceptions: Git/auth/network errors can carry credentials.
        print('XATO: Target tekshirilmadi yoki GitHub dan olinmadi. Audit branch, loyiha manzili, Internet va GitHub kirishini tekshiring. Server va baza ozgartirilmadi.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
