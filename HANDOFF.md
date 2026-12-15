# AutoDeal 인수인계 문서 (Claude → Codex)

작성: 2026-12-15 · 저장소: https://github.com/linkm0615/autodealcoupang (공개, `main`)

이 문서는 **스레드 채널이 완성된 상태**에서 다른 채널(유튜브 쇼츠, 블로그, 워드프레스 등)을 같은 구조로 추가하기 위한 안내다.

---

## 1. 지금까지 만든 것 (스레드 채널, 완성)

```
[GitHub Actions cron] 매일 09:07~23:07 KST, 1시간마다 (.github/workflows/autopost.yml)
  ↓
① 상품 소스 (autodeal/coupang.py → fetch_candidates)
   - 쿠팡 키 있음 → 쿠팡 파트너스 Open API (골드박스 + 카테고리 베스트)
   - 쿠팡 키 없음 → 구글 시트(웹에 게시한 CSV) (autodeal/sheet.py)  ← 현재 이 모드
  ↓
② 상품 선정 (main.pick_product): 중복·위험 상품명 제외, 시트는 위에서부터 순서대로
  ↓
③ 카피 작성 (autodeal/writer.py): Claude → JSON {post, reply_line}
   - 백엔드: 구독(claude -p CLI, CLAUDE_CODE_OAUTH_TOKEN) / API(ANTHROPIC_API_KEY) / 없으면 템플릿
  ↓
④ 자동 검수 (autodeal/compliance.py): 금지 표현·근거 없는 숫자·글자 수 → 반려 시 1회 재작성 → 실패 시 템플릿
  ↓
⑤ 발행 (autodeal/threads_api.py): 본문(이미지, 링크 없음) + 자기 댓글(고지 문구 + 파트너스 링크)
  ↓
⑥ 사이트 갱신 (autodeal/site.py → docs/index.html, GitHub Pages)
  ↓
⑦ 기록 (data/state.json) → 워크플로가 data/, docs/ 를 커밋·푸시
```

## 2. 파일 지도

| 파일 | 역할 |
|---|---|
| `autodeal/config.py` | 모든 설정(환경변수). 코드 수정 없이 운영값 변경 |
| `autodeal/coupang.py` | 쿠팡 API 클라이언트(HMAC 서명) + 후보 수집 진입점 `fetch_candidates(rng)` |
| `autodeal/sheet.py` | 구글 시트 CSV 파서 → 상품 dict 목록 |
| `autodeal/writer.py` | Claude 카피 작성(SYSTEM 프롬프트, JSON 스키마, 재작성 루프, 템플릿 대체) |
| `autodeal/compliance.py` | `BANNED` 금지어, 숫자 검증 `check(text, product)`, `won()` |
| `autodeal/threads_api.py` | `publish(text, image_url, reply_to)`, `refresh_token()` |
| `autodeal/site.py` | 특가 모음 정적 페이지 생성 |
| `autodeal/main.py` | 한 회차 실행 `run()`: 한도 확인 → 선정 → 작성 → 발행 → 기록 |
| `.github/workflows/autopost.yml` | 매시간 실행 + 상태 커밋 |
| `.github/workflows/refresh-threads-token.yml` | 매주 월 03:23 KST Threads 토큰 갱신 → `gh secret set` (GH_PAT 사용) |
| `fixtures/sample_products.json` | 로컬 테스트용 샘플 상품 |

## 3. 데이터 계약 (새 채널은 이 형태를 그대로 받아 쓸 것)

### 상품 dict (모든 소스가 이 형태로 정규화)
```python
{
  "id": str,               # API: productId / 시트: 링크 URL (중복 방지 키)
  "name": str,
  "price": int,            # 원
  "original_price": int|None,   # 정가 (price보다 클 때만)
  "discount_rate": int|None,    # %
  "image": str|None,       # 공개 이미지 URL
  "url": str,              # 쿠팡 파트너스 추적 링크 (이미 수익 추적 포함)
  "rocket": bool,
  "free_shipping": bool,
  "category": str,
  "source": "goldbox" | "best:{카테고리ID}" | "sheet" | "fixture",
}
```

### data/state.json
```json
{
  "start_date": "ISO8601 | null",      // 첫 실제 발행 시각 (예열 기간 계산 기준)
  "posted": { "<상품 id>": "ISO8601" }, // 중복 발행 방지
  "history": [                          // 최근 300건
    { "at": "...", "with_link": true, "product": {...}, "post": "...",
      "writer": "claude(try 1) | template(fallback) | ...", "post_id": "...", "reply_id": "..." }
  ]
}
```
⚠️ 새 채널을 추가할 때는 `posted`를 **채널별로 분리**해야 한다. 예: `"posted": {"threads": {...}, "youtube": {...}}`. 지금 구조 그대로 쓰면 스레드에 올린 상품을 다른 채널이 건너뛴다. 마이그레이션 시 기존 `posted`는 `threads`로 옮긴다.

