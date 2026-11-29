"""prose-budget — リポジトリの文章（.md）が膨らんでいないかを検査する。

使い方: prose-budget [--list] [--staged] [リポジトリのパス（省略時は今のフォルダ）]

リポジトリ直下の prose-budget.toml に「パスの型 = 合計文字数の上限」を並べる。例:
    "AGENTS.md" = 2200
    "docs/solutions/**" = 3000
    "docs/reports/**" = 0
.md は上から最初に合った行に数える。どの行にも合わない .md と、合計が上限を超えた行は NG になり、終了コード 1。
シンボリックリンクと .gitignore で外したファイルは数えない。--list は各行の 合計/上限 を出す。
--staged は作業フォルダでなく git の索引（次のコミットの中身）を数える。prose-budget.toml も索引のものを読み、追跡していないファイルは見ない。
"""

import subprocess
import sys
import tomllib
from pathlib import Path, PurePosixPath

TABLE = 'prose-budget.toml'
SYMLINK_MODE = '120000'
DISTILL = """文章を増やす前に、次の順で凝縮する:
  1. 機械判定・定型化できる → ガード・コマンド・テストへ吸収する
  2. 実例・台帳・好み → 構造化データ（toml・json・承認済みの実物）へ足す
  3. 普遍的な原則 → 既存の短い行を 1 行磨いて上書きする
  4. 完了した事・経緯 → 消す（Git 履歴に残る）
表に行を足す・上限を上げる変更は owner の ok が要る。別の PR に分けて理由を書く。"""


def git_output(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, check=True).stdout


def working_tree_markdown(repo):
    out = git_output(repo, 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', '*.md').decode()
    files = {}
    for rel in sorted(set(filter(None, out.split('\0')))):
        path = repo / rel
        if path.is_file() and not path.is_symlink():
            files[rel] = path.read_bytes()
    return files


def staged_blobs(repo, pathspec):
    out = git_output(repo, 'ls-files', '-s', '-z', '--', pathspec).decode()
    files = {}
    for entry in filter(None, out.split('\0')):
        info, rel = entry.split('\t', 1)
        mode, sha, _stage = info.split()
        if mode != SYMLINK_MODE:
            files[rel] = git_output(repo, 'cat-file', 'blob', sha)
    return files


def read_table(repo, staged):
    if staged:
        return staged_blobs(repo, TABLE).get(TABLE)
    path = repo / TABLE
    return path.read_bytes() if path.is_file() else None


def measure(files, table):
    totals = {pattern: 0 for pattern in table}
    unlisted = []
    unreadable = []
    for rel, data in files.items():
        try:
            size = len(data.decode('utf-8').replace('\r\n', '\n'))  # 改行は CRLF でも 1 字
        except UnicodeDecodeError:
            unreadable.append(rel)
            continue
        pattern = next((p for p in table if PurePosixPath(rel).full_match(p)), None)
        if pattern is None:
            unlisted.append(rel)
        else:
            totals[pattern] += size
    return totals, unlisted, unreadable


def main(argv):
    # PurePosixPath.full_match は 3.13 から。古い Python が直接呼んだ時に AttributeError でなく理由を出す。
    if sys.version_info < (3, 13):  # noqa: UP036
        print('NG Python 3.13 以上が要る', file=sys.stderr)
        return 1
    if any(a in ('-h', '--help') for a in argv):
        print(__doc__.strip())
        return 0
    show = '--list' in argv
    staged = '--staged' in argv
    args = [a for a in argv if a not in ('--list', '--staged')]
    repo = Path(args[0] if args else '.').resolve()
    table_path = repo / TABLE
    table_data = read_table(repo, staged)
    if table_data is None:
        print(f'NG {repo}: {TABLE} がありません。リポジトリ直下に作り、今ある .md を全部載せる。', file=sys.stderr)
        print(DISTILL, file=sys.stderr)
        return 1
    try:
        table = tomllib.loads(table_data.decode('utf-8'))
    except tomllib.TOMLDecodeError as e:
        print(f'NG {table_path}: 読めません（{e}）', file=sys.stderr)
        return 1
    bad_values = [k for k, v in table.items() if type(v) is not int or v < 0]
    if bad_values:
        print(f'NG {table_path}: 上限は 0 以上の整数にする: {", ".join(bad_values)}', file=sys.stderr)
        return 1
    files = staged_blobs(repo, '*.md') if staged else working_tree_markdown(repo)
    totals, unlisted, unreadable = measure(files, table)
    if show:
        for pattern, cap in table.items():
            print(f'{totals[pattern]}/{cap} {pattern}')
    problems = [f'NG {rel}: 表に無い文章ファイル' for rel in unlisted]
    problems += [f'NG {rel}: UTF-8 で読めない' for rel in unreadable]
    problems += [f'NG {p}: {totals[p]} 字（上限 {cap} 字）' for p, cap in table.items() if totals[p] > cap]
    if problems:
        print('\n'.join(problems), file=sys.stderr)
        print(DISTILL, file=sys.stderr)
        return 1
    return 0


def main_entry():
    sys.exit(main(sys.argv[1:]))
