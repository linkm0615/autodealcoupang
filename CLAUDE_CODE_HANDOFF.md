# Claude Code 인수인계 및 다음 작업

작성 기준 2026-12-17 한국시간. 쿠팡 파트너스 상품을 공통 Google 시트에서 관리하고 스레드, 워드프레스, 특가 사이트, 유튜브 쇼츠에 활용하는 프로젝트다. 아래에서 이어서 진행하고, 완료한 채널을 처음부터 다시 만들지 않는다.

## 1. 작업 위치

- Windows 작업 루트는 `C:\Users\golds\Documents\Codex\2026-12-15\1-1-2-3-2-api`.
- **클라우드 운영 저장소**는 그 아래 `autodealcoupang\` Git 저장소이며 원격은 [linkm0615/autodealcoupang](https://github.com/linkm0615/autodealcoupang)이다. 스레드, 특가 사이트, 워드프레스 예약 작업은 여기서 관리한다. 이 문서를 올리기 전 확인한 원격 `main`의 최신 코드 커밋은 `0b81514`다. 스레드 Actions가 `main`에 기록을 추가하므로 작업 전 원격 최신 상태를 가져온다. 상태 파일과 GitHub Pages는 초기화하거나 강제 푸시하지 않는다.
- **쇼츠 작업 코드**는 상위 작업 루트의 `partners/\`, `run.py`, `start-shorts.ps1`에 있다. 하위 Git 저장소에는 이 구현이 들어 있지 않다. 이 PC에서 이어받을 때는 상위와 하위 두 위치를 모두 확인한다.
- 운영 코드 안내는 `autodealcoupang/README.md`, 기존 스레드의 설계·운영 원칙은 `autodealcoupang/HANDOFF.md`, Windows 쇼츠 안내는 상위 `README.md`에 있다. 기존 `HANDOFF.md`는 작업 전 문서라 이전 발행 한도와 준비 상태가 섞여 있다. 현재 상태는 이 문서와 실제 운영 기록부터 확인한다.

## 2. 완료 상태와 검증 근거

| 대상 | 완료한 내용 | 남은 부분 |
| --- | --- | --- |
| 공통 상품 시트 | `상품링크` 탭만 CSV로 웹에 게시하고 수정 시 자동 재게시를 켰다. 무인 작업이 직접 읽을 수 있으며 마지막 확인에서 10건을 읽었다. | 시트에 새 상품을 계속 추가한다. 다른 탭이나 비밀값을 추가로 공개할 필요는 없다. |
| 스레드 | 기존 `@grife_ey` 자동 발행을 켰다. [첫 실제 발행 기록](https://github.com/linkm0615/autodealcoupang/actions/runs/49498763407)에서 게시 ID `17961502923273885` 확인. `DRY_RUN=0`, `NO_AI=1`. 하루 최대 10건과 다양한 형식은 `842d374`에 반영됐다. 이후 `0b81514`에서 예약 작업을 15분마다 깨우고 실제 글 사이에는 기본 45분을 두도록 수정됐다. | 변경 이후 다음 예약 실행에서 분량·형식과 중복 방지 상태를 확인한다. 특가 사이트로 이어지는 프로필 링크는 등록 여부를 확인해야 한다. |
| 특가 사이트 | [GitHub Pages](https://linkm0615.github.io/autodealcoupang/) 공개 확인. 초기 검수 통과 상품 9건 표시. GitHub Pages 배포 소스를 GitHub Actions로 전환했고 `DEALS_PUBLISH=1`이다. 전용 `autopost-deals.yml`이 매시간 27분에 CSV로 갱신한다. | 상품 변경이 다음 갱신에 반영되는지 확인한다. 방문 유입이나 전환은 측정하지 않았다. |
| 워드프레스 | [rmflvl.wordpress.com](https://rmflvl.wordpress.com/)을 무료 플랜으로 개설·공개했다. 사이트 범위 OAuth 인증과 PC에서의 첫 실제 발행을 확인했고, 첫 글 URL이 열리는 것까지 확인했다. 하루 최대 10건과 새 글 형식은 원격 코드에 반영했다. | **원격 예약 발행은 시작하지 않았다.** 토큰을 GitHub Secrets에 저장하고 예약 변수를 켠 뒤 운영 실행을 검증해야 한다. |
| 유튜브 쇼츠 | 공개 CSV에서 10건을 읽어 한국어 합성 음성·자막을 넣은 1080×1920 MP4 2개를 만들었다. FFprobe에서 두 파일 모두 약 23.8초와 음성 트랙을 확인했다. | 대상 채널 선택, 공식 OAuth 연결, 이미지 사용권 확인, 검증 업로드, 자동 실행 등록이 남았다. 0건 업로드 상태다. |

상품 입력은 [기존 시트의 상품링크 탭](https://docs.google.com/spreadsheets/d/1oesvtPLMOOCHCTXkQAM0O82n8zObi7rnE1t_qYDNoCY/edit#gid=1606599455) A2부터 한다. 운영 스레드·워드프레스·특가 사이트는 A열 파트너스 링크, B열 상품명, C열 확인한 가격을 쓴다. CSV 주소는 `autodealcoupang/data/sheet_url.txt`에 있다. 10행의 호박고구마는 상품명의 `재판매1위` 때문에 워드프레스·특가 검수에서 제외됐다. 근거가 없으면 해당 표현을 빼고 다시 확인한다.

## 3. 우선 작업 — WordPress 예약 발행 마무리

1. GitHub 저장소의 Actions Secrets에서 `WP_COM_ACCESS_TOKEN` 저장 여부를 **이름만** 확인한다. 이전에는 브라우저에서 OS 클립보드 값을 자동으로 옮기지 못해 저장을 완료하지 않았다. 클립보드 잔존을 전제로 운영하지 않는다. 필요하면 기존 WordPress.com OAuth 앱의 사이트 범위 권한을 다시 승인받아 새 토큰을 만든다.
2. WordPress.com 앱 이름은 **상품 구매 가이드 자동화**, 공개 Client ID는 `155801`, 사이트는 `rmflvl.wordpress.com`, 등록된 콜백은 `http://localhost:18766/callback`이다. PC의 `data/wp-connect.py`는 연결 당시 쓰던 임시 도구다. 새 인증을 시작할 경우 콜백 수신기를 사용자 조작 동안 유지하고 동일 포트에 이전 수신기가 남지 않게 확인한다. 이전 콜백 코드는 재사용하지 않는다. 토큰 확인은 WordPress.com 공식 API의 인증 요청으로 한다.
3. 토큰을 **기존 GitHub 저장소 Actions Secret** `WP_COM_ACCESS_TOKEN`에 등록한다. 토큰과 앱 키는 채팅, 코드, 커밋, 운영 로그에 출력하지 않는다. `WP_URL=https://rmflvl.wordpress.com`을 저장소 변수로 설정한다. `*.wordpress.com`인 경우 코드가 공식 Bearer API를 사용하며 `WP_USER`, `WP_APP_PASSWORD`는 필요 없다. 유료 AI는 켜지 않는다.
4. [WordPress Actions 실행 화면](https://github.com/linkm0615/autodealcoupang/actions/workflows/autopost-wordpress.yml)에서 먼저 미리보기로 확인한다. 공개 운영에 필요한 설정은 `WP_DRY_RUN=0`, 그리고 자동 예약용 `WP_ENABLE_SCHEDULE=1`이다. 수동 운영 검증은 기본 브랜치의 `publish` 체크박스를 사용한다. 사용자 요청은 KST 10:17~19:17 매시간 한 번, 하루 최대 10건이다.
5. 첫 글은 [코멧 스프레이 밀대걸레 구매 가이드](https://rmflvl.wordpress.com/2026/12/15/autodeal-a0735ce36ebb4d733c6f3831/)다. 최초 발행 기록은 PC의 `autodealcoupang/data/state-wordpress.json`에만 있을 수 있다. 원격 워크플로는 별도 `wordpress-state` 브랜치에 기록한다. 기존 공개 슬러그를 조회해서 같은 글을 재생성하지 않는지 확인한다. 필요하면 첫 발행 기록만 안전하게 이관해 발행 시각과 예열 기준을 보존한다. 공개 글·워크플로 성공·원격 상태 파일을 각각 검증한다.
6. WordPress.com은 독창적인 콘텐츠를 중심으로 운영하고 제휴 링크는 내용에 관련될 때 사용하도록 안내한다. 상품 소개를 반복 발행하기 전에 실제 사용 상황, 비교 기준, 확인한 구성·옵션을 반영한다. 현재 코드는 다섯 가지 구성을 돌아가며 사용한다. [WordPress.com 수익화 안내](https://wordpress.com/support/monetize-your-site/)

## 4. 다음 작업 — 유튜브 쇼츠 연결

1. **대상 채널 결정이 먼저다.** YouTube Studio에서 로그인돼 있던 채널은 역사 콘텐츠 채널 **인류의 서사**(`UCr4yvSIJe6Wqqt-EGLE5lSw`)였다. 사용자가 쇼핑 콘텐츠를 이 채널에 올릴지, 별도 채널을 쓸지 정하지 않았다. 어느 채널에도 먼저 업로드하지 않는다.
2. 결정 후 Google Cloud에서 YouTube Data API v3와 데스크톱 OAuth 클라이언트를 설정한다. 토큰은 사용자가 승인한 PC 저장 경로에 두고 `PARTNERS_YOUTUBE_CLIENT`, `PARTNERS_YOUTUBE_TOKEN`, `PARTNERS_YOUTUBE_CHANNEL_ID`를 연결한다. 아동용 콘텐츠 설정도 실제 운영 기준을 확인하고 `PARTNERS_YOUTUBE_MADE_FOR_KIDS`를 설정한다. `python run.py youtube-login`으로 OAuth를 연결한다. 공식 채널 조회에서 설정한 채널 ID가 일치해야 업로드할 수 있게 코드가 점검한다. [YouTube 공식 업로드 안내](https://developers.google.com/youtube/data/guides/uploading_a_video)
3. 미리보기는 상위에서 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\start-shorts.ps1 -Preview`로 실행한다. 결과 파일은 `outputs/쇼츠/`와 `data/shorts/artifacts/`에서 확인할 수 있다. `-Preview`를 빼면 쇼츠만 실행하는 로컬 작업 서버가 시작된다. 관리 화면은 `http://127.0.0.1:18768/admin`. 쇼츠의 기본 처리 한도는 하루 2건이다. 10건 요청은 스레드와 워드프레스에만 적용됐다.
4. 공개에 사용할 상품 이미지는 권리 근거를 확인한다. 현재 렌더러는 자료가 없는 상품의 텍스트 미리보기는 만들 수 있지만, 라이브 쇼츠 작업은 사용 가능한 상품 이미지와 권리 근거를 요구한다. 쇼츠에는 화면·설명란 고지와 YouTube 유료 프로모션 필드를 유지한다. 실제 업로드 검증은 선택한 채널에 비공개로 시작하고, 공개 승인 후 전환한다. 현재 운영 경로의 `PARTNERS_ALLOW_SHORTS=1`은 공개 또는 예약 업로드 단계와 연결되므로 비공개 검증 전에 무심코 켜지 않는다.
5. **현재 테스트 코드 보완이 필요하다.** `partners/publish.py`에 업로드 전 채널 ID 조회가 추가됐지만 상위 `verify.py`의 업로드 모의 테스트는 아직 이 새 조회와 `PARTNERS_YOUTUBE_CHANNEL_ID`를 반영하지 않았다. 먼저 채널 일치/불일치 모의를 추가하고 전체 검증을 다시 실행한다. 그 뒤 Windows 자동 실행 등록과 재부팅 후 한 사이클을 확인한다.

## 5. 운영 원칙

- 상품 정보는 공개 상품 CSV 또는 쿠팡 파트너스 공식 API에서만 가져온다. 쿠팡 화면을 크롤링하거나 접근 제한을 우회하지 않는다. 가격·할인·재고·상품 사양을 추정하지 않는다.
- 스레드·워드프레스 문구에서 금지 표현, 근거 없는 숫자, 최저가, 판매 순위, 배송 도착 약속을 걸러낸다. WordPress의 대가성 고지는 첫 문단, 스레드 구매 링크가 있는 글의 대가성 고지는 기존 위치를 유지한다. 링크 없음 예열과 이후 링크 글 비율도 기존 원칙을 유지한다.
- 채널별 발행 기록은 분리한다. 스레드는 `main:data/state.json`, 원격 WordPress는 `wordpress-state:data/state-wordpress.json`, 쇼츠는 `data/shorts/partners.sqlite3`. 별도 슬롯이 없는 반복 재실행으로 같은 상품을 중복 공개하지 않는다.
- 기존 사용자는 세 곳의 실제 공개를 승인했고 YouTube는 별도 대상 선택이 남았다. 필요한 계정 승인·비밀 저장 등 사용자만 할 수 있는 단계에서만 요청한다. 유료 서비스 사용은 별도 승인을 받는다.
- 토큰, 비밀키, OAuth 응답은 출력하거나 인수인계 문서에 붙이지 않는다. 과거 WordPress 앱 키는 도구 출력에 노출된 뒤 재발급했다. 당시 연결 스크립트와 임시 상태 파일은 운영 코드나 원격 저장소에 올리지 않는다.

## 6. 완료 판정

스레드·특가 사이트 기존 운영 기록이 보존되고, WordPress가 GitHub Actions에서 별도 상태 기록과 함께 공개 글을 중복 없이 처리해야 한다. 쇼츠는 사용자가 선택한 채널에서 비공개 시험 업로드, 승인된 공개 설정, 재부팅 후 작업 복구까지 확인한다. 각 결과의 실제 링크와 실행 로그를 사용자에게 돌려준다.