### 구글 시트 칸 (sheet.py가 제목 앞글자로 매칭)
`링크 | 상품명 | 가격 | 정가(선택) | 이미지 주소(선택) | 로켓배송(O/X) | 메모(발행 안 됨)`
- 링크가 `http`로 시작하지 않거나, 상품명·가격이 비면 그 줄은 건너뜀(2행 예시는 `예시) https://...`라서 자동 제외)
- 시트 주소: `SHEET_CSV_URL` 변수 또는 `data/sheet_url.txt` 한 줄 (**아직 미등록**)

## 4. 설정값 (환경변수)

| 이름 | 기본값 | 설명 |
|---|---|---|
| `DRY_RUN` | `1`(테스트) | **`0`일 때만 실제 발행.** 테스트 실행은 state를 저장하지 않음 |
| `MOCK_LLM` (워크플로 변수명 `NO_AI`) | `0` | `1`이면 Claude 없이 템플릿 문구 |
| `USE_FIXTURES` | `0` | `1`이면 샘플 상품 사용(로컬 테스트) |
| `CLAUDE_BACKEND` | 자동 | OAuth 토큰만 있으면 `subscription`, 아니면 `api` |
| `CLAUDE_MODEL` / `CLAUDE_EFFORT` | `claude-opus-5-5` / `low` | API 백엔드용 |
| `WARMUP_DAYS` | `3` | 첫 N일은 링크 없는 글만 |
| `LINK_RATIO` | `0.7` | 예열 후 링크 글 비율 |
| `SHEET_POSTS_PER_DAY` / `API_POSTS_PER_DAY` | `4` / `15` | 하루 발행 한도(KST) |
| `CATEGORY_IDS` | `1012,1013,1014,1016,1029` | API 모드 카테고리 |
| `MIN_PRICE` / `MAX_PRICE` / `ROCKET_ONLY` | `9900` / `300000` / `1` | API 모드 필터 (시트 모드엔 미적용) |
| `REPOST_AFTER_DAYS` | `14` | API 모드 재발행 간격 |
| `POST_AD_LABEL` | `(광고 · 쿠팡 파트너스)` | 링크 글 본문 끝 표기 |
| `DISCLOSURE` | 공정위 대가성 문구 | 링크 댓글·사이트 상단 |

## 5. 현재 운영 상태 (2026-12-15)

| 항목 | 상태 |
|---|---|
| 저장소 공개 + GitHub Pages(`/docs`) | ✅ https://linkm0615.github.io/autodealcoupang/ |
| 스레드 계정 | ✅ `@grife_ey` (프로필 사진 적용) |
| Secret `THREADS_ACCESS_TOKEN` | ✅ 등록 (2026-12-14 발급, 60일짜리 여부는 첫 자동 갱신으로 확인 예정) |
| Secret `GH_PAT` | ✅ 등록 (Secrets 읽기/쓰기, 토큰 자동 갱신용) |
| 쿠팡 파트너스 API | ❌ **누적 판매 15만 원 달성 후 최종 승인**이라는 답변을 받음 → 그때까지 시트 모드 |
| 구글 시트 | ⏳ 템플릿 전달 완료, 웹 게시 CSV 주소 미연결 |
| Secret `CLAUDE_CODE_OAUTH_TOKEN` | ⏳ 미등록 (없으면 템플릿 문구로 발행) |
| Variable `DRY_RUN=0` | ⏳ 미설정 → 현재 테스트 모드라 실제 발행 안 됨 |

**제약:** Claude 작업 환경에서는 GitHub Actions 설정·Secrets API, Meta 개발자 사이트 접근이 막혀 있었다. Secrets는 사장님이 직접 GitHub 화면에서 등록했다.

## 6. 운영 원칙 (영상 실험 교훈 + 법적 기준, 새 채널에도 그대로 적용)

1. **쿠팡 상품 페이지를 스크래핑하지 않는다.** 쿠팡 정책 위반이고 파트너스 계정 정지 위험이 있다. 상품 정보는 API 또는 시트에서만 가져온다.
2. **대가성 고지 필수** (공정위 추천·보증 심사지침). 채널마다 소비자가 바로 볼 수 있는 위치에 둔다.
   - 블로그·워드프레스: 글 **맨 위** 첫 문단에 `DISCLOSURE` 문구
   - 유튜브 쇼츠: 업로드할 때 **유료 프로모션 포함** 설정(API 필드명은 YouTube Data API 공식 문서에서 확인할 것) + 설명란 첫 줄에 고지 문구 + 영상 안에 "광고" 표기
