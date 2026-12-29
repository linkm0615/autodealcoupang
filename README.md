# AutoDeal: 쿠팡 파트너스 × 스레드 완전 자동화

처음 한 번만 설정하면, 그다음부터는 **사람이 아무것도 하지 않아도** 매시간 아래 과정이 돌아갑니다.

```
[GitHub Actions] 매일 09:07~23:07(한국시간), 1시간마다 실행
   ↓
① 상품 선정   쿠팡 파트너스 API(골드박스 특가 + 카테고리 베스트) → 조건 필터 → 1개 선정
   ↓
② 카피 작성   Claude가 스레드용 본문 작성
   ↓
③ 자동 검수   금지 표현 / 지어낸 숫자 / 글자 수 검사 → 반려 시 재작성 → 그래도 안 되면 사실만 담은 템플릿
   ↓
④ 발행        스레드 본문(상품 이미지, 링크 없음) + 바로 아래 댓글에 고지 문구와 파트너스 링크
   ↓
⑤ 사이트 갱신  특가 모음 웹페이지(GitHub Pages) 자동 업데이트 → 스레드 프로필 링크로 사용
   ↓
⑥ 기록        올린 상품은 14일 동안 다시 올리지 않음
```

## 쿠팡 API 승인 전: 반자동 모드 (구글 시트)

쿠팡 파트너스 API는 누적 판매 15만 원 달성 후 최종 승인이 나야 쓸 수 있습니다. 그 전에는 사장님이 구글 시트에 상품을 적어 두면, 나머지(글쓰기·검수·발행·사이트)는 자동으로 돌아갑니다.

- 시트 칸: 링크 / 상품명 / 가격 / 정가(선택) / 이미지 주소(선택) / 수량(선택) / 로켓배송(O/X)
  - **수량**: 묶음 상품의 낱개 수(예: `6`, `24캔`). 넣으면 글·카드에 "1개에 793원 (6개 4,760원)"처럼 낱개가가 나갑니다. 비우면 상품명 끝(", 6개")에서 찾고, 없으면 총액만 씁니다.
  - **이미지**: 쿠팡 상품 사진에서 '이미지 주소 복사'한 주소. 넣으면 카드에 사진이 들어가고, 비우면 글자형 카드로 나갑니다. (파트너스 HTML 코드의 이미지는 가격이 박힌 배너라 쓰지 않습니다)

## 스레드 기본 형식: 3줄 특가 (2026-12-29~)

`THREADS_STYLE=deal3`(기본). 노션 「10트만 쓰레드 X 쿠파스 멀티플」 방식을 카톡방 없이 응용했습니다.

- 본문: `[광고]` 고지 → 빈 줄 → `생활비 아끼자 🔥` → 호칭+낱개가 한 줄 → `이런 거 내가 매일 찾아서 프로필 링크에 모아둬`
- 링크는 본문·댓글에 달지 않습니다. 구매는 **스레드 프로필 링크 = 특가 사이트**로 받습니다.
- 상품 카드(1080×1350)를 함께 올립니다. 카드는 저장소 `cards` 브랜치(첫 업로드 때 자동 생성)에 올라가고 그 주소를 Threads에 넘깁니다.
- 글이 올라가면 특가 사이트(autopost-deals)가 바로 갱신되고, 최근 14일 동안 스레드에 소개한 상품만 보여줍니다.
- 예전 형식으로 돌아가려면 Variable `THREADS_STYLE=classic`.
- 위에서부터 순서대로 하루 최대 10개 발행 (`SHEET_POSTS_PER_DAY`로 조절)
- 시트 주소(웹에 게시 → CSV)는 `data/sheet_url.txt`에 한 줄로 저장
- 쿠팡 키를 등록하면 시트 없이 완전 자동 모드로 바뀝니다

## 영상 실험에서 고친 점

| 영상에서 생긴 문제 | 이 시스템의 해결 방식 |
|---|---|
| 사람이 매번 상품 링크를 골라 줘야 함 | 쿠팡 API로 특가·베스트 상품을 자동으로 고름 |
| 링크를 붙이면 노출이 94% 줄어듦 | 본문에는 링크를 넣지 않고 **댓글에 링크**를 담 |
| AI가 없는 내용을 지어냄 | 입력에 없는 숫자, 판매량·후기 표현을 자동으로 반려 |
| 가격 메리트를 빠뜨림 | 할인 정보가 있는 상품을 우선 고르고, 첫 줄을 가격 메리트로 쓰게 함 |
| 새 계정이 광고 계정으로 찍힐 위험 | 첫 3일은 링크 없는 글만 올리고, 이후에도 30%는 링크 없는 정보 글로 섞음 |
| ChatGPT 구독료 월 159,000원 | **이미 쓰고 있는 Claude 구독(Pro/Max)으로 글쓰기 → 추가 비용 0원** |
| 카톡 오픈채팅 운영 | **제외.** 공식 자동 발행 API가 없고, 비공식 매크로는 계정 정지 위험이 있음 |

