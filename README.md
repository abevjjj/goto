# Flask 导航页

这是把原来的静态导航页改成 Flask 版本后的项目。

## 功能

- 访问密码登录
- 登录后默认 30 天内免重复输入
- 导航数据使用 JSON 文件持久化，结构与原始页面一致
- 端口写在配置文件中
- 支持导入、导出、编辑 JSON 配置

## 文件说明

- `config.example.json`：配置模板，包含端口、登录密码和密钥
- `config.json`：本地实际配置文件，不建议提交到 GitHub
- `data/nav_config.json`：导航数据文件

## 初始化

1. 复制 `config.example.json` 为 `config.json`
2. 修改其中的 `login_password`、`secret_key` 和 `port`
3. 安装依赖

```bash
pip install -r requirements.txt
```

## 运行

```bash
python app.py
```

如果你要在生产环境里跑，可以用 Gunicorn：

```bash
gunicorn wsgi:app
```

## 说明

- 访问 `/login` 输入密码后进入主页面
- 退出登录后会清除会话
- 配置数据会自动写入 `data/nav_config.json`
