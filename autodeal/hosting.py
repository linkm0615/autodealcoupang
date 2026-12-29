"""카드 이미지를 공개 주소로 올린다. Threads API는 image_url(공개 주소)만 받는다.

저장소의 별도 브랜치(cards)에 GitHub REST(contents API)로 파일을 올리고 raw 주소를 돌려준다.
main 브랜치 기록과 섞이지 않고, 커밋 SHA로 고정된 주소라 캐시 문제도 없다.
"""
import base64
import os
from pathlib import Path

import requests

BRANCH = os.environ.get("CARD_BRANCH", "cards")


def _ensure_branch(api: str, headers: dict):
    """cards 브랜치가 없으면 main 최신 커밋에서 만든다(첫 업로드 때 한 번)."""
    if requests.get(f"{api}/branches/{BRANCH}", headers=headers, timeout=20).status_code == 200:
        return
    sha = requests.get(f"{api}/git/ref/heads/main", headers=headers, timeout=20).json()["object"]["sha"]
    requests.post(f"{api}/git/refs", headers=headers, json={"ref": f"refs/heads/{BRANCH}", "sha": sha},
                  timeout=20).raise_for_status()


def upload(path: Path, name: str) -> str | None:
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if not (repo and token):
        print("[warn] GITHUB_REPOSITORY/GH_TOKEN이 없어 카드를 올리지 못했습니다(텍스트로 발행).")
        return None
    dest = f"cards/{name}"
    api = f"https://api.github.com/repos/{repo}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        _ensure_branch(api, headers)
        r = requests.put(
            f"{api}/contents/{dest}",
            headers=headers,
            json={"message": f"card: {name}", "branch": BRANCH,
                  "content": base64.b64encode(path.read_bytes()).decode()},
            timeout=30)
        r.raise_for_status()
        sha = r.json()["commit"]["sha"]
        return f"https://raw.githubusercontent.com/{repo}/{sha}/{dest}"
    except Exception as e:
        print(f"[warn] 카드 업로드 실패(텍스트로 발행): {e}")
        return None
