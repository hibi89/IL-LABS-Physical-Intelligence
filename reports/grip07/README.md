# IL GRIP 1.0 R2 · 판매판 통합 검수

기준 1e84431에 Picasso 패치 0eb2bd0을 적용한 [승인본 91a6085](https://github.com/hibi89/IL-LABS-Physical-Intelligence/tree/91a6085/src/ilgrip)는 소스 ZIP과 줄바꿈 정규화 후 모두 일치했다. HTML SHA-256도 [전달 기록](../grip-picasso.md)과 일치했다. 앱 화면은 창 제목과 PREVIEW 표기를 판매판 버전으로 바꿨다. 설치 경로와 바로가기는 R1과 분리했다. 프로젝트 데이터 규격은 유지했다.

## 후속 개발 기준

- 승인본의 데스크톱 3열 순서(시험 조건, 공칭 동작, 후보와 위험도), 어두운 장면과 밝은 패널, 주황색 중심 파지 구간과 검은 현재값, 3종 위험 막대와 수치, 좁은 화면의 메뉴와 비교 도구를 유지한다. 편심은 별도 검사다.
- tests/grip_buyer.py는 판매 ZIP에서 1280px 배치, 두 표식의 색상과 기본 예제 위치, 하한 미만·간격 불일치·구간 내·상한 초과, 한영 320~1600px 여섯 폭의 문서 넘침을 확인한다. 향후 화면 변경은 승인본과 preview.png, chrome-mobile.png, msedge-mobile.png를 대조한다. 자동 검사는 모든 픽셀과 실제 휴대기기를 검증하지 않는다.

## 결과

빈 출력 폴더를 지정해 tests/grip_release.ps1을 실행했다. 외부 장비·별도 PC·실제 구매자·서명은 검증 범위에 없다.

- 오차 0, 질량 1 kg, 마찰계수 1, 가속도 2 m/s², 패드 500 mm², 한도 15 kPa에서 R1은 15.000000000001 N 압력 초과와 11.8099999999999 N 마찰 부족을 모두 놓쳤다. R2는 둘 다 검출했다. [독립 십진 기준](../../tests/grip_decimal.py)으로 질량·힘 배율·초기 힘·마찰계수를 바꾼 96건 일치. 실수 입력으로 표현 가능한 자릿수에서 검사했다. 고정값 표본과 해석 판정은 계산을 공유한다.
- 운동 500건 최대 차이 7.11e-14 mm 이하, 확률 320건 최대 차이 4.73e-13 이하. 1만 회 표본의 최대 차이는 약 1.42%p였다. 연속 분포 적분과 운동 허용차는 유지했다.
- Chrome과 Edge의 WebGL2 및 Chrome 2D에서 각각 4,004개 수치 상태와 16회 탐색 통과. PDF, CSV, 프로젝트 저장·복원, 한영 전환, ZIP 14개 파일과 MIT 고지 확인. ZIP의 4쪽 설명서에서 버전과 구간 설명을 확인했다.
- ZIP 설치기로 격리 폴더에 R1과 R2를 함께 설치했다. R2 HTML은 ZIP과 바이트가 일치했으며 R2 제거 뒤 R1이 그대로 남았다. 실제 시작 메뉴에 설치하지 않았다.

## 이번 로컬 판매판 SHA-256
- 2b8d0bbef0cddffac4ee82440abeb1f2454f44ad087f449792e77fe1804ce27a  IL-GRIP-1.0.zip
- edbb9f2fb09f868deec31e8e731495bd37f9565a321beeca8410094fbfc38bdd  IL-GRIP-Setup.exe
- 6fb4d06bec788618e7abc865aededeac1d9714749b82692ffeb97aa912ae6b9b  IL-GRIP.html
- 0825257285900c850a73dd70126a469de1a24937dc5dfabd2b3f54f60ab9a56c  Guide.pdf
