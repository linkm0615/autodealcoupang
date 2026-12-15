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

- 시트 칸: 링크 / 상품명 / 가격 / 정가(선택) / 이미지 주소(선택) / 로켓배송(O/X)
- 위에서부터 순서대로 하루 최대 4개 발행 (`SHEET_POSTS_PER_DAY`로 조절)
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
