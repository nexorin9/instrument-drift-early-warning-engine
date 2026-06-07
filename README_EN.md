# Instrument Drift Early Warning Engine

## Project Overview

Instrument Drift Early Warning Engine — reads periodic QC data and patient result data from LIS, uses CUSUM/EWMA statistical process control methods to establish instrument baselines, predicts drift trends, and automatically issues warnings before calibration cycles, prompting the equipment department to intervene early.

## Core Features

- **CUSUM Control Chart**: Detects persistent mean shifts in instruments
- **EWMA Control Chart**: Sensitive to persistent drift
- **Drift Prediction**: Predicts next out-of-limit time based on linear regression
- **Multi-format Output**: CLI color report, JSON, CSV, HTML visualization

## Tech Stack

- Python 3.10+
- scipy / numpy / pandas: Data processing
- statsmodels: Statistical process control
- click: CLI framework
- rich: Color terminal output
- matplotlib: Chart generation

## Core Modules

```
instrument-drift-early-warning-engine/
├── src/
│   ├── data_models.py        # Data model definitions
│   ├── data_loader.py         # CSV data loader
│   ├── cusum_engine.py       # CUSUM control chart engine
│   ├── ewma_engine.py         # EWMA control chart engine
│   ├── spc_factory.py        # SPC engine factory
│   ├── drift_predictor.py    # Drift prediction module
│   ├── report_formatter.py # CLI color report generator
│   ├── json_exporter.py      # JSON exporter
│   ├── csv_exporter.py # CSV exporter
│   ├── chart_generator.py    # matplotlib trend charts
│   ├── web_visualizer.py     # HTML visualization
│   ├── config_loader.py      # YAML config loader
│   ├── logging_config.py     # Logging module
│   └── batch_analyzer.py     # Batch analysis
├── data/                     # Sample data
├── templates/                # HTML templates
├── cli.py                    # CLI main entry
├── config.yaml               # Configuration file
└── requirements.txt          # Dependencies
```

## Usage

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Basic Usage

```bash
# Analyze a single CSV file
python cli.py --input data/sample_injected_drift.csv --method auto

# Specify analysis method
python cli.py --input data/sample_injected_drift.csv --method cusum

# Output JSON format
python cli.py --input data/sample_injected_drift.csv --format json --output result.json

# Batch analysis
python cli.py --batch --input data/

# Generate charts
python cli.py --input data/sample_injected_drift.csv --chart-output charts/

# Generate HTML report
python cli.py --input data/sample_injected_drift.csv --html-output html/
```

### Parameter Description

| Parameter | Description |
|------|------|
| `--input` | Input CSV file path or directory |
| `--method` | Analysis method: `cusum`, `ewma`, `auto` (default auto) |
| `--format` | Output format: `cli` (default), `json` |
| `--output` | Output file path |
| `--instrument` | Filter by instrument ID |
| `--test-item` | Filter by test item |
| `--batch` | Batch analysis mode |
| `--chart-output` | Chart output directory |
| `--html-output` | HTML report output directory |
| `--verbose` | Show detailed logs |
| `--quiet` | Silent mode |

## Data Format

Input CSV must contain the following fields:

| Field | Description |
|------|------|
| `instrument_id` | Instrument ID |
| `test_item` | Test item code |
| `result_value` | Result value |
| `result_time` | Result time (ISO format) |

## Parameter Tuning Guide

Correctly setting CUSUM and EWMA parameters is key to accurate early warnings. Below are the physical meanings of each parameter, selection methods, and tuning recommendations.

### CUSUM Parameter Details

CUSUM (Cumulative Sum) control chart detects persistent drift by accumulating small deviations from the target value, and is very sensitive to small persistent mean shifts.

#### k — Allowable Shift (Reference Value)

- **Physical meaning**: k represents the **standard deviation multiple allowed to deviate from the target value**, i.e., the minimum shift considered "abnormal"
- **Value range**: Usually **0.25–1.0 times** the target standard deviation σ
  - k = 0.5σ: Standard choice, sensitive to shifts above 0.5σ
  - k = 0.25σ: More sensitive, can detect smaller shifts, but false positives increase
  - k = 1.0σ: Insensitive, only detects large shifts above 1σ
