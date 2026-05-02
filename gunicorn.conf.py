import os

bind = '127.0.0.1:8000'
workers = 4
worker_class = 'sync'
worker_connections = 1000
timeout = 30
keepalive = 2

# 日志
errorlog = '/var/log/gunicorn/error.log'
accesslog = '/var/log/gunicorn/access.log'
loglevel = 'info'

# 进程名称
proc_name = 'campus_market'

# 环境变量
raw_env = [
    'DJANGO_SETTINGS_MODULE=campus_market.settings',
]

# 预加载应用
preload_app = True

# 最大请求数，防止内存泄漏
max_requests = 1000
max_requests_jitter = 50

# 用户和组 (生产环境使用)
# user = 'www-data'
# group = 'www-data'
