# prose-budget

git リポジトリの `.md` ファイルが膨らんでいないかを、文字数の上限で検査するコマンドです。Python 3.13 以上が要ります。

## 使い方

```
prose-budget [--list] [--staged] [PATH]
```

`PATH` は git リポジトリのパスです（省略時は今のフォルダ）。リポジトリ直下の `prose-budget.toml` に、パスの型と合計文字数の上限を並べます。

```toml
"README.md" = 2000
"docs/**" = 5000
"docs/reports/**" = 0
```

- `.md` は上から最初に合った行に数えます。
- どの行にも合わない `.md`、合計が上限を超えた行、UTF-8 で読めない `.md` は `NG` と出て、終了コード 1 で終わります。全部通れば 0 です。
- 文字数は UTF-8 で読んだ文字の数です（改行は CRLF でも 1 字）。
- シンボリックリンクと `.gitignore` で外したファイルは数えません。
- `--list` は各行の `合計/上限` を出します。
- `--staged` は作業フォルダでなく git の索引（次のコミットの中身）を数えます。`prose-budget.toml` も索引のものを読み、追跡していないファイルは見ません。

## 入れ方

```
uv tool install git+https://github.com/hooooshino/prose-budget
```

GitHub Actions など、入れずに一度だけ動かす時は、`@<commit>` で版を固定できます。

```
uvx --from git+https://github.com/hooooshino/prose-budget@<commit> prose-budget .
```

## 開発

```
uv run pytest -q
```