## 법적 안전장치 (자동 적용)

- 링크 글 본문 끝에 `(광고 · 쿠팡 파트너스)`를 붙이고, 링크 댓글 첫 줄에 공정위 대가성 고지 문구를 넣습니다.
- 상품명에 효능이나 최저가 같은 위험 표현이 들어간 상품(예: "면역력 강화 홍삼")은 **아예 다루지 않습니다.**
- 금지 표현 목록은 `autodeal/compliance.py`의 `BANNED`에서 추가하거나 뺄 수 있습니다.

---

## 처음 한 번만 하는 설정 (약 30~40분)

### 1. GitHub 저장소 만들기
1. github.com에서 새 저장소를 만듭니다. 비공개(Private)도 괜찮습니다.
2. 이 폴더의 파일을 전부 올립니다.

### 2. 쿠팡 파트너스 API 키
1. partners.coupang.com → **추가 기능 → 쿠팡 파트너스 API**에서 Access Key와 Secret Key를 발급받습니다.
2. ⚠️ API는 파트너스 **최종 승인**을 받은 계정만 쓸 수 있습니다. 승인 조건은 쿠팡 정책 페이지에서 확인하세요. 승인 전에는 ①번(상품 자동 선정) 단계가 작동하지 않습니다.

### 3. Claude 글쓰기 연결 (둘 중 하나)

**A. Claude 구독으로 쓰기: 추가 비용 0원 (추천)**
Claude Pro 또는 Max 구독이 있으면 됩니다.
1. 내 컴퓨터 터미널에서 Claude Code를 설치합니다.
   ```
   npm install -g @anthropic-ai/claude-code
   ```
2. 아래 명령을 실행하면 브라우저가 열리고, 구독 계정으로 로그인하면 됩니다.
   ```
   claude setup-token
   ```
3. 화면에 나온 `sk-ant-oat...` 토큰을 복사해 둡니다. 6번 단계에서 `CLAUDE_CODE_OAUTH_TOKEN`으로 등록합니다.
   - 이 토큰은 비밀번호와 같습니다. 다른 사람에게 보여 주지 마세요.
   - 글 1개당 짧은 요청 1~2번이라 하루 15개 글이면 구독 사용량을 아주 조금만 씁니다. 다만 평소 claude.ai 사용량과 **한도를 같이 씁니다.**

**B. Claude API로 쓰기: 쓴 만큼 결제**
1. platform.claude.com → API Keys에서 키를 만들고 크레딧을 충전합니다.
2. 6번 단계에서 `ANTHROPIC_API_KEY`로 등록합니다.

### 4. Threads API 토큰
1. developers.facebook.com에서 앱을 만듭니다. 사용 사례는 **"Threads API 액세스"**를 선택합니다.
2. 권한 `threads_basic`, `threads_content_publish`를 추가합니다.
3. 앱 역할에서 내 스레드 계정을 **테스터로 추가**하고, 스레드 앱 설정에서 초대를 수락합니다.
4. 사용자 토큰 생성기로 토큰을 발급받은 뒤, 장기 토큰(60일)으로 교환합니다.
   ```
   https://graph.threads.net/access_token?grant_type=th_exchange_token&client_secret={앱 시크릿}&access_token={발급받은 토큰}
   ```
5. 토큰은 매주 자동으로 갱신되므로 만료 걱정은 없습니다. 이때 아래 `GH_PAT`가 필요합니다.

### 5. GitHub 토큰 (토큰 자동 갱신용)
1. GitHub → Settings → Developer settings → **Fine-grained tokens**에서 새 토큰을 만듭니다.
2. 대상 저장소는 이 저장소만 고르고, 권한은 **Secrets: Read and write**로 설정합니다.

### 6. 저장소에 키 등록
저장소 → Settings → **Secrets and variables → Actions**