3. **AI가 사실을 지어내지 못하게 한다.** 모든 카피는 `compliance.check()`를 통과해야 한다. 상품 정보에 없는 숫자, 판매량·후기·별점, 효능·최저가 표현은 금지. 상품명에 `BANNED` 단어가 있으면 상품 자체를 제외한다.
4. **배송 도착일을 약속하지 않는다.** "로켓배송 상품"까지만 쓴다.
5. **예열과 비율:** 새 계정은 첫 3일 링크 없이 올리고, 이후에도 30%는 링크 없는 글을 섞는다(외부 링크가 붙으면 노출이 크게 떨어짐).
6. **테스트 모드 기본값:** 새 채널도 `DRY_RUN`이 `0`이 아니면 발행하지 않고, 기록도 남기지 않는다.
7. **비밀값은 GitHub Secrets에만 둔다.** 코드·state·로그에 남기지 않는다(`::add-mask::` 사용).

## 7. 새 채널 추가 가이드 (권장 구조)

`main.run()`은 지금 스레드 전용이다. 아래처럼 나누는 것을 권장한다.

```
autodeal/
  channels/
    __init__.py        # CHANNELS = {"threads": threads, "wordpress": wordpress, ...}
    threads.py         # 기존 threads_api + 본문/댓글 조립 로직 이동
    wordpress.py       # 새 채널
    youtube_shorts.py  # 새 채널
  writer.py            # 채널별 SYSTEM/SCHEMA를 받도록 확장 (write(product, with_link, channel))
```
각 채널 모듈이 지킬 인터페이스(제안):
```python
NAME = "wordpress"
POSTS_PER_DAY = 2
def build(product: dict, copy: dict, with_link: bool) -> dict   # 발행할 내용 조립 (고지 문구 포함)
def publish(payload: dict) -> str                               # 발행 후 게시물 ID/URL 반환
```
워크플로는 채널별로 분리하는 편이 안전하다(한 채널 실패가 다른 채널을 막지 않게). 예: `autopost-wordpress.yml`에서 `python -m autodeal.main --channel wordpress`.

### 채널별 메모
- **워드프레스:** REST API `POST /wp-json/wp/v2/posts` + 애플리케이션 비밀번호(Secret `WP_USER`, `WP_APP_PASSWORD`, 변수 `WP_URL`). 쿠팡 링크에는 `rel="sponsored nofollow"`. 상품 이미지는 원본 URL을 그대로 쓰고 재업로드는 피한다(저작권).
- **네이버 블로그:** 공식 글쓰기 API가 종료된 것으로 알고 있다(진행 전 확인 필요). 그렇다면 자동 발행은 비공식 방법(브라우저 자동화)뿐이고, 계정 제재 위험이 있다. 하려면 사장님 판단이 필요하다.
- **유튜브 쇼츠:** YouTube Data API v3 `videos.insert`(OAuth, 일일 할당량 기본 10,000 = 업로드 약 6건). 영상은 상품 이미지 + 자막 + TTS로 생성(예: ffmpeg). 쿠팡 상품 이미지를 영상에 쓰는 것은 저작권 확인이 필요하다. 설명란에 링크와 고지 문구를 넣고, 유료 프로모션 포함 설정을 켠다.
- **공통:** 쿠팡 리포트에서 채널별 성과를 나누려면 API 모드는 `COUPANG_SUB_ID`를 채널마다 다르게, 시트 모드는 시트에 채널별 링크 칸을 따로 두는 방식을 검토한다(시트 링크는 사장님이 만든 링크라 subId가 고정).

## 8. 알려진 한계 / 다음 할 일

- **성과 자동 수집 없음:** 클릭·주문·수수료(쿠팡 리포트 API, 승인 후 사용 가능)와 스레드 조회수(Threads Insights API)를 아직 가져오지 않는다.
- **실패 기록 없음:** 실패는 Actions 로그와 GitHub 알림 메일에만 남고 `state.json`에는 없다.
- **예열 기간에 시트 상품을 소모:** 예열 3일 동안 시트 상품이 링크 없는 글로 쓰여 다시 쓰이지 않는다. 채널이 늘면 예열용 소스를 따로 두는 것을 검토한다.
- **토큰 만료 백업 알림:** Claude 세션에 2027-02-02 10:00 KST 알림이 예약되어 있다.

## 9. 로컬 테스트

```bash
pip install -r requirements.txt
DRY_RUN=1 MOCK_LLM=1 USE_FIXTURES=1 python -m autodeal.main          # API 키 없이 전체 흐름
SHEET_CSV_URL=/path/to/sheet.csv MOCK_LLM=1 python -m autodeal.main  # 시트 모드 (DRY_RUN 기본 1)
```
