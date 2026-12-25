#!/usr/bin/env bash
# roles/news/files/news_pass.py is a copy of the news repo's deploy/news-pass.
# Run this after changing either. NEWS_REPO: a checkout of publicinformation-news.
set -euo pipefail
cd "$(dirname "$0")/../.."
src="${NEWS_REPO:-../publicinformation-news}/deploy/news-pass/news_pass.py"
[ -f "$src" ] || { echo "no $src; set NEWS_REPO" >&2; exit 2; }
diff -u "$src" infra/ansible/roles/news/files/news_pass.py && echo "news_pass.py matches $src"
