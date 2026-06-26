# Промпт за разработка: Сървърна част на системата за разпознаване и проследяване на автомобили

## Контекст

Разработи backend сървър на **Python (FastAPI)**, който е сървърната част от система за разпознаване и проследяване на превозни средства. Сървърът приема кадри и метаданни от Android клиентско приложение (виж API контракт по-долу), извършва по-прецизна ML обработка (детекция, тракинг, ANPR), и съхранява резултатите в база данни.

Клиентското Android приложение вече е разработено отделно и изпраща данни според дефиниран контракт — сървърът трябва да съответства точно на него.

## Функционални изисквания

### 1. Приемане на данни от клиента
- REST endpoint, който приема `multipart/form-data` заявка с:
  - `frames[]`: 3-5 JPEG кадъра
  - `metadata`: JSON обект (tracker_id, timestamp, device GPS координати, скорост и посока на устройството)
- Валидация на входните данни (брой кадри, формат, наличие на задължителни полета)
- Връщане на бърз отговор към клиента (приемане на заявката), докато по-тежката обработка се случва асинхронно

### 2. Прецизна детекция и идентификация на превозното средство
- По-голям/прецизен detection модел (**YOLOv8m** или по-висок), който повторно валидира и локализира превозното средство в получените кадри
- (По избор/при наличен ресурс) Класификация на марка/модел чрез fine-tuned CNN (ResNet50/EfficientNet)

### 3. ANPR — разпознаване на регистрационен номер
- Стъпка 1: Локализация на регистрационната табела в кадъра (YOLOv8, fine-tuned за клас "license plate")
- Стъпка 2: OCR на символите от табелата (**PaddleOCR**, по възможност fine-tuned/адаптиран за формата на български регистрационни табели)
- Постпроцесинг: нормализация на разпознатия текст (премахване на шум, валидация срещу познат формат на табели)
- Confidence score за резултата от OCR

### 4. Тракинг между кадрите
- Използване на наличните 3-5 кадъра за асоцииране на детекциите между кадрите (**ByteTrack** или сходен лек tracking алгоритъм)
- От поредицата bounding box позиции + GPS на устройството + времеви маркери, изчисли приблизителна посока и скорост на засечения автомобил (относителна геометрия спрямо позицията/посоката на устройството)

### 5. Съхранение на резултатите — база данни
- **PostgreSQL** база данни със следните основни таблици (ориентировъчна схема, можеш да предложиш подобрения):

```sql
detections
- id (PK)
- tracker_id (от клиента)
- received_at (timestamp)
- device_lat, device_lon
- device_speed_kmh, device_bearing_deg
- vehicle_speed_kmh, vehicle_bearing_deg  -- изчислени от сървъра
- status (processed / pending / failed)

vehicle_plates
- id (PK)
- detection_id (FK -> detections)
- plate_text
- ocr_confidence
- plate_bbox (JSON или отделни колони)

detection_frames
- id (PK)
- detection_id (FK -> detections)
- frame_path / frame_blob
- frame_order
```

- Използвай **SQLAlchemy** (ORM) + **Alembic** (миграции) за работа с базата данни
- Endpoint(s) за справка/четене на резултати (например `GET /api/v1/detections/{id}`, `GET /api/v1/detections?from=&to=`)

### 6. Асинхронна обработка
- Тежката ML обработка (детекция, ANPR, тракинг) да се изпълнява извън основния request-response цикъл — чрез **Celery + Redis** (task queue) или **FastAPI BackgroundTasks**, ако обемът на заявките е малък (за дипломна работа BackgroundTasks е достатъчно и по-просто за деплой)
- Клиентът получава веднага `detection_id` и `status: pending`, резултатът се обновява в базата, когато обработката завърши

## Технически стек

| Компонент | Технология |
|---|---|
| Език / framework | Python 3.11+, FastAPI |
| ML inference | PyTorch / ONNX Runtime |
| Detection модел | YOLOv8m (Ultralytics) |
| ANPR OCR | PaddleOCR |
| Tracking | ByteTrack |
| База данни | PostgreSQL |
| ORM / migrations | SQLAlchemy + Alembic |
| Асинхронни задачи | FastAPI BackgroundTasks (или Celery + Redis при нужда от мащаб) |
| Сървър за деплой | Uvicorn / Gunicorn |

## API контракт (трябва да съответства точно на клиента)

```
POST /api/v1/detections
Content-Type: multipart/form-data

Request parts:
- frames[]: JPEG файлове (3-5 бр.)
- metadata: JSON
  {
    "tracker_id": "string",
    "timestamp": "ISO 8601",
    "device_lat": float,
    "device_lon": float,
    "device_speed_kmh": float,
    "device_bearing_deg": float
  }

Response (веднага):
{
  "status": "received",
  "detection_id": "string"
}
```

```
GET /api/v1/detections/{detection_id}

Response:
{
  "detection_id": "string",
  "status": "processed" | "pending" | "failed",
  "tracker_id": "string",
  "received_at": "ISO 8601",
  "device": {
    "lat": float, "lon": float,
    "speed_kmh": float, "bearing_deg": float
  },
  "vehicle": {
    "speed_kmh": float, "bearing_deg": float
  },
  "plate": {
    "text": "string",
    "confidence": float
  }
}
```

## Очакван изход от теб (AI асистента)

1. Структура на проекта (директории, основни модули)
2. FastAPI приложение с дефинираните endpoints
3. SQLAlchemy модели + Alembic миграция за схемата по-горе
4. Модул за зареждане и inference на YOLOv8 модела (детекция на превозни средства и табели)
5. ANPR модул (интеграция с PaddleOCR + постпроцесинг на текста)
6. Tracking модул (ByteTrack или опростена IOU-базирана логика) + изчисление на посока/скорост
7. Background task логика за асинхронна обработка след приемане на заявка
8. requirements.txt и инструкции за локално стартиране (включително Docker Compose с PostgreSQL, ако е удобно)

## Ограничения и бележки

- Не имплементирай мобилния клиент — фокусът е изцяло сървърната част
- ML моделите (.pt/.onnx файлове) ще бъдат предоставени или дообучени отделно — приеми placeholder зареждане от конфигурируем път
- Кодът трябва да е изпълним локално (`uvicorn main:app --reload`) и да следва добри практики (разделение на слоеве: routers / services / models / schemas)
- Коментирай ключовите участъци на български или английски (по твой избор), за да може да се използва директно в дипломна работа