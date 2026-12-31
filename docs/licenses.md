# 라이선스와 함께 쓸 수 있는 것

16일차 · PM 작성 · 개발 검토 · 상태 작성 · v0.1

[LICENSE](../LICENSE) · [로드맵 4단계](roadmap.md#4단계-육면체가-아닌-물건) · [로봇 모델](../models/README.md) · [산출물 목록](register.md#배포-묶음)

**이 저장소의 코드, 설정과 문서는 [GNU AGPL 3판 또는 그 이후 판](../LICENSE)으로 공개합니다.** SPDX 표기는 [`AGPL-3.0-or-later`](https://spdx.org/licenses/AGPL-3.0-or-later.html)입니다. 4단계의 후보인 Ultralytics의 YOLO가 AGPL-3.0이라, 유료 계약 없이 쓰려면 그것을 쓰는 프로젝트 전체를 [같은 조건으로 공개](https://www.ultralytics.com/license)해야 합니다.

누구나 쓰고, 고치고, 나눠 줄 수 있습니다. 대신 세 가지를 지킵니다.

- **남에게 줄 때는 소스도 함께 줍니다.** 그대로 주든 고쳐서 주든 저작권 표시를 남기고 같은 라이선스를 붙입니다.
- **고친 것을 줄 때는 고쳤다는 사실과 날짜를 눈에 띄게 적습니다**([5조](https://www.gnu.org/licenses/agpl-3.0.html#section5)). README의 첫머리나 바꾼 기록에 적으면 됩니다.
- **고친 판을 네트워크로 쓰게 할 때도 소스를 줍니다**([13조](https://www.gnu.org/licenses/agpl-3.0.html#section13)). 쓰는 사람 모두가 그 판의 소스를 무료로 받을 수 있어야 합니다. 웹 화면이 없고 명령만 주고받는 프로그램도 마찬가지입니다. 우리 웹 화면에서는 맨 아래의 **소스 코드** 링크가 그 자리입니다. 고친 판을 띄우는 사람은 링크도 그 판의 소스로 바꿉니다.

## YOLO, COCO, DINOv3와 맞나

셋 다 아직 저장소에 없습니다. [4단계](roadmap.md#4단계-육면체가-아닌-물건)에서 쓰기 전에 조건을 대조했습니다. **YOLO와 COCO는 맞고, DINOv3는 묶어서 배포할 수 없습니다.**

| 쓸 것 | 라이선스 | 이 저장소와 함께 |
| --- | --- | --- |
| Ultralytics YOLO의 코드와 학습된 모델 | [AGPL-3.0](https://www.ultralytics.com/license) | **됩니다.** 저장소에 넣거나 묶어서 배포해도 됩니다 |
| [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) | Apache-2.0 | 됩니다. 저작권 표시와 라이선스 원문을 함께 둡니다 |
| COCO의 정답(annotation) | CC BY 4.0 | 됩니다. 출처를 적습니다 |
| COCO의 사진 | 올린 사람의 것이고 Flickr의 약관을 따름 | 넣지 않습니다. 배울 때 [COCO](https://cocodataset.org/#download)에서 받습니다 |
| **DINOv3의 코드, 가중치, 문서** | [DINOv3 License](https://ai.meta.com/resources/models-and-libraries/dinov3-license/), 2025년 8월 14일 | **묶어서 배포할 수 없습니다.** 쓰는 사람이 따로 받아 쓰는 것은 됩니다 |
| [DINOv2](https://huggingface.co/facebook/dinov2-small) | Apache-2.0 | 됩니다. DINOv3 대신 쓸 수 있습니다 |

### DINOv3만 따로 두는 까닭

DINOv3의 라이선스는 군사, 무기, 핵, 간첩 활동과 제재 대상에 쓰는 것을 막고, 남에게 줄 때 같은 계약을 붙이게 합니다. AGPL은 받은 사람의 권리를 더 제한하지 못하게 합니다([10조](https://www.gnu.org/licenses/agpl-3.0.html#section10)). 그래서 둘을 한 프로그램으로 묶어 나눠 주면 어느 한쪽을 어기게 됩니다. 우리 코드의 라이선스를 무엇으로 고르든 DINOv3에 붙은 조건은 없어지지 않습니다. 자유 소프트웨어 재단도 쓰임을 막는 [Llama](https://www.gnu.org/licenses/license-list.html#llama)의 라이선스를 자유 소프트웨어 라이선스로 보지 않습니다. DINOv3를 두고 한 말은 아니고, 위의 해석은 우리가 원문을 읽고 내린 것입니다.

쓰게 되면 이렇게 합니다.

1. **저장소, Docker 이미지와 [배포 묶음](register.md#배포-묶음)에 넣지 않습니다.** 코드도 가중치도 마찬가지입니다.
2. **쓰는 사람이 [Meta](https://ai.meta.com/dinov3/)에서 조건에 동의하고 직접 받습니다.** 프로그램은 그 파일을 읽기만 하고, 파일이 없으면 그 기능만 끕니다.
3. 설명서와 화면에 “Built with DINOv3”를 적습니다. 결과를 발표할 때도 썼다고 밝힙니다.
4. 이 조건이 맞지 않으면 DINOv2를 씁니다. 비슷한 물건을 [조금 더 헷갈립니다](roadmap.md#4단계-육면체가-아닌-물건).

## 우리가 만들지 않은 것

아래는 저장소에 들어 있지만 AGPL이 아닙니다.

| 무엇 | 조건 |
| --- | --- |
| [SO-101 모델](../models/robotstudio_so101/README.md) | [Apache-2.0](../models/robotstudio_so101/LICENSE) |
| [`docker/`](../docker/README.md#구성-출처)에 옮겨 온 교재의 예제 | [MIT](../docker/LICENSE.python-book) |
| 교안의 그림. `static/day`로 시작하는 파일 | 과정의 자료입니다. 다시 쓰려면 과정에 묻습니다 |
| [탁자의 제품 사진](../static/table_am7t-106mp.jpg) | [제품 페이지](scene.md#공통-탁자)의 것입니다. 다시 쓰려면 판매처에 묻습니다 |

Python과 npm 패키지는 저장소에 이름과 버전만 있고 저마다의 라이선스를 따릅니다. 지금 화면과 로봇에 쓰는 것은 모두 AGPL과 함께 배포할 수 있습니다(MIT, ISC, BSD, Apache-2.0, MPL-2.0, Unlicense). 화면을 빌드하면 패키지의 라이선스가 `licenses.md`에 모입니다.

## 새 패키지나 모델을 넣기 전에

1. 라이선스를 찾습니다. 패키지는 `LICENSE` 파일, 모델과 자료는 받는 곳의 설명에 있습니다. 코드와 가중치의 라이선스가 다를 수 있으므로 따로 봅니다.
2. [자유 소프트웨어 재단의 목록](https://www.gnu.org/licenses/license-list.html)에서 GPL 3판과 함께 쓸 수 있는지 봅니다.
   - MIT, ISC, BSD(3조항까지), Apache-2.0, MPL-2.0, LGPL과 GPL의 3판은 됩니다. 자료는 CC BY 4.0과 CC0도 됩니다.
   - GPL 2판만 허용하는 것, 상업적 이용이나 특정한 쓰임을 막는 것, 라이선스가 적혀 있지 않은 것은 저장소에 넣지 않습니다.
3. 남이 만든 파일을 옮겨 오면 저작권 표시와 라이선스 원문을 같은 폴더에 두고 위의 표에 한 줄을 더합니다.

## 확인하지 못한 것

- COCO의 약관은 원문의 페이지가 자동으로 읽히지 않아, 그 글을 옮겨 적은 [데이터셋 카드](https://huggingface.co/datasets/shunk031/MSCOCO)로 확인했습니다. 쓰기 전에 [원문](https://cocodataset.org/#termsofuse)을 읽습니다.
- YOLO로 배운 모델까지 AGPL-3.0이라는 것은 Ultralytics의 설명입니다. 다르게 보는 사람도 있을 수 있지만 우리는 그 설명을 따릅니다.
- 12월 31일에 읽은 내용이고 법률 자문이 아닙니다. 제품으로 팔거나 회사에서 쓰려면 변호사에게 묻습니다.
