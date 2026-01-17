# config.py
"""
Конфигурация сервиса рекомендаций
"""

# S3 конфигурация
S3_BUCKET = "s3-student-mle-20250805-dfa620000d-freetrack"
S3_PREFIX = "recsys/"
LOCAL_DATA_DIR = "recsys"

# Пути к файлам данных
TOP_POPULAR_PATH = f"{LOCAL_DATA_DIR}/recommendations/top_popular.parquet"
PERSONAL_RECS_PATH = f"{LOCAL_DATA_DIR}/recommendations/personal_als.parquet"
SIMILAR_ITEMS_PATH = f"{LOCAL_DATA_DIR}/recommendations/similar_jaccard.parquet"

# Настройки сервиса
DEFAULT_PORT = 8055
DEFAULT_HOST = "0.0.0.0"