- **Relationship with detection capability**: Smaller k is more sensitive to small shifts, but more false alarms; larger k is more conservative but may miss early drift
- **Practical recommendations**:
  - High quality QC data, low noise → use smaller k (e.g., 0.25–0.5)
  - Patient result data with high noise → use larger k (e.g., 0.5–1.0)
  - First deployment, unfamiliar with instrument characteristics → start with k = 0.5

#### h — Control Limit (Decision Boundary)

- **Physical meaning**: h is the **control limit threshold** for the CUSUM cumulative statistic; exceeding it triggers a warning
- **Value range**: Usually **4–6 times** the target standard deviation σ
  - h = 4: Tight, fast detection, but high false positives
  - h = 5: Standard recommendation, balanced
  - h = 6: Loose, only triggers on obvious drift
- **Relationship with detection delay**: Smaller h detects faster, but noise can also trigger; larger h is more robust but delays detection
- **Practical recommendations**:
  - Critical items (e.g., blood glucose, electrolytes) → use smaller h (e.g., 4–4.5) for early detection
  - General monitoring → h = 5
  - Noisy instruments → use larger h (e.g., 5.5–6) to reduce false alarms

#### CUSUM Parameter Selection Process

1. Collect at least **100–200 stable period data points** (no known drift events) for this instrument
2. Calculate the data's mean (target_mean) and standard deviation (target_std)
3. Start with k = 0.5, h = 5, run CUSUM on stable period data
4. Count false alarms during stable period (false positive rate)
   - Too many false alarms → increase h or decrease k
   - No false alarms → can appropriately decrease h to improve sensitivity
5. Validate detection capability with injected drift data, confirm drift is captured

### EWMA Parameter Details

EWMA (Exponentially Weighted Moving Average) control chart detects drift through exponentially weighted smoothing of historical data, and is sensitive to persistent shifts and trend changes.

#### λ (lambda) — Smoothing Coefficient

- **Physical meaning**: λ controls the decay rate of historical data weight in the EWMA statistic
  - Smaller λ → higher weight on historical data → less sensitive to short-term fluctuations → suitable for detecting slow drift
  - Larger λ → lower weight on historical data → more sensitive to short-term fluctuations → suitable for detecting rapid changes
- **Value range**: **0.05–0.5**, recommended **0.1–0.3**
  - λ = 0.1: Very smooth, only captures significant trends, larger delay
  - λ = 0.2: Standard choice, balanced sensitivity and robustness
  - λ = 0.3: More sensitive, captures faster changes, but more noise
- **Relationship with detection delay**: Smaller λ means larger delay (good for slow drift), larger λ means smaller delay (good for fast changes)
- **Practical recommendations**:
  - Slow drift development (days to weeks) → λ = 0.1–0.15
  - Faster drift development (hours to days) → λ = 0.2–0.3
  - Uncertain → λ = 0.2 as starting point

#### L — Control Limit Multiplier

- **Physical meaning**: L is the multiple of the control limit width (based on σ), determining the warning trigger threshold
- **Value range**: Usually **2.5–3.5 times** the standard deviation
  - L = 2.5: Tight, sensitive, slightly higher false positives
  - L = 3.0: Standard recommendation
  - L = 3.5: Loose, robust, lower false positives
- **Relationship with data distribution**: EWMA control limits are dynamic and stabilize over time; L affects the control limit width in the initial period
- **Practical recommendations**:
  - Stable data, low noise → L = 2.5–2.8
  - General case → L = 3.0
  - High or uneven noise → L = 3.0–3.5

#### EWMA Parameter Selection Process

1. Collect at least **50–100 stable period data points**
2. Calculate the data's standard deviation σ
3. Select λ (recommend starting from 0.2)
4. Run EWMA with L = 3.0 on stable period data
5. Adjust:
   - Too many false alarms → increase L
   - Significant detection delay → decrease λ (but may increase delay, need to balance)

### CUSUM vs EWMA Comparison and Selection

| Feature | CUSUM | EWMA |
|------|-------|------|
| Sensitivity to shift type | Best for persistent small shifts (0.5σ–1σ) | Persistent shifts and trend changes |
| Detection speed | Fast (accumulates quickly for persistent shifts) | Slightly slower (smooth effect has delay) |
| Parameter complexity | 2 (k, h) | 2 (λ, L) |
| For sudden large shifts | Fair (suited for persistent small shifts) | More sensitive |
| Applicable scenarios | Early drift warning, slow drift detection | Trend monitoring, sudden change detection |

