# Развёртывание Wine Quality в Kubernetes

Сервис доступен внутри кластера через `Service` типа `ClusterIP`. Команда `port-forward` открывает дашборд на [127.0.0.1:8011](http://127.0.0.1:8011/). На порт 8010 может одновременно отвечать прежний локальный экземпляр. Журналы двух экземпляров независимы.

```text
Браузер → localhost:8011 → Service:80 → Pod:8010 → CatBoost
                                          ↓
                                  SQLite на томе 1 ГиБ
```

## Уже настроенный WineLab на Windows

В отдельном дистрибутиве WSL WineLab установлены K3s и локальные образы. Команды ниже выполняются в PowerShell из корня проекта. Если [дашборд](http://127.0.0.1:8011/) уже отвечает, достаточно первой команды.

```powershell
.\tools\winelab.ps1 status
.\tools\winelab.ps1 start
.\tools\winelab.ps1 forward
```

После перезагрузки Windows выполните `start`, затем `forward`. Последняя команда занимает терминал до Ctrl+C. Она также нужна после замены пода. Проверка из другого терминала — `python -m tools.smoke`. При остановленном кластере первый вызов `status` может вернуть ошибку подключения.

Команда `wsl -d WineLab --exec /usr/local/bin/k3s kubectl -n wine-mlops logs deployment/wine-quality` показывает логи контейнера. Журнал запросов и оценок записывается в `/opt/wine-k8s/events/events.sqlite` внутри WineLab. Конфигурация доступа к кластеру хранится только в WSL.

## Новый локальный кластер

Для примера нужны Docker, kubectl и Minikube. Команды выполняются из корня репозитория. Полная модель ДЗ 1 входит в образ. Для запуска API обучение и MLflow не требуются.

```powershell
minikube start -p wine-lab
minikube -p wine-lab image build -t wine-quality:hw1 .
kubectl --context wine-lab apply -k k8s/base
kubectl --context wine-lab -n wine-mlops rollout status deployment/wine-quality --timeout=180s
kubectl --context wine-lab -n wine-mlops get pods,svc,pvc
kubectl --context wine-lab -n wine-mlops port-forward service/wine-quality 8011:80
```

В другом терминале выполните `python -m tools.smoke`. Скрипт проверяет состояние сервиса, прогноз 5,3035 на контрольном образце и появление записи в журнале. Для демонстрации на 218 образцах после восстановления данных запустите `python -m tools.demo --url http://127.0.0.1:8011`. Последний запрос специально содержит ошибку.

## Устройство проекта

- [Базовая конфигурация](base) использует стандартный для кластера StorageClass. Локальный образ `wine-quality:hw1` должен быть доступен узлу до запуска. Для нескольких узлов разместите его в доступном им реестре и укажите полный адрес в Deployment.
- [Вариант WineLab](local) рассчитан на один узел с именем `winelab` без динамического выделения дисков. Каталог `/opt/wine-k8s/events` на узле должен быть доступен для записи пользователю и группе 10001. При удалении PVC данные сохраняются на узле благодаря политике `Retain`.
- Одна реплика и стратегия `Recreate` позволяют заменить под без одновременной работы двух версий с SQLite. Во время замены возможен короткий перерыв. Для горизонтального масштабирования потребуется общая внешняя БД.
- `startupProbe` и `livenessProbe` проверяют `/health`. `readinessProbe` обращается к `/metrics`, чтобы проверить и доступ к журналу. У процесса нет прав root, корневая файловая система доступна только для чтения. Установлены лимиты в 0,5 ядра и 192 МиБ памяти.

## Обновление и откат

После [проверки кандидата](../UPDATE.md) подготовьте образ с новой уникальной меткой и файлами проверенной версии в `/app/release`. Загрузите образ в кластер, затем измените образ Deployment. Пример для Minikube с подготовленной версией `wine-quality:v2` приведён ниже.

```powershell
kubectl --context wine-lab -n wine-mlops set image deployment/wine-quality wine=wine-quality:v2
kubectl --context wine-lab -n wine-mlops rollout status deployment/wine-quality
kubectl --context wine-lab -n wine-mlops rollout history deployment/wine-quality
```

После замены пода повторите `port-forward` и проверку `python -m tools.smoke`. Если проверка не прошла, верните предыдущую ревизию через `kubectl --context wine-lab -n wine-mlops rollout undo deployment/wine-quality`. После успешного обновления закрепите новый тег в Git.
