"""
FastAPI микросервис для выдачи рекомендаций
Этап 4: Сервис рекомендаций
"""

import json
import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from collections import defaultdict

import pandas as pd
import numpy as np
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
import boto3
from botocore.exceptions import ClientError
import os

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Конфигурация
S3_BUCKET = "s3-student-mle-20250805-dfa620000d-freetrack"
S3_PREFIX = "recsys/"
LOCAL_DATA_DIR = "recsys"

# Инициализация приложения
app = FastAPI(
    title="RecSys Recommendation Service",
    description="Микросервис для выдачи персонализированных рекомендаций",
    version="1.0.0"
)

# Модели Pydantic
class Recommendation(BaseModel):
    track_id: int
    score: float
    source: str  # 'offline', 'online', 'hybrid'

class RecommendationResponse(BaseModel):
    user_id: int
    recommendations: List[Recommendation]
    timestamp: str
    strategy_used: str

class UserHistory(BaseModel):
    track_ids: List[int]
    timestamps: Optional[List[str]] = None

# Глобальные переменные для кэширования данных
offline_recommendations = {}
similar_items = {}
top_popular = []
user_history_cache = defaultdict(list)  # Кэш онлайн-истории
user_history_db = {}  # Имитация базы данных истории

class RecommendationService:
    """Сервис рекомендаций с поддержкой онлайн/офлайн стратегий"""
    
    def __init__(self):
        self.s3_client = None
        self._initialize_s3()
        self.load_offline_data()
        logger.info("RecommendationService initialized")
    
    def _initialize_s3(self):
        """Инициализация S3 клиента"""
        try:
            self.s3_client = boto3.client(
                's3',
                endpoint_url='https://storage.yandexcloud.net',
                aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
                aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
                region_name='ru-central1'
            )
            logger.info("S3 client initialized")
        except Exception as e:
            logger.warning(f"Could not initialize S3 client: {e}")
            self.s3_client = None
    
    def load_offline_data(self):
        """Загрузка офлайн-рекомендаций из S3 или локальных файлов"""
        try:
            # Загружаем топ популярных
            self.load_top_popular()
            
            # Загружаем персональные рекомендации
            self.load_personal_recommendations()
            
            # Загружаем похожие треки
            self.load_similar_items()
            
            logger.info("Offline data loaded successfully")
        except Exception as e:
            logger.error(f"Error loading offline data: {e}")
    
    def load_top_popular(self):
        """Загрузка топ популярных треков"""
        global top_popular
        
        try:
            # Локальная загрузка
            df = pd.read_parquet(f"{LOCAL_DATA_DIR}/recommendations/top_popular.parquet")
            
            top_popular = df['track_id'].head(100).tolist()
            logger.info(f"Loaded {len(top_popular)} top popular tracks")
            
        except Exception as e:
            logger.error(f"Error loading top popular: {e}")
            # Резервный список
            top_popular = list(range(1, 101))
    
    def load_personal_recommendations(self):
        """Загрузка персональных рекомендаций"""
        global offline_recommendations
        
        try:
            df = pd.read_parquet(f"{LOCAL_DATA_DIR}/recommendations/personal_als.parquet")
            
            # Группируем по пользователям
            for user_id, group in df.groupby('user_id'):
                recommendations = group.sort_values('score', ascending=False)
                offline_recommendations[user_id] = {
                    'tracks': recommendations['track_id'].tolist()[:50],
                    'scores': recommendations['score'].tolist()[:50]
                }
            
            logger.info(f"Loaded personal recommendations for {len(offline_recommendations)} users")
            
        except Exception as e:
            logger.error(f"Error loading personal recommendations: {e}")
    
    def load_similar_items(self):
        """Загрузка похожих треков (i2i)"""
        global similar_items
        
        try:
            df = pd.read_parquet(f"{LOCAL_DATA_DIR}/recommendations/similar_jaccard.parquet")
            
            # Создаем словарь похожих треков
            for _, row in df.iterrows():
                track_id = row['track_id']
                similar_track = row['similar_track_id']
                similarity = 1.0  # фиксированное значение для упрощения
                
                if track_id not in similar_items:
                    similar_items[track_id] = []
                
                similar_items[track_id].append((similar_track, similarity))
            
            logger.info(f"Loaded similar items for {len(similar_items)} tracks")
            
        except Exception as e:
            logger.error(f"Error loading similar items: {e}")
    
    def get_offline_recommendations(self, user_id: int, limit: int = 20) -> List[Recommendation]:
        """Получение офлайн-рекомендаций для пользователя"""
        recommendations = []
        
        # 1. Персональные рекомендации (если есть)
        if user_id in offline_recommendations:
            user_recs = offline_recommendations[user_id]
            for track_id, score in zip(user_recs['tracks'][:limit], user_recs['scores'][:limit]):
                recommendations.append(
                    Recommendation(track_id=track_id, score=float(score), source='offline')
                )
        
        # 2. Если нет персональных рекомендаций - добавляем топ популярных
        if not recommendations:
            for i, track_id in enumerate(top_popular[:limit]):
                recommendations.append(
                    Recommendation(track_id=track_id, score=1.0 - (i * 0.01), source='offline')
                )
        
        return recommendations
    
    def get_online_recommendations(self, user_id: int, history: List[int], limit: int = 10) -> List[Recommendation]:
        """Получение онлайн-рекомендаций на основе истории пользователя"""
        recommendations = []
        
        if not history:
            return recommendations
        
        # Собираем похожие треки для истории прослушивания
        similar_tracks = {}
        
        for track_id in history[-5:]:  # Берем последние 5 треков
            if track_id in similar_items:
                for similar_track, similarity in similar_items[track_id]:
                    if similar_track not in similar_tracks:
                        similar_tracks[similar_track] = similarity
                    else:
                        similar_tracks[similar_track] = max(similar_tracks[similar_track], similarity)
        
        # Преобразуем в рекомендации
        for track_id, score in sorted(similar_tracks.items(), key=lambda x: x[1], reverse=True)[:limit]:
            recommendations.append(
                Recommendation(track_id=track_id, score=float(score), source='online')
            )
        
        return recommendations
    
    def hybrid_recommendations(
        self, 
        user_id: int, 
        online_history: List[int], 
        limit: int = 20
    ) -> List[Recommendation]:
        """
        Гибридные рекомендации: смешивание онлайн и офлайн
        
        Стратегия:
        1. 70% слотов: офлайн-рекомендации (персональные или топ популярных)
        2. 30% слотов: онлайн-рекомендации (похожие на историю)
        3. Убираем дубликаты
        4. Ранжируем по score
        """
        offline_limit = int(limit * 0.7)
        online_limit = int(limit * 0.3)
        
        # Получаем оба типа рекомендаций
        offline_recs = self.get_offline_recommendations(user_id, offline_limit + 5)
        online_recs = self.get_online_recommendations(user_id, online_history, online_limit + 5)
        
        # Смешиваем
        all_recs = []
        track_ids_seen = set()
        
        # Сначала добавляем онлайн-рекомендации (более релевантные сейчас)
        for rec in online_recs:
            if rec.track_id not in track_ids_seen:
                all_recs.append(rec)
                track_ids_seen.add(rec.track_id)
        
        # Затем добавляем офлайн-рекомендации
        for rec in offline_recs:
            if rec.track_id not in track_ids_seen and len(all_recs) < limit:
                all_recs.append(rec)
                track_ids_seen.add(rec.track_id)
        
        # Если все еще мало рекомендаций, добавляем топ популярных
        if len(all_recs) < limit:
            for track_id in top_popular:
                if track_id not in track_ids_seen and len(all_recs) < limit:
                    all_recs.append(
                        Recommendation(track_id=track_id, score=0.5, source='hybrid')
                    )
                    track_ids_seen.add(track_id)
        
        return all_recs[:limit]

