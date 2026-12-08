# F类数据专项审计

| Class | Raw Annotation Count | Mapped Count 44 Records | Metadata Count | Preprocessed Count | Valid Window Count | Development Count | OOF Prediction Count | Evidence Cache Count | Base Model Training Count | Base Validation Count | RL Training Count | RL Validation Count | RL Evaluation Count | Classifier train Count | Classifier val Count | Classifier test Count |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N | 90631 | 90125 | 90125 | 89577 | 89577 | 77290 | 77290 | 77290 | 40885.0 | 10725.0 | 7911.0 | 3674.0 | 3577.0 | 65436 | 11854 | 12287 |
| S | 2781 | 2781 | 2781 | 2761 | 2761 | 2751 | 2751 | 2751 | 2091.0 | 79.0 | 94.0 | 182.0 | 7.0 | 1347 | 1404 | 10 |
| V | 7236 | 7009 | 7009 | 6977 | 6977 | 5816 | 5816 | 5816 | 2891.0 | 510.0 | 929.0 | 217.0 | 17.0 | 4747 | 1069 | 1161 |
| F | 803 | 803 | 803 | 800 | 800 | 429 | 429 | 429 | 49.0 | 11.0 | 0.0 | 3.0 | 2.0 | 411 | 18 | 371 |
| Q | 8043 | 15 | 15 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan | nan | nan | 0 | 0 | 0 |
| Other | 3153 | 2991 | 2991 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan | nan | nan | 0 | 0 | 0 |

{
  "status": "Completed",
  "raw_records": 48,
  "development_beats": 86286,
  "development_patients": 37,
  "development_class_counts": [
    77290,
    2751,
    5816,
    429
  ],
  "F_patients": 14,
  "F_complete_RR": 429,
  "F_complete_predictions": 429,
  "F_lost_in_cache": 0,
  "metadata_sha256": "1e4695468191536bf46ea271a84e04d6e82ec918811bd256e5b5ffba697f6c95",
  "limitations": [
    "Preprocessed Count means target annotations passing boundary/guard checks; no independent per-annotation post-filter stage exists.",
    "Original test metadata counted only; test.npz and test predictions not opened.",
    "Raw Other includes nonbeat annotations; annotation kind is separately retained."
  ]
}

结论：F没有在证据缓存阶段丢失；第一轮RL训练F=0来自固定外层8患者的再次随机分区。V6历史数据的F集中度需要用患者级协议处理。
