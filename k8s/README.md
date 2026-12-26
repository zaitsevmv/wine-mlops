# Развёртывание Wine Quality в Kubernetes

Два сервиса типа `ClusterIP` доступны через `port-forward`. [Форма прогноза](http://127.0.0.1:8011/) работает на порту 8011. Grafana на порту 3000 показывает [работу API](http://127.0.0.1:3000/d/wine-api/wine) и [качество модели](http://127.0.0.1:3000/d/wine-model/wine). Отдельный экземпляр на порту 8010 имеет собственный журнал и в Grafana этого кластера не попадает.

```text
localhost:8011 → wine-quality → API → SQLite на томе 1 ГиБ
                                 ↑ GET /prometheus
localhost:3000 → Grafana → Prometheus на томе 1 ГиБ
```

## Уже настроенный WineLab на Windows

В WSL WineLab установлены K3s и три локальных образа. Команды выполняются в PowerShell из корня проекта. Если сервисы уже отвечают, для проверки достаточно `.\tools\winelab.ps1 status`.

```powershell
.\tools\winelab.ps1 start
.\tools\winelab.ps1 forward
```

Во втором терминале выполните `.\tools\winelab.ps1 grafana`. Оба перенаправления занимают терминалы до Ctrl+C. После замены пода заново запустите соответствующую команду. После перезагрузки Windows начните со `start`.

Команда `wsl -d WineLab --exec /usr/local/bin/k3s kubectl -n wine-mlops logs deployment/wine-quality` показывает логи контейнера. Журнал запросов и оценок записывается в `/opt/wine-k8s/events/events.sqlite` внутри WineLab. Конфигурация доступа к кластеру хранится только в WSL.

## Новый локальный кластер

Для примера нужны Docker, kubectl и Minikube. Команды выполняются из корня репозитория. Полная модель ДЗ 1 входит в образ. Для запуска API обучение и MLflow не требуются.

```powershell
minikube start -p wine-lab
minikube -p wine-lab image build -t wine-quality:hw1-grafana .
kubectl --context wine-lab apply -k k8s/base
kubectl --context wine-lab -n wine-mlops rollout status deployment/wine-quality --timeout=180s
kubectl --context wine-lab -n wine-mlops rollout status deployment/wine-monitor --timeout=300s
kubectl --context wine-lab -n wine-mlops get pods,svc,pvc
kubectl --context wine-lab -n wine-mlops port-forward service/wine-quality 8011:80
```

Во втором терминале выполните `kubectl --context wine-lab -n wine-mlops port-forward service/grafana 3000:3000`.

## Проверка

В свободном терминале выполните `python -m tools.smoke`. Скрипт проверяет состояние сервиса, прогноз 5,3035 на контрольном образце и появление записи в журнале. Для демонстрации на 218 образцах после восстановления данных запустите `python -m tools.demo --url http://127.0.0.1:8011`. Последний запрос специально содержит ошибку. Через 5–10 секунд проверьте оба дашборда.

## Устройство проекта

- [Базовая конфигурация](base) использует стандартный для кластера StorageClass. Локальный образ `wine-quality:hw1-grafana` должен быть доступен узлу до запуска. Для нескольких узлов разместите его в доступном им реестре и укажите полный адрес в Deployment.
- [Мониторинг](../monitoring) развёрнут отдельно. Grafana и Prometheus разделяют сеть одного пода. Адрес API берётся из переменных Kubernetes, поэтому CoreDNS не требуется. При пересоздании Service с другим IP перезапустите Deployment `wine-monitor`.
- История Prometheus лежит в собственном PVC. Для WineLab на узле нужен каталог `/opt/wine-k8s/prometheus` с правами на запись у UID 65534. После изменений JSON и YAML выполните `kubectl apply -k` с нужным вариантом конфигурации. Kustomize обновит ConfigMap и перезапустит мониторинг.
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
