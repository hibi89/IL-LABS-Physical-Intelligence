# 실제 힘 파형의 단위 대조용 파일

[hammer-force.csv](hammer-force.csv) contains 243 numerical samples derived from René Kaufmann, Sindre Nordmark Olufsen, Egil Fagerholt and Vegard Aune (2021), **Experimental data for force reconstruction using impact hammer and deflectometry**, DataverseNO, V1.2. [Source DOI and data terms](https://doi.org/10.18710/TKS7SI) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

[00_ReadMe.txt](https://dataverse.no/api/access/datafile/113552)의 단위 정의를 사용했다. 자료 목록의 간단한 설명에는 파일의 시간과 힘이 반대로 적혀 있으므로 파일명과 설명서, 수치의 단조성을 확인한다. [hammer_time.txt](https://dataverse.no/api/access/datafile/108407)의 초를 10⁶배 하여 µs로 옮기고, [hammer_force.txt](https://dataverse.no/api/access/datafile/108326)의 N 값을 그대로 대응했다. ID와 채널 이름만 추가했다. 원본 수치의 MD5 대조, 변환과 별도 검산은 [touch_public.py](../../touch_public.py)에 있다. 원문 설명서와 이미지, 저자 연락처는 포함하지 않는다.

Import with unit N and an illustrative 10 N level. Bandwidth, independent onset time, clipping limit and reference uncertainty are unspecified here. Leave them blank. Compare the raw peak and full-window integral, without subtracting a baseline. This is a load cell on a hammer striking a plate. It provides no ground truth for gripper recontacts or slip. Do not score it as a robot test.

## Segment data · piezoelectric array

[IntelliMan-windows.csv.gz](IntelliMan-windows.csv.gz) is a **transformed subset** of the IntelliMan tactile dataset by Razan Khalifeh, Mohamad Yaacoub, Christian Gianoglio, Maurizio Valle and Yahya Abbass (2026). [Zenodo record and original files](https://zenodo.org/records/23949914) · [data DOI](https://doi.org/10.5281/zenodo.23949914) · [related article](https://doi.org/10.1109/LSENS.2026.3714000) · [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). Retain attribution and changes when sharing this data or an adaptation. No author or institution endorsement is implied. These terms apply to this data, independently of the software.

From 450 labelled segments in `textures_dataset`, removed incomplete/inconsistent groups and exact duplicate groups. Retained 140 groups of three, each with the central 40 samples × 8 original channels. Copied measured values in source units, added identifiers, split tags, class labels and a relative timestamp in microseconds at 2 kHz. Compressed as gzip with no timestamps. The app replaces train/test with three blocks for the pooled example. [Protocol](../../../docs/TOUCH02.md) · [extractor and independent checks](../../touch_windows.py) · [all outcomes](../../../reports/touch02/README.md).

- Original Dataset.zip MD5 for file identity as provided by Zenodo · `10ca4478a542c3f254add97385bada41`
- Uncompressed subset SHA-256 (UTF-8, LF) · `67a7e1575237ac528800aba6a69c81558f8b56b130e758de079d288b1053eaae`
- Preselected windows. The data alone do not establish onset detection, sensor bandwidth, a new object's behavior, safety or latency.
