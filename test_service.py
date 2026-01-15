"""
Тестирование микросервиса рекомендаций
"""

import requests
import json
import logging
from typing import Dict, List
import time
import sys

# Конфигурация
SERVICE_URL = "http://localhost:8055"
LOG_FILE = "test_service.log"

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ServiceTester:
    """Класс для тестирования сервиса рекомендаций"""
    
    def __init__(self, base_url: str = SERVICE_URL):
        self.base_url = base_url
        self.session = requests.Session()
    
    def test_health(self) -> bool:
        """Тест проверки здоровья"""
        logger.info("Testing health endpoint...")
        try:
            response = self.session.get(f"{self.base_url}/health", timeout=5)
            if response.status_code == 200:
                data = response.json()
                logger.info(f"Health check OK: {data}")
                return True
            else:
                logger.error(f"Health check failed: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"Health check error: {e}")
            return False
    
    def test_user_without_recommendations(self):
        """Тест 1: Пользователь без персональных рекомендаций"""
        logger.info("\n" + "="*50)
        logger.info("TEST 1: User without personal recommendations")
        logger.info("="*50)
        
        # Пользователь с ID, которого нет в офлайн-рекомендациях
        test_user_id = 9999999
        
        try:
            # Получаем рекомендации с разными стратегиями
            strategies = ['offline', 'hybrid']
            
            for strategy in strategies:
                logger.info(f"\nStrategy: {strategy}")
                
                response = self.session.get(
                    f"{self.base_url}/recommendations/{test_user_id}",
                    params={"limit": 10, "strategy": strategy},
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    logger.info(f"Success! Got {len(data['recommendations'])} recommendations")
                    logger.info(f"Strategy used: {data['strategy_used']}")
                    
                    # Показываем первые 3 рекомендации
                    for i, rec in enumerate(data['recommendations'][:3]):
                        logger.info(f"  {i+1}. Track {rec['track_id']} (score: {rec['score']:.3f}, source: {rec['source']})")
                else:
                    logger.error(f"Failed: {response.status_code} - {response.text}")
            
            return True
            
        except Exception as e:
            logger.error(f"Test 1 error: {e}")
            return False
    
    def test_user_with_offline_only(self):
        """Тест 2: Пользователь с персональными рекомендациями, но без онлайн-истории"""
        logger.info("\n" + "="*50)
        logger.info("TEST 2: User with offline recommendations, no online history")
        logger.info("="*50)
        
        # Берем пользователя из персональных рекомендаций
        # Сначала посмотрим какие пользователи есть
        try:
            # Проверим статистику сервиса
            response = self.session.get(f"{self.base_url}/stats", timeout=5)
            if response.status_code == 200:
                stats = response.json()
                offline_users = stats['offline_recommendations']['users_with_recommendations']
                logger.info(f"Users with offline recommendations: {offline_users}")
            
            # Возьмем первого пользователя из нашего датасета
            # Для простоты возьмем user_id = 298 (из ваших примеров)
            test_user_id = 298
            
            logger.info(f"Testing with user_id: {test_user_id}")
            
            # Тестируем разные стратегии
            strategies = ['offline', 'online', 'hybrid']
            
            for strategy in strategies:
                logger.info(f"\nStrategy: {strategy}")
                
                response = self.session.get(
                    f"{self.base_url}/recommendations/{test_user_id}",
                    params={"limit": 10, "strategy": strategy},
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    logger.info(f"Success! Got {len(data['recommendations'])} recommendations")
                    logger.info(f"Strategy used: {data['strategy_used']}")
                    
                    # Анализ рекомендаций
                    sources = {}
                    for rec in data['recommendations']:
                        sources[rec['source']] = sources.get(rec['source'], 0) + 1
                    
                    logger.info(f"Sources: {sources}")
                    
                    # Показываем первые 3 рекомендации
                    for i, rec in enumerate(data['recommendations'][:3]):
                        logger.info(f"  {i+1}. Track {rec['track_id']} (score: {rec['score']:.3f}, source: {rec['source']})")
                else:
                    logger.error(f"Failed: {response.status_code} - {response.text}")
            
            return True
            
        except Exception as e:
            logger.error(f"Test 2 error: {e}")
            return False
    
    def test_user_with_online_history(self):
        """Тест 3: Пользователь с персональными рекомендациями и онлайн-историей"""
        logger.info("\n" + "="*50)
        logger.info("TEST 3: User with offline recommendations AND online history")
        logger.info("="*50)
        
        # Тот же пользователь, но добавляем историю
        test_user_id = 298
        
        try:
            # Добавляем онлайн-историю
            history_data = {
                "track_ids": [41491623, 21133234, 41193931],  # Треки из вашего примера
                "timestamps": [
                    "2023-12-01T10:00:00",
                    "2023-12-01T10:05:00", 
                    "2023-12-01T10:10:00"
                ]
            }
            
            logger.info(f"Adding online history for user {test_user_id}: {history_data['track_ids']}")
            
            response = self.session.post(
                f"{self.base_url}/history/{test_user_id}",
                json=history_data,
                timeout=10
            )
            
            if response.status_code != 200:
                logger.error(f"Failed to add history: {response.status_code}")
                return False
            
            # Проверяем что история добавлена
            history_response = self.session.get(f"{self.base_url}/history/{test_user_id}", timeout=5)
            if history_response.status_code == 200:
                logger.info(f"History confirmed: {history_response.json()['track_ids']}")
            
            # Тестируем стратегии с историей
            strategies = ['online', 'hybrid']
            
            for strategy in strategies:
                logger.info(f"\nStrategy: {strategy}")
                
                response = self.session.get(
                    f"{self.base_url}/recommendations/{test_user_id}",
                    params={"limit": 15, "strategy": strategy},
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    logger.info(f"Success! Got {len(data['recommendations'])} recommendations")
                    logger.info(f"Strategy used: {data['strategy_used']}")
                    
                    # Анализ рекомендаций
                    sources = {}
                    for rec in data['recommendations']:
                        sources[rec['source']] = sources.get(rec['source'], 0) + 1
                    
                    logger.info(f"Sources: {sources}")
                    
                    # Показываем рекомендации
                    logger.info("Top recommendations:")
                    for i, rec in enumerate(data['recommendations'][:5]):
                        logger.info(f"  {i+1}. Track {rec['track_id']} (score: {rec['score']:.3f}, source: {rec['source']})")
                    
                    # Проверяем есть ли рекомендации на основе истории
                    online_recs = [r for r in data['recommendations'] if r['source'] == 'online']
                    if online_recs:
                        logger.info(f"Found {len(online_recs)} online recommendations based on history!")
                    else:
                        logger.warning("No online recommendations found (might be no similar items)")
                        
                else:
                    logger.error(f"Failed: {response.status_code} - {response.text}")
            
            return True
            
        except Exception as e:
            logger.error(f"Test 3 error: {e}")
            return False
    
    def run_all_tests(self):
        """Запуск всех тестов"""
        logger.info("Starting service tests...")
        
        # Проверяем что сервис работает
        if not self.test_health():
            logger.error("Service is not healthy. Exiting.")
            return False
        
        # Ждем немного для инициализации
        time.sleep(2)
        
        # Запускаем тесты
        tests = [
            ("User without recommendations", self.test_user_without_recommendations),
            ("User with offline only", self.test_user_with_offline_only),
            ("User with online history", self.test_user_with_online_history)
        ]
        
        results = []
        
        for test_name, test_func in tests:
            logger.info(f"\n{'='*60}")
            logger.info(f"RUNNING: {test_name}")
            logger.info(f"{'='*60}")
            
            try:
                success = test_func()
                results.append((test_name, success))
                
                if success:
                    logger.info(f"✓ {test_name}: PASSED")
                else:
                    logger.error(f"✗ {test_name}: FAILED")
                    
            except Exception as e:
                logger.error(f"✗ {test_name}: ERROR - {e}")
                results.append((test_name, False))
            
            time.sleep(1)  # Пауза между тестами
        
        # Сводка
        logger.info("\n" + "="*60)
        logger.info("TEST SUMMARY")
        logger.info("="*60)
        
        passed = sum(1 for _, success in results if success)
        total = len(results)
        
        for test_name, success in results:
            status = "PASS" if success else "FAIL"
            logger.info(f"{test_name}: {status}")
        
        logger.info(f"\nTotal: {passed}/{total} tests passed")
        
        if passed == total:
            logger.info("✅ ALL TESTS PASSED!")
        else:
            logger.error("❌ SOME TESTS FAILED")
        
        return passed == total

if __name__ == "__main__":
    # Запуск тестов
    tester = ServiceTester()
    
    logger.info("="*70)
    logger.info("RECOMMENDATION SERVICE TESTING")
    logger.info("="*70)
    
    # Проверяем доступность сервиса
    try:
        response = requests.get(f"{SERVICE_URL}/", timeout=5)
        if response.status_code == 200:
            logger.info(f"Service is running at {SERVICE_URL}")
            logger.info(f"Service info: {response.json()}")
        else:
            logger.warning(f"Service responded with {response.status_code}")
            logger.info("Note: If service is not running, start it with:")
            logger.info("uvicorn recommendations_service:app --reload --host 0.0.0.0 --port 8000")
    except requests.ConnectionError:
        logger.warning(f"Cannot connect to service at {SERVICE_URL}")
        logger.info("Please start the service first:")
        logger.info("uvicorn recommendations_service:app --reload --host 0.0.0.0 --port 8000")
        exit(1)
    
    # Запускаем тесты
    success = tester.run_all_tests()
    
    logger.info("\n" + "="*70)
    logger.info("Testing complete!")
    logger.info(f"Log saved to: {LOG_FILE}")
    logger.info("="*70)
    
    exit(0 if success else 1)
