# TetrioCoach: An Adaptive Tetris AI Coaching System Based on Large-Scale Replay Data Analysis

**TetrioCoach: 대규모 리플레이 데이터 기반 적응형 테트리스 AI 코칭 시스템**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)

---

## Overview

TetrioCoach is an AI-powered coaching system for competitive Tetris (TETR.IO) that automatically analyzes player replays, classifies weaknesses using machine learning, and generates personalized training feedback — all without external LLM dependencies.

### Key Features

- **ML Weakness Classifier**: GradientBoosting model trained on 61,935 real matches (7.7M placements) from top 500 players, achieving 96.2% test accuracy (`training/models/training_meta.json`)
- **16 Build Patterns**: Comprehensive database of competitive Tetris openers and strategies (TKI, DT Cannon, PCO, STSD, etc.) sourced from [Hard Drop Wiki](https://harddrop.com/wiki/Opener) and [FOUR.lol](https://four.lol/)
- **11-Tier Recommendation Matrix**: Rank-specific build recommendations from beginner (C) to top-level (X+)
- **Dual Data Pipeline**: Supports both online TETR.IO API (summary stats) and local `.ttrm` replay files (detailed stats including T-Spin types, line clears, finesse)
- **Self-contained Inference**: Complete feedback generation in <100ms with zero API calls

---

## System Architecture

```
L1 — DATA ACQUISITION
├── TETR.IO Public API (APM/PPS/VS/Garbage)
├── Local .ttrm Replay Files (full replay events)
├── Kaggle Dataset (7.7M placements, top 500 players)
└── Build Pattern DB (16 builds, 11 tiers)

L2 — STATISTICAL ANALYSIS
├── Aggregation Engine (30+ metrics)
├── Board Simulator (SRS + DAS/ARR replay)
├── Play Style Analyzer (speed/attack/defense tags)
└── Build Pattern Detector (TKI/DT/PCO/STSD)

L3 — AI INTELLIGENCE
├── ML Weakness Classifier (GradientBoosting, 96.2%)
├── Rule-based Evaluator (benchmark thresholds)
└── Heuristic Board Evaluator (height/holes/bumpiness)

L4 — FEEDBACK GENERATION
├── Coaching Report (8-section analysis)
├── Training Roadmap (tier-specific 20-min routines)
├── Build Advisor (counter strategies)
└── Matchup Advice (ML-driven priority)
```

---

## Installation

### For Users (Windows Installer)

1. [Releases](https://github.com/DameDeveloper/tetrio-coach/releases) 페이지에서 `TetrioCoach_Setup_x.x.x.exe` 다운로드
2. 인스톨러 실행 → 언어 선택 (한국어 / English / 中文 / 日本語)
3. 설치 경로 지정 (기본: `%LOCALAPPDATA%\TetrioCoach`)
4. 설치 완료 → 바탕화면 또는 시작메뉴의 **TetrioCoach** 아이콘 클릭

> Python 설치 불필요. 모든 의존성이 인스톨러에 포함되어 있습니다.

### For Developers (Source)

```bash
git clone https://github.com/DameDeveloper/tetrio-coach.git
cd tetrio-coach
pip install -r requirements.txt
python tetrio_coach.py
```

---

## Quick Start

### 1. 온라인 분석 (닉네임만 입력)
1. "온라인 전적 연동" 선택
2. TETR.IO 닉네임 또는 프로필 URL 입력 (예: `lazy_ningen`)
3. **▶ AI 코칭 분석 시작** 클릭
4. AI 코칭 / 통계 요약 / 훈련 로드맵 탭에서 결과 확인

> 온라인 모드에서는 APM, PPS, VS 등 기본 통계만 분석됩니다.

### 2. 로컬 리플레이 분석 (상세 분석)
1. "로컬 리플레이 파일" 선택
2. **+ 파일 추가**로 `.ttrm` 파일 선택 (여러 개 가능)
3. 닉네임 입력 후 분석 시작
4. T-Spin 상세, 라인 클리어, Finesse 등 전체 통계 확인 가능

> `.ttrm` 파일은 TETR.IO 게임 내에서 리플레이 저장 시 생성됩니다.

### 3. 언어 변경
- 사이드바 하단의 언어 드롭다운에서 변경
- 앱 재시작 시 적용

### Python API (개발자용)
```python
from tetrio_coach import parse_local_ttrm, compute_aggregates_v2
from training.feedback_generator import generate_full_feedback

result = parse_local_ttrm("replay.ttrm", "player_name")
agg = compute_aggregates_v2(result["rounds"])
coaching, roadmap = generate_full_feedback(agg, "player_name")
print(coaching)
print(roadmap)
```

### ML 모델 재학습 (선택)
```bash
pip install kagglehub
python training/train_from_kaggle.py --max-games 60000
```

### 인스톨러 빌드 (개발자용)
```bash
pip install pyinstaller
# NSIS 설치: https://nsis.sourceforge.io/Download
python build.py
```

---

## Build Lab (v2 실험 기능)

TetrioCoach 분석 결과를 로컬 웹앱으로 이어서 보는 기능입니다. 서버는 `127.0.0.1` 임시 포트에만 열리고 토큰으로 보호되며, TETR.IO 서버에 대량 요청을 보내지 않습니다.

| 화면 | 내용 |
|---|---|
| 비교 | 내 리플레이와 같은 큐를 쓰는 봇 플레이를 나란히 재생하고 분기점·평가 그래프를 봅니다 |
| 빌드 시연 | 빌드 DB(fumen 기반)의 페이지를 재생합니다 |
| 연습 | 빌드 가이드, 이탈 경고, 되돌리기, 재시작, 힌트가 있는 연습 모드 |
| 추천 | 설문과 분석 결과로 빌드를 추천합니다. 계산된 커버리지는 하한값으로 표시됩니다 |

![비교](docs/img/lab-compare.png) ![빌드 시연](docs/img/lab-build-demo.png)
![연습](docs/img/lab-practice.png) ![추천](docs/img/lab-recommend.png)

> 스크린샷은 영어 UI와 합성(mock) 데이터입니다.

```bash
python lab_server.py --mock      # mock 데이터로 서버 실행 (출력된 URL을 브라우저에서 열기)
python -m solver coverage --out coverage_report.json     # 빌드 커버리지 계산
python -m solver.discover        # 새 빌드 후보 발굴 (결과는 검토 전)
python -m pytest -q              # 테스트
```

- 비교 화면은 WebM 영상으로 저장할 수 있습니다. `ffmpeg`가 PATH에 있으면 GIF/MP4 버튼도 나타납니다(실제 ffmpeg 변환은 아직 검증되지 않았습니다).
- **한계(UNVERIFIED):** 프레임 층과 기본 규칙값은 실제 리플레이로 검증되지 않았고 실제 TETR.IO와 동일하다고 주장하지 않습니다. 봇 가중치는 합성 데이터로만 보정했습니다. 빌드 DB의 "verified"는 출처의 fumen을 디코드했다는 뜻이지 정답성 검증이 아닙니다. 자세한 내용은 `docs/QA_REPORT.md`, `docs/RULES.md`, `docs/WINDOWS_CHECKLIST.md`.

---

## Pre-trained Models

Pre-trained model artifacts are included in `training/models/` for immediate use:

| File | Description | Size |
|------|-------------|------|
| `kaggle_classifier.pkl` | GradientBoosting weakness classifier trained on 20K games | 4.9 MB |
| `kaggle_scaler.pkl` | StandardScaler for feature normalization | 0.6 KB |
| `tier_benchmarks.json` | Per-tier statistics (mean, std, percentiles) | 1.2 KB |
| `weakness_classifier.pkl` | Fallback RandomForest classifier (synthetic data) | 3.3 MB |

---

## Project Structure

```
tetrio-coach/
├── tetrio_coach.py              # Main application (Tkinter GUI + parser + stats)
├── _paths.py                    # PyInstaller-compatible path utilities
├── i18n.py                      # Multi-language support (ko/en/zh/ja)
├── locales/                     # Translation files
│   ├── ko.json                  # 한국어
│   ├── en.json                  # English
│   ├── zh.json                  # 中文
│   └── ja.json                  # 日本語
├── training/
│   ├── feedback_generator.py    # Coaching report & roadmap generation
│   ├── evaluator.py             # Player profiling & weakness detection
│   ├── ml_model.py              # ML classifier (predict / train)
│   ├── build_patterns.py        # 16 build patterns + tier recommendations
│   ├── board_simulator.py       # ttrm replay → board state simulator
│   ├── cold_clear_engine.py     # Cold Clear bot wrapper (optional)
│   ├── collect_top_players.py   # TETR.IO leaderboard data collector
│   ├── train_from_kaggle.py     # Kaggle dataset training pipeline
│   └── models/                  # Pre-trained model artifacts (.pkl, .json)
├── assets/
│   └── tetrio_coach.ico         # App icon
├── build.py                     # Unified build script (PyInstaller + NSIS)
├── tetrio_coach.spec            # PyInstaller spec file
├── installer.nsi                # NSIS installer script
├── version_info.txt             # Windows version resource
├── requirements.txt             # Python dependencies
├── LICENSE                      # MIT License
└── README.md
```

---

## ML Model Performance

Evaluated on 4,000 test samples (stratified 80/20 split from 20,000 games):

| Class | Precision | Recall | F1-Score | Support |
|-------|-----------|--------|----------|---------|
| attack | 0.97 | 0.97 | 0.97 | 1,293 |
| defense | 0.96 | 0.97 | 0.96 | 1,106 |
| speed | 0.96 | 0.96 | 0.96 | 1,017 |
| tspin | 0.95 | 0.93 | 0.94 | 584 |
| **Macro avg** | **0.96** | **0.96** | **0.96** | **4,000** |

Accuracy 0.962, **Macro F1-score 0.960**, 5-fold CV Macro F1 0.956 (±0.003). Labels are derived via K-Means clustering (k=8) of the 10-feature vectors to avoid circular reasoning, with noise-injection oversampling to balance classes.

**Top feature importances**: `lines_per_piece` (28.6%), `rating_norm` (21.7%), `max_btb` (15.9%), `tspin_rate` (6.4%)

### Separation of Concerns: Style Classification vs. Tier Calibration

The ML style classifier is trained on the curated top-500 (elite) placement data, where style archetypes are cleanest. Skill-level calibration is handled separately by an **empirical all-tier benchmark** (`training/models/tier_benchmarks_all.json`): 1,080 players sampled from the live TETR.IO leaderboard (100 per tier across 11 tiers C→X+). Tier estimation uses nearest-centroid matching against these real per-tier means (APM/PPS/VS), so a lower-tier player is assessed against the norms of their own tier rather than absolute thresholds. Regenerate via `python training/collect_all_tiers.py`.

---

## Training Data

The ML model was trained on the [Tetr.io Top Players Replays](https://www.kaggle.com/datasets/n3koasakura/tetr-io-top-players-replays) dataset by n3koasakura (2024), containing 61,935 match replays and 7,716,524 individual piece placements from the top 500 Tetra League players. The raw dataset (1.4 GB) is not included in this repository — download from Kaggle to retrain.

---

## Research Paper

A full academic paper outline accompanies this system, available in both languages:

- **English**: [TetrioCoach_Paper_Outline_EN.pdf](TetrioCoach_Paper_Outline_EN.pdf)
- **한국어 (Korean)**: [TetrioCoach_Paper_Outline.pdf](TetrioCoach_Paper_Outline.pdf)

Both versions are generated by `generate_paper_pdf_en.py` and `generate_paper_pdf.py` respectively, and cover the system architecture, methodology (K-Means + Gradient Boosting hybrid pipeline), results, case studies, and limitations.

---

## Citation

If you use TetrioCoach in your research, please cite:

```bibtex
@software{lee2026tetriocoach,
  author       = {Lee, ChangHo},
  title        = {{TetrioCoach}: An Adaptive Tetris {AI} Coaching System
                  Based on Large-Scale Replay Data Analysis},
  year         = {2026},
  url          = {https://github.com/DameDeveloper/tetrio-coach},
  license      = {MIT}
}
```

---

## AI Disclosure

The development of this system utilized Anthropic's Claude as an assistive tool for code implementation support, literature search, and document structuring. All research design decisions, experimental design, result interpretation, and academic claims were made solely by the author (LeeChangHo). This disclosure follows the AI usage transparency guidelines recommended by IEEE, ACM, and Nature.

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.

## Acknowledgments

- [TETR.IO](https://tetr.io/) — Game platform and public API
- [n3koasakura](https://www.kaggle.com/datasets/n3koasakura/tetr-io-top-players-replays) — Kaggle replay dataset
- [Hard Drop Wiki](https://harddrop.com/wiki/Opener) & [FOUR.lol](https://four.lol/) — Build pattern references
- [Cold Clear](https://github.com/MinusKelvin/cold-clear) by MinusKelvin — Tetris bot engine reference
