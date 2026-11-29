"""prose-budget の試験。一時リポジトリで本物の git と本物のコマンドを動かす。"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from prose_budget.cli import main

COMMAND = Path(sys.executable).parent / 'prose-budget'


def clean_env():
    """外の git（コミット前フックの中で試験が動く時など）の GIT_* を、一時リポジトリへ持ち込まない。"""
    return {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}


class Repo:
    def __init__(self, path):
        self.path = path
        path.mkdir()
        self.git('init', '-q', '-b', 'main')

    def git(self, *args):
        return subprocess.run(
            ['git', '-C', str(self.path), *args], capture_output=True, text=True, env=clean_env(), check=True
        )

    def write(self, rel, text):
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')

    def check(self, *extra):
        return subprocess.run(
            [COMMAND, *extra, str(self.path)], check=False, capture_output=True, text=True, env=clean_env()
        )


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / 'repo')


def test_passes_when_every_md_is_listed_and_within_cap(repo):
    repo.write('prose-budget.toml', '"README.md" = 10\n"docs/**" = 6\n')
    repo.write('README.md', 'あいうえお')
    repo.write('docs/a.md', 'abc')
    repo.write('docs/sub/b.md', 'def')
    r = repo.check()
    assert r.returncode == 0, r.stderr
    assert r.stderr == ''


def test_counts_characters_not_bytes(repo):
    repo.write('prose-budget.toml', '"README.md" = 5\n')
    repo.write('README.md', 'あいうえお')
    assert repo.check().returncode == 0


def test_fails_when_group_total_exceeds_cap(repo):
    repo.write('prose-budget.toml', '"docs/**" = 5\n')
    repo.write('docs/a.md', 'abc')
    repo.write('docs/b.md', 'def')
    r = repo.check()
    assert r.returncode == 1
    assert 'NG docs/**: 6 字（上限 5 字）' in r.stderr
    assert '機械判定' in r.stderr


def test_fails_on_md_not_in_table(repo):
    repo.write('prose-budget.toml', '"README.md" = 100\n')
    repo.write('README.md', 'x')
    repo.write('notes/new.md', 'learned something')
    r = repo.check()
    assert r.returncode == 1
    assert 'NG notes/new.md: 表に無い文章ファイル' in r.stderr


def test_first_matching_pattern_wins(repo):
    repo.write('prose-budget.toml', '"docs/keep.md" = 10\n"docs/**" = 0\n')
    repo.write('docs/keep.md', 'keep')
    assert repo.check().returncode == 0


def test_zero_cap_forbids_any_text(repo):
    repo.write('prose-budget.toml', '"docs/reports/**" = 0\n')
    repo.write('docs/reports/day.md', 'x')
    assert repo.check().returncode == 1


def test_skips_symlinks_and_ignored_files(repo):
    repo.write('prose-budget.toml', '"AGENTS.md" = 3\n')
    repo.write('AGENTS.md', 'abc')
    os.symlink('AGENTS.md', repo.path / 'CLAUDE.md')
    repo.write('.gitignore', 'scratch/\n')
    repo.write('scratch/x.md', 'ignored')
    r = repo.check()
    assert r.returncode == 0, r.stderr


def test_fails_without_table(repo):
    repo.write('README.md', 'x')
    r = repo.check()
    assert r.returncode == 1
    assert 'prose-budget.toml がありません' in r.stderr


def test_list_prints_totals(repo):
    repo.write('prose-budget.toml', '"docs/**" = 9\n')
    repo.write('docs/a.md', 'abc')
    r = repo.check('--list')
    assert r.returncode == 0
    assert '3/9 docs/**' in r.stdout


def test_staged_reads_index_not_working_tree(repo):
    repo.write('prose-budget.toml', '"README.md" = 10\n')
    repo.write('README.md', 'x' * 20)
    repo.git('add', '.')
    repo.write('README.md', 'short')
    assert repo.check().returncode == 0
    r = repo.check('--staged')
    assert r.returncode == 1
    assert 'NG README.md: 20 字（上限 10 字）' in r.stderr


def test_staged_ignores_untracked_md(repo):
    repo.write('prose-budget.toml', '"README.md" = 10\n')
    repo.write('README.md', 'ok')
    repo.git('add', '.')
    repo.write('notes.md', 'not in the table')
    assert repo.check().returncode == 1
    r = repo.check('--staged')
    assert r.returncode == 0, r.stderr


def test_non_utf8_md_is_named(repo):
    repo.write('prose-budget.toml', '"*.md" = 100\n')
    (repo.path / 'bad.md').write_bytes(b'\xff\xfe not utf-8')
    r = repo.check()
    assert r.returncode == 1
    assert 'NG bad.md: UTF-8 で読めない' in r.stderr
    assert 'Traceback' not in r.stderr


def test_old_python_is_refused(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(sys, 'version_info', (3, 12))
    assert main([str(tmp_path)]) == 1
    assert 'NG Python 3.13 以上が要る' in capsys.readouterr().err


def test_staged_skips_symlinks(repo):
    repo.write('prose-budget.toml', '"AGENTS.md" = 3\n')
    repo.write('AGENTS.md', 'abc')
    os.symlink('AGENTS.md', repo.path / 'CLAUDE.md')
    repo.git('add', '.')
    r = repo.check('--staged')
    assert r.returncode == 0, r.stderr


def test_crlf_counts_as_one_character(repo):
    repo.write('prose-budget.toml', '"README.md" = 3\n')
    (repo.path / 'README.md').write_bytes(b'a\r\nb')
    repo.git('add', '.')
    assert repo.check().returncode == 0
    assert repo.check('--staged').returncode == 0


def test_staged_reads_table_from_index(repo):
    repo.write('prose-budget.toml', '"README.md" = 10\n')
    repo.write('README.md', 'x' * 20)
    repo.git('add', '.')
    repo.write('prose-budget.toml', '"README.md" = 30\n')
    assert repo.check().returncode == 0
    r = repo.check('--staged')
    assert r.returncode == 1
    assert 'NG README.md: 20 字（上限 10 字）' in r.stderr


def test_staged_needs_table_in_index(repo):
    repo.write('README.md', 'ok')
    repo.git('add', 'README.md')
    repo.write('prose-budget.toml', '"README.md" = 10\n')
    assert repo.check().returncode == 0
    r = repo.check('--staged')
    assert r.returncode == 1
    assert 'prose-budget.toml がありません' in r.stderr
