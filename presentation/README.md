# Материалы защиты

Защита проекта 18.12.2026, на команду 10 минут. Структура выступления взята из этапа 5 в задании.

| Файл | Что внутри |
|---|---|
| `defense_slides.pptx` | 14 слайдов на выступление и 8 запасных (A-H) для вопросов. В заметках каждого слайда лежит текст речи |
| `defense_speech.md` | Текст выступления на трех спикеров с отметками времени и шпаргалка ответов на вопросы |
| `defense_slides_fallback.pptx` | Та же презентация без шаблона, на Arial |
| `defense_slides.pdf` | Та же презентация в PDF, открывается в браузере прямо на GitHub |
| `calc_slides.py` | Расчет чисел для слайдов: EDA, модели команды, SHAP, ошибки, цена ошибки, повторы машин |
| `slides_metrics.json` | Результат расчета |
| `fonts/` | Шрифт Inter и его лицензия (SIL OFL 1.1) |

Основной сценарий проекта в одном ноутбуке: [`notebooks/04_final_model.ipynb`](../notebooks/04_final_model.ipynb).

## Презентация

Слайды собраны на шаблоне ЦУ, шрифт Inter. Без него PowerPoint подставит другой шрифт, и переносы уедут.
Установите Inter из папки `fonts/` или откройте `defense_slides_fallback.pptx`.

Порядок слайдов: 1 титул, 2 задача, 3 данные и признаки, 4 EDA, 5 метрика и baseline, 6 аномалии, 7 признаки,
8 модели, 9 итоговая модель, 10 интерпретация, 11 ошибки, 12 ограничения, 13 вклад участников и что дальше,
14 вопросы.

Запасные слайды: A метрики всех моделей, B Random Forest по seed, C аномалии, D информационный отбор,
E повторы машин, F SHAP по всем признакам, G метрики по порогам, H ошибки по разрезам.

## Ноутбук

Из корня проекта:

```bash
bash scripts/setup.sh
.venv/bin/jupyter lab
```

Откройте `notebooks/04_final_model.ipynb` и выберите ядро `Python (Vehicle Maintenance Prediction)`.
Полный прогон занимает одну-две минуты.

Ноутбук самодостаточный и запускается в Colab без репозитория:
[открыть в Colab](https://colab.research.google.com/github/krivonosovti/vehicle-maintenance-prediction/blob/master/notebooks/04_final_model.ipynb).

Ноутбук читает `revised_logistics_dataset_V2.csv` из `data/raw/`. Если файла нет, он скачает его с Kaggle
по публичной ссылке, токен не нужен.

## Числа для слайдов

Из корня проекта:

```bash
.venv/bin/python presentation/calc_slides.py . data/raw/revised_logistics_dataset_V2.csv presentation/slides_metrics.json
```

Расчет занимает 3-5 минут: обучает модели команды, считает SHAP, bootstrap и кросс-валидацию двумя способами.
Числа в `slides_metrics.json` получены на версиях из `requirements.txt`, на других версиях метрики могут отличаться в третьем знаке.
