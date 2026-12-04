"""Installation handoff for capabilities omitted from the minimal edition."""
import os


def setup_prompt(feature, fallback):
    if os.environ.get('STASS_RELEASE_EDITION') != 'minimal':
        return fallback
    version = os.environ['STASS_RELEASE_VERSION']
    return (
        f'{feature}需要补装。在 Codex、Claude Code 或 WorkBody 中打开 Skillto.ai Studio 项目目录，运行：'
        f'从官方仓库 https://github.com/skilltoAI/skillto-ai-studio 获取 v{version} 源码，'
        f'按 apps/stass/README.md 构建并安装 Windows x64 完整版，为当前工作台启用{feature}。'
        '等后台任务完成并停止工作台，保留现有实例与数据，安装后验证该功能。'
    )