| 종류 | 이름 | 값 |
|---|---|---|
| Secret | `CLAUDE_CODE_OAUTH_TOKEN` | 3번 A 방식 토큰 (구독, 무료) |
| Secret | `ANTHROPIC_API_KEY` | 3번 B 방식을 고른 경우에만 등록 |
| Secret | `COUPANG_ACCESS_KEY` | 2번 Access Key |
| Secret | `COUPANG_SECRET_KEY` | 2번 Secret Key |
| Secret | `THREADS_ACCESS_TOKEN` | 4번 장기 토큰 |
| Secret | `GH_PAT` | 5번 토큰 |
| Variable | `DRY_RUN` | 등록하지 않으면 테스트 모드(올리지 않음). 실제 발행을 시작할 때 `0`으로 등록 |
| Variable | `NO_AI` | (선택) `1`이면 Claude 없이 기본 문구로만 발행. 이때는 Claude 토큰·키 모두 불필요 |

선택 항목(Variables)도 있습니다.
- `CATEGORY_IDS`: 기본값 `1012,1013,1014,1016,1029` (식품·주방·생활·가전·반려동물)
- `LINK_RATIO`: 기본값 `0.7`
- `WARMUP_DAYS`: 기본값 `3`
- `SITE_TITLE`: 사이트 제목

### 7. 특가 모음 사이트 켜기
1. 저장소 → Settings → **Pages** → Source를 "Deploy from a branch"로 바꾸고 `main` 브랜치의 `/docs` 폴더를 고릅니다.
2. 생성된 주소 `https://linkm0615.github.io/autodealcoupang/` 를 **스레드 프로필 링크**에 넣습니다.

### 8. 시험 운행 → 실제 운행
1. Actions 탭 → **autopost** → **Run workflow**를 누릅니다.
2. 로그에서 선정 상품과 본문이 제대로 나오는지 확인합니다. 기본이 테스트 모드라 실제로 올라가지는 않습니다.
3. 문제가 없으면 Variables에 `DRY_RUN` = `0`을 등록합니다. **그때부터 완전 자동입니다.**

---

## 비용 (월 기준 추정)

| 항목 | 비용 |
|---|---|
| Claude 글쓰기 | A 구독 방식: **0원** (기존 구독 사용량 안에서 처리) / B API 방식: 약 $5~11 |
| GitHub Actions | 공개 저장소는 무료. 비공개 저장소도 월 무료 2,000분 안에 들어갑니다 (사용량 약 450분) |
| GitHub Pages | 무료 |

구독 토큰은 발급 후 약 1년간 유효합니다. 만료되면 `claude setup-token`을 다시 실행해 Secret만 바꿔 주세요. 만료되더라도 시스템은 멈추지 않고 기본 문구로 계속 발행합니다.

## 손으로 볼 필요는 없지만, 보고 싶다면
- **성과:** 쿠팡 파트너스 리포트에서 subId `autodeal`로 필터하면 이 시스템의 성과만 볼 수 있습니다.
- **기록:** `data/state.json`에 올린 글 전체가 남습니다.
- **오류:** Actions 탭에 실행이 실패하면 빨간 표시가 뜹니다. GitHub가 이메일로도 알려 줍니다.

## 로컬에서 테스트하기
```bash
pip install -r requirements.txt
DRY_RUN=1 MOCK_LLM=1 USE_FIXTURES=1 python -m autodeal.main   # API 키 없이 전체 흐름 확인
```
# WordPress 채널

기존 스레드 상품 소스를 함께 쓰는 WordPress 구매 가이드 채널입니다. 구글 시트는 공개 CSV 주소나 로컬 CSV를 사용할 수 있습니다. 로컬 CSV에는 링크·상품명·가격을 입력합니다. 기존 스레드 양식과 **쿠팡 파트너스 상품입력 양식** 모두 WordPress에서 읽을 수 있습니다.

### 로컬 미리보기

PowerShell에서 저장소 폴더를 열고 실행합니다.

```powershell
$env:DRY_RUN = '1'
$env:MOCK_LLM = '1'
$env:USE_FIXTURES = '1'
python -m autodeal.main --channel wordpress
```