# Инициализация сервиса
service = RecommendationService()

# API endpoints
@app.get("/")
async def root():
    """Корневой endpoint"""
    return {
        "service": "RecSys Recommendation Service",
        "version": "1.0.0",
        "status": "running",
        "endpoints": [
            "/recommendations/{user_id}",
            "/health",
            "/stats"
        ]
    }

@app.get("/health")
async def health_check():
    """Проверка здоровья сервиса"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "offline_users": len(offline_recommendations),
        "similar_items": len(similar_items),
        "top_popular": len(top_popular)
    }

@app.get("/stats")
async def get_stats():
    """Статистика сервиса"""
    return {
        "offline_recommendations": {
            "users_with_recommendations": len(offline_recommendations),
            "total_recommendations": sum(len(v['tracks']) for v in offline_recommendations.values())
        },
        "similar_items": {
            "tracks_with_similar": len(similar_items),
            "total_similar_pairs": sum(len(v) for v in similar_items.values())
        },
        "top_popular": {
            "tracks": len(top_popular)
        },
        "user_history_cache": {
            "users_in_cache": len(user_history_cache)
        }
    }

@app.post("/history/{user_id}")
async def update_user_history(user_id: int, history: UserHistory):
    """
    Обновление истории прослушиваний пользователя
    """
    user_history_db[user_id] = {
        'track_ids': history.track_ids,
        'timestamps': history.timestamps or [datetime.now().isoformat()] * len(history.track_ids),
        'updated_at': datetime.now().isoformat()
    }
    
    # Также обновляем кэш
    user_history_cache[user_id] = history.track_ids
    
    logger.info(f"Updated history for user {user_id}: {len(history.track_ids)} tracks")
    
    return {
        "user_id": user_id,
        "updated": True,
        "tracks_added": len(history.track_ids),
        "timestamp": datetime.now().isoformat()
    }

@app.get("/history/{user_id}")
async def get_user_history(user_id: int):
    """Получение истории пользователя"""
    if user_id in user_history_db:
        return user_history_db[user_id]
    elif user_id in user_history_cache:
        return {
            "track_ids": user_history_cache[user_id],
            "timestamps": [datetime.now().isoformat()] * len(user_history_cache[user_id])
        }
    else:
        return {"track_ids": [], "timestamps": []}

@app.get("/recommendations/{user_id}", response_model=RecommendationResponse)
async def get_recommendations(
    user_id: int,
    limit: int = Query(20, ge=1, le=100, description="Количество рекомендаций"),
    strategy: str = Query("hybrid", description="Стратегия: offline, online, или hybrid")
):
    """
    Получение рекомендаций для пользователя
    """
    logger.info(f"Getting recommendations for user {user_id}, strategy: {strategy}")
    
    try:
        # Получаем историю пользователя (онлайн)
        online_history = user_history_cache.get(user_id, [])
        
        # Выбираем стратегию
        if strategy == "offline":
            recommendations = service.get_offline_recommendations(user_id, limit)
            strategy_used = "offline_only"
        
        elif strategy == "online":
            recommendations = service.get_online_recommendations(user_id, online_history, limit)
            strategy_used = "online_only"
            
            # Если нет онлайн-рекомендаций, возвращаем офлайн
            if not recommendations:
                recommendations = service.get_offline_recommendations(user_id, limit)
                strategy_used = "online_fallback_to_offline"
        
        else:  # hybrid (по умолчанию)
            recommendations = service.hybrid_recommendations(user_id, online_history, limit)
            strategy_used = "hybrid"
        
        # Если все еще нет рекомендаций, возвращаем топ популярных
        if not recommendations:
            recommendations = [
                Recommendation(track_id=track_id, score=1.0 - (i * 0.01), source='fallback')
                for i, track_id in enumerate(top_popular[:limit])
            ]
            strategy_used = "fallback_top_popular"
        
        return RecommendationResponse(
            user_id=user_id,
            recommendations=recommendations,
            timestamp=datetime.now().isoformat(),
            strategy_used=strategy_used
        )
        
    except Exception as e:
        logger.error(f"Error getting recommendations for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