**Selection recommendations**:
- Slow drift (small drift amount, slow development) → **CUSUM**
- Trend changes, want to see smooth trend line → **EWMA**
- Uncertain → `method=auto`, system selects automatically

### Recommended Parameters Table (by Instrument/Test Type)

The following parameters are empirical values, applicable to general LIS instrument QC data and patient result data.

#### By Instrument Type

| Instrument Type | Example Items | k | h | λ | L | Notes |
|----------|----------|---|---|---|-------|------|
| Biochemistry Analyzer | GLU, ALT, AST, BUN, CRE | 0.5 | 5.0 | 0.2 | 2.5 | Routine biochemistry, drift usually within 0.5σ |
| Immunoassay Analyzer | TSH, FT3, FT4, AFP, CEA | 0.5 | 4.5 | 0.1 | 3.0 | Immunoassay items change slowly, sensitive to small shifts |
| Hematology Analyzer | WBC, RBC, HGB, PLT | 0.75 | 4.0 | 0.3 | 2.5 | Hematology data has slightly higher dispersion, appropriately relax control limits |
| Coagulation Analyzer | PT, APTT, FIB | 0.5 | 5.0 | 0.2 | 3.0 | Coagulation items are sensitive to shifts, use tighter control limits |

#### By Data Quality

| Data Quality | Noise Level | Recommended Config | Notes |
|----------|----------|----------|------|
| High (CV < 2%) | Low | k=0.25, h=5.5, λ=0.1, L=3.0 | High precision instruments, use more sensitive parameters |
| Good (CV 2–5%) | Medium | k=0.5, h=5.0, λ=0.2, L=2.5 | Standard config |
| Fair (CV 5–10%) | Higher | k=0.75, h=4.5, λ=0.3, L=2.5 | Higher noise, tighten control limits |
| Poor (CV > 10%) | High | k=1.0, h=4.0, λ=0.3, L=3.5 | Only detect obvious shifts, avoid frequent false alarms |

> **Note**: CV (Coefficient of Variation) = standard deviation / mean × 100%, reflects the relative dispersion of data. Calculate with `pandas`: `cv = df['result_value'].std() / df['result_value'].mean() * 100`

### Auto-tuning Recommendations

If unsure which parameters suit the instrument, follow this process to automatically find a suitable starting point:

1. **Calculate baseline statistics**: Compute mean and standard deviation from stable period data
2. **Run sensitivity analysis**: Backtest with different parameter combinations on stable period data, select the smallest h or largest L with false alarm rate < 5%
3. **Validate with known drift data**: Use injected drift data to verify parameters can capture known drift
4. **Progressive adjustment**: After going online, fine-tune parameters every 1–2 weeks based on actual false alarm/miss rates

## Data Privacy and Security

### Data Processing Principles

- **Local processing**: All data processing is done locally, **no data uploaded to any external service**, no network requests
- **Zero data leakage**: CSV files are only read locally; after CUSUM/EWMA analysis, results are output directly to local files
- **No cloud dependency**: This tool does not rely on any third-party cloud services or APIs, suitable for hospital intranet environments

### LIS Data Anonymization Recommendations

Before importing LIS data into this tool, it is recommended to perform the following anonymization:

| Privacy Field | Recommended Handling |
|----------|--------------|
| Patient name | Delete or replace with patient ID |
| Patient ID number | Delete or mask middle digits |
| Patient contact info | Delete |
| Home address | Delete |
| Medical record number / Outpatient number | Keep (for data traceability) |

**Minimum field set**: This tool only needs `instrument_id`, `test_item`, `result_value`, `result_time` four fields to complete analysis; other fields can be removed during data preprocessing.

### Data Security Recommendations

1. **Anonymize before import**: Before importing CSV exported from LIS into this tool, first use Excel/Python script to remove patient privacy fields
2. **Run on dedicated equipment**: It is recommended to run on a dedicated analysis workstation rather than a machine directly connected to the LIS production database
3. **Protect result files**: Analysis result files (containing instrument warning information) are also considered sensitive data and should be properly kept
4. **Regular cleanup**: It is recommended to clean up temporary files and cached data after analysis

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
