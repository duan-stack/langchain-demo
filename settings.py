from dataclasses import dataclass, field
import os
from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parent
SPRING_YAML = ROOT.parent / 'spring-ai-demo/src/main/resources/application.yml'
DEEPSEEK = 'https://api.deepseek.com'


@dataclass(frozen=True)
class Settings:
    model: str
    base_url: str
    api_key: str = field(repr=False)


def load_settings(path: Path = SPRING_YAML) -> Settings:
    """只解析兄弟项目使用的 ${变量:默认值}，不执行任意配置表达式。"""
    config = {}
    if path.is_file():
        try:
            config = yaml.safe_load(path.read_text(encoding='utf-8-sig'))['spring']['ai']['openai']
        except (OSError, UnicodeError, yaml.YAMLError, KeyError, TypeError):
            # YAML 解析错误中可能含有配置行，不能打印原始异常。
            raise RuntimeError('无法解析 Spring AI 的 application.yml，请检查配置。') from None

    def value(name, raw, default):
        if name in os.environ:
            return os.environ[name].strip()
        text = str(raw or '').strip()
        match = re.fullmatch(r'\$\{' + name + r':(.*)\}', text)
        if match:
            return match[1].strip()
        return text if text and '${' not in text else default

    model = value('AI_MODEL', config.get('chat', {}).get('model'), 'deepseek-flash')
    url = value('AI_BASE_URL', config.get('base-url'), DEEPSEEK).rstrip('/')
    key = value('AI_API_KEY', config.get('api-key'), '')
    # 避免因单独覆盖地址而把 Java 项目的密钥转发给第三方。
    if 'AI_API_KEY' not in os.environ and url not in {DEEPSEEK, DEEPSEEK + '/v1'}:
        key = ''
    return Settings(model, url, '' if key == 'not-configured' else key)
