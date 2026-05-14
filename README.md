# 团购+外卖数据监测系统

基于 Python 的自动化数据监测系统，实现多平台数据抓取、分析与飞书推送。

## 功能

### 评价平台数据抓取（10:00-20:00，每2小时）
- **大众点评**：评论数、评分、内容、门店排名
- **抖音来客**：评论数、用户级别、评分、消费人数
- **高德地图**：评论数、评分、回头率、榜单

### 外卖平台数据抓取（午餐10:30-12:30 / 晚餐17:00-19:00，每30分钟）
- **美团外卖**：订单量、转化率、商圈排名、门店评分
- **饿了么**：订单量、转化率、商圈排名、门店评分
- **京东外卖**：订单量、转化率、商圈排名、门店评分

### 飞书推送
- 通过飞书 Bot Webhook 推送结构化消息卡片
- 支持评价数据和外卖数据分开展示
- 包含变化趋势和异常告警

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置

编辑 `config.yaml`，填入门店信息和飞书 Webhook：

```yaml
store:
  name: "你的门店名"
  id: "门店ID"
  city: "城市"
  district: "区域"

feishu:
  webhook_url: "https://open.feishu.cn/open-apis/bot/v2/hook/你的webhook地址"
```

### 3. 运行

```bash
# 单次运行（测试用）
python main.py --once

# 守护进程模式（定时调度）
python main.py --daemon

# 只运行某个平台
python main.py --platform dianping
```

## 项目结构

```
group-buying-monitor/
├── config.yaml          # 门店配置（店铺名、ID、地区等）
├── requirements.txt     # 依赖
├── main.py              # 主入口
├── scheduler.py         # 定时调度
├── utils.py             # 工具函数（User-Agent轮换、代理管理、日志）
├── scrapers/
│   ├── base.py          # 基础爬虫类（请求重试、频率控制）
│   ├── dianping.py      # 大众点评
│   ├── douyin.py        # 抖音来客
│   ├── gaode.py         # 高德地图（API模式）
│   ├── meituan.py       # 美团外卖
│   ├── eleme.py         # 饿了么
│   └── jd.py            # 京东外卖
├── notifier/
│   └── feishu.py        # 飞书 Webhook 推送
└── data/                # 数据存储目录（自动创建）
```

## 配置说明

### config.yaml 完整配置

```yaml
store:
  name: "门店名称"
  id: "门店ID"
  city: "北京"
  district: "朝阳区"
  address: "详细地址"
  coordinates:
    lat: 39.9042
    lng: 116.4074

feishu:
  webhook_url: "飞书机器人 Webhook 地址"
  enable: true

platforms:
  dianping:
    enabled: true
    shop_id: "大众点评门店ID"
    city_id: "城市ID"
  douyin:
    enabled: true
    shop_id: "抖音来客门店ID"
  gaode:
    enabled: true
    api_key: "高德地图API Key"
    poi_id: "POI ID"
  meituan:
    enabled: true
    wm_poi_id: "美团外卖门店ID"
  eleme:
    enabled: true
    shop_id: "饿了么门店ID"
  jd:
    enabled: true
    shop_id: "京东外卖门店ID"

http:
  timeout: 30
  retry_times: 3
  retry_delay: 5
  headers:
    Accept-Language: "zh-CN,zh;q=0.9"
    Accept: "text/html,application/xhtml+xml"

schedule:
  review_interval: 7200   # 评价平台更新间隔（秒）
  delivery_interval: 1800  # 外卖平台更新间隔（秒）

proxy:
  enable: false
  pool: []
```

## 注意事项

1. **反爬策略**：大众点评和美团反爬严格，系统已内置 User-Agent 轮换和请求频率控制。如遇封禁，可配置代理池。

2. **高德地图 API**：需要申请 API Key（免费额度足够日常使用），前往 https://lbs.amap.com 申请。

3. **飞书 Webhook**：在飞书群聊中添加自定义机器人，获取 Webhook 地址。

4. **数据准确性**：系统会对抓取数据进行校验，异常数据会标记并告警。

5. **合规使用**：请确保数据抓取行为符合各平台的使用条款和相关法律法规。

## 部署

### Docker 部署（推荐）

```bash
# 构建镜像
docker build -t group-buying-monitor .

# 运行
docker run -d --name monitor \
  -v $(pwd)/config.yaml:/app/config.yaml \
  -v $(pwd)/data:/app/data \
  group-buying-monitor
```

### Systemd 部署

```bash
# 创建服务文件
sudo cp deploy/monitor.service /etc/systemd/system/
sudo systemctl enable monitor
sudo systemctl start monitor
```

### Cron 部署（简单模式）

```bash
# 每2小时运行评价平台抓取
0 */2 10-19 * * cd /path/to/app && python main.py --platform dianping --platform douyin --platform gaode

# 每30分钟运行外卖平台抓取（午餐时段）
*/30 10-12 * * * cd /path/to/app && python main.py --platform meituan --platform eleme --platform jd

# 每30分钟运行外卖平台抓取（晚餐时段）
*/30 17-18 * * * cd /path/to/app && python main.py --platform meituan --platform eleme --platform jd
```

## License

MIT