본인 CSV로 미리보려면 `USE_FIXTURES`를 `0`으로 바꾸고 `SHEET_CSV_URL`에 CSV 파일 경로나 구글 시트의 웹 게시 CSV 주소를 지정합니다. 쿠팡 API 키 두 개가 이미 설정돼 있다면 기존 수집 규칙에 따라 공식 API가 우선합니다. `DRY_RUN` 기본값은 `1`이며 미리보기에서 발행하거나 발행 기록을 저장하지 않습니다. 테스트 상품은 `DRY_RUN=0`이어도 발행되지 않습니다.

### GitHub Actions 설정

| 위치 | 이름 | 값 |
| --- | --- | --- |
| Variable | `WP_URL` | 리디렉션 없이 REST API에 접근할 수 있는 WordPress HTTPS 주소 |
| Secret | `WP_USER` | 글을 게시할 권한이 있는 WordPress 사용자명 |
| Secret | `WP_APP_PASSWORD` | 해당 사용자의 WordPress 애플리케이션 비밀번호 |
| Secret | `WP_COM_ACCESS_TOKEN` | `*.wordpress.com` 사이트용 OAuth 토큰. 이때 `WP_USER`와 `WP_APP_PASSWORD`는 생략 |
| Variable | `WP_SHEET_CSV_URL` | 선택. WordPress 전용 구글 시트 CSV 주소. 비우면 기존 `SHEET_CSV_URL` 사용 |
| Variable | `WP_POSTS_PER_DAY` | 선택. 기본 10건 |
| Variable | `WP_DRY_RUN` | 실제 발행을 승인한 뒤 `0` |
| Variable | `WP_ENABLE_SCHEDULE` | 비워 두면 `WP_DRY_RUN=0`일 때 자동 예약 실행(한국시간 10~19시, 15분마다 확인·최소 45분 간격). 끄려면 `0` |
| Variable | `WP_USE_AI` | 비워 두면 Claude 구독(CLAUDE_CODE_OAUTH_TOKEN)으로 소개문 작성. 끄려면 `0` |

먼저 Actions의 **autopost-wordpress**에서 `publish`를 끈 채 실행해 글을 확인합니다. 수동 실제 발행은 기본 브랜치에서 `WP_DRY_RUN=0`과 `publish`가 모두 설정돼야 합니다. 새 채널은 첫 3일간 구매 링크 없이 발행하고, 이후에도 구매 링크 글은 최대 70% 확률로 선택합니다. 첫 문단에는 대가성 고지를 표시하고, 게시 직전에 `compliance.check()`를 적용합니다.

WordPress는 로컬의 `data/state-wordpress.json`에 자체 발행 기록을 저장합니다. Actions는 이 파일만 `wordpress-state` 브랜치에 저장합니다. 같은 상품의 WordPress 슬러그가 이미 있다면 게시 상태와 URL을 조회합니다. 동일 상품은 WordPress에서 한 번 발행되고 스레드 발행 여부와 무관합니다. 기존 스레드 작업의 상태, 사이트 갱신, 예약은 기존 명령으로 운영합니다.

이미지는 기본적으로 생략합니다. 이미지 사용권을 확인한 상품만 공급하는 경우 `WP_USE_PRODUCT_IMAGES=1`로 승인된 쿠팡 CDN 원본 URL을 본문에 표시할 수 있습니다. 카피는 기본 템플릿을 사용합니다. Claude 사용을 승인하면 `WP_USE_AI=1`을 지정합니다. 구독 방식은 `WP_CLAUDE_BACKEND=subscription`과 기존 구독 토큰 Secret이 필요하고, API 방식은 API 키 Secret이 필요합니다. Claude는 확인할 구매 항목만 선택하며 상품 정보는 시트 또는 공식 API에서 가져옵니다.

## 가격 확인일 (12/29 추가)
- `data/products.csv`와 구글시트의 `확인일` 칸(예: 2026-12-29, 12/29)에 가격을 확인한 날을 적는다.
- 카드·릴스·특가 사이트에는 게시한 날이 아니라 이 날짜가 "확인 가격"으로 찍힌다. 확인일이 오늘이 아니면 글에서 '오늘·지금'을 쓰지 않고 "(12/29 확인)"을 붙인다.
- 확인일이 없거나 7일(DEAL3_PRICE_MAX_DAYS)이 지난 상품은 스레드에 올리지 않는다.
- 특가 사이트는 확인 뒤 3일(SITE_PRICE_DAYS)까지만 가격 숫자를 보여 주고, 그 뒤나 확인일이 없으면 "쿠팡에서 가격 보기"로 바꾼다. 상품 사진은 파트너스 배너에서 사진 부분만 잘라 쓴다.
