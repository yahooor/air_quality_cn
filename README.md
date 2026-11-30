# Air Quality CN (在意空气)

Home Assistant 自定义集成，通过 [air-quality.com](https://air-quality.com) 获取全球空气质量数据。

v3.0 起数据获取优先使用站点自身的 JSON 数据接口（读数、按标准计算的等级、花粉、历史趋势、天气、预报一次拿全），接口异常时自动回退到页面解析，稳定性大幅提升。

## 功能

| 功能类别 | 具体内容 |
|--------|----------|
| 🌍 全球覆盖 | 支持全球 195+ 国家、248000+ 监测点的空气质量数据 |
| 📊 AQI 标准 | 中国/美国/澳大利亚/加拿大/英国/欧盟/印度/荷兰标准，**添加后可随时在选项中切换** |
| 🏷️ 等级 | 各污染物与 AQI 等级由站点按所选标准计算返回（不再按中国标准硬编码推导） |
| 🌫️ 污染物 | PM2.5、PM10、O3、NO2、CO、SO2（附各自等级与健康首要污染物） |
| 🌸 花粉 | 桦木/草/桤木/橄榄树/豚草/艾蒿 + 过敏风险指数 |
| 🌡️ 天气 | 温度、体感温度、湿度、风速、风向、紫外线指数、天气状况 |
| 📈 趋势 | 24 小时 AQI 趋势（上升/下降/持平）、均值与峰值 |
| 📅 预报 | 5 天 AQI 预报（附在 AQI 传感器属性中） |
| ☀️ 天气平台 | 标准 HA weather 实体：当前天气 + 48 小时逐时 / 11 天每日预报（温度/高低温/体感/降水概率/风/UV） |
| 🔍 搜索 | 支持中文/英文地点搜索添加 |
| 🔄 更新 | 可配置刷新间隔（最小 5 分钟），支持 `air_quality_cn.refresh` 服务强制刷新 |
| 🚫 防重复 | 同一地点不可重复添加 |
| 🛡️ 双通道 | JSON 接口为主，页面解析自动回退 |
| 💡 无数据说明 | 上游不提供的数据（如部分站点无 CO/SO2、国内站点无花粉）在传感器属性中给出原因说明 |

## 安装

### HACS（推荐）

1. HACS → 集成 → 添加自定义仓库：`https://github.com/yahooor/air_quality_cn`
2. 搜索 "Air Quality CN" 安装
3. 重启 Home Assistant

### 手动安装

1. 下载 [最新版本](https://github.com/yahooor/air_quality_cn/releases/latest)
2. 解压到 `custom_components/` 目录
3. 重启 Home Assistant

## 本地开发

```bash
pip install -r requirements-dev.txt   # 测试与 lint 依赖
pytest -q && ruff check .
```

AI 会话请先读 [AGENTS.md](AGENTS.md)——里面有发版流程、架构要点与红线。

## 配置

设置 → 设备与服务 → 添加集成 → 搜索 "Air Quality CN"

### 添加流程（两步）

1. **搜索地点**：输入城市、地区或监测站名称（支持中文或英文，如"北京"、"朝阳区"、"奥体中心"）
2. **选择 AQI 标准**：选择你要使用的空气质量指数标准（中国用户推荐 AQI 中国标准）

### 选项配置

已添加的集成 → 配置，可随时修改：

- **AQI 标准**：切换后自动重新加载数据，无需删除重加
- **刷新间隔**：默认 30 分钟，最小 5 分钟

### 服务

- `air_quality_cn.refresh`：强制刷新所有地点（跳过天气/预报的 3 小时缓存）。可在自动化中调用，如每天早晨 7 点刷新一次。

### 仪表盘示例

把天气 + AQI 组合在一张卡片（需要 `custom:weather-card` 或用内置天气卡片）：

```yaml
type: vertical-stack
cards:
  - type: weather-forecast
    entity: weather.zai_yi_kong_qi_zhao_yang_qu
  - type: entities
    entities:
      - entity: sensor.zai_yi_kong_qi_zhao_yang_qu_aqi
        name: AQI
      - entity: sensor.zai_yi_kong_qi_zhao_yang_qu_kong_qi_zhi_liang_deng_ji
        name: 等级
      - entity: sensor.zai_yi_kong_qi_zhao_yang_qu_pm2_5
        name: PM2.5
      - entity: sensor.zai_yi_kong_qi_zhao_yang_qu_shou_yao_wu_ran_wu
        name: 首要污染物
```

## 传感器

| 传感器 | 说明 |
|--------|------|
| aqi | 空气质量指数（可配置标准）。属性中附 5 天预报、24h 趋势/均值/峰值、首要污染物 |
| air_quality_level | 空气质量等级（优/良/轻度污染/中度污染等，按所选标准计算） |
| primary_pollutant | 首要污染物 |
| aqi_trend | 24 小时 AQI 趋势（上升/下降/持平） |
| pm25 / pm10 | 颗粒物（μg/m³，附各自等级） |
| o3 / no2 / so2 / co | 气态污染物（μg/m³，附各自等级） |
| pollen | 花粉浓度（原始范围字符串） |
| pollen_max | 花粉范围最大值（数值，用于历史图表） |
| pollen_birch / grass / alder / olive / ragweed / mugwort | 各类花粉浓度（粒/m³） |
| allergy_risk | 过敏风险指数 |
| weather_condition | 天气状况（晴/多云/雨等） |
| temperature / feel_like | 温度 / 体感温度 |
| humidity / wind_speed / wind_direction / wind_degrees / uv_index | 湿度、风速、风向、风向角度、紫外线指数 |
| update_time | 数据更新时间（站点时间为 UTC，HA 自动转换为本机时区显示） |

## 更新日志

### 2026.12.1 (2026-12-01)

- 页面回退失败时保留本轮已获取的天气或读数。本轮只有旧缓存时，仍标记刷新失败。
- 地图接口和页面回退的超时日志会记录请求类型及超时时间。

### 2026.11.24-2 (2026-11-24)

- 有地图 AQI、无站点时间时，从同一站点的页面补取时间；只有该页 AQI 与地图值一致才使用时间。页面有错或值不一致仍保留地图读数，时间保持未知。
- 天气缓存本身不再让全空的上游刷新显示成功；原有有效天气及读数回退路径保留。

### 2026.11.24 (2026-11-24)

- 修复上游 HTTP 错误页被解析为有效数据的问题；仅有时间戳或所有值为空时，标记为刷新失败。仍允许用有效 HTML 值补齐缺失字段。
- 更新时间优先采用历史或回退页面的时间，附近接口只使用同一站点的时间作补充，避免邻站或缓存值覆盖本轮结果。
- 主 CI 加入 Ruff 和回退回归；保留原有传感器、单位和实体 ID。

### 2026.11.3-1 (2026-11-03)

- **修复**：上游不提供的字段此前显示 `unavailable`（语义是「实体坏了」），且 HA 不渲染不可用实体的属性，导致已有的 `note` 说明被吞掉。现统一改为 `unknown`（未知），说明可见
- **改进**：`missing_data_note()` 抽为纯函数，区分三种成因——① 上游该站点不提供（花粉主要由欧洲站点提供；部分站点缺 CO/SO2）② 语义上不存在（AQI≤50 时按标准无首要污染物）③ 本次暂缺（请求失败或未上报）
- **实测依据**：永定新区仅返回 5 项读数（aqi/no2/o3/pm10/pm25），朝阳区 7 项（含 co/so2），两地均无任何花粉类 kind
- **测试**：23 → 30（新增 7 个 `missing_data_note` 用例）

### 2026.10.25-4 (2026-10-25)

- **优化**：AQI 传感器属性新增 `update_age_minutes`（站点数据更新距今分钟数，便于识别数据陈旧）
- **文档**：README 新增仪表盘卡片示例；refresh 服务补全中文翻译

### 2026.10.25 (2026-10-25)

- **新增**：`air_quality_cn.refresh` 服务——立即拉取所有地点最新数据，跳过天气/预报的 3 小时缓存（可用于自动化或排障）
- **新增**：无数据传感器（unknown/unavailable）的属性中给出原因说明，如"该监测点的数据源不提供此污染物"、"花粉数据主要由欧洲监测点提供"

### 2026.10.24-7 (2026-10-24)

- **发布**：weather 预报正式版——实测输出 11 天每日 + 48 小时逐时预报

## 版本号规则

自 2026.10.24 起采用**日期版本（CalVer）**：`YYYY.M.D`，如 `2026.10.24`；同一天多次发版依次为 `2026.10.24-2`、`2026.10.24-3`。此前的 `v3.0.x` 及更早版本为语义化版本（SemVer），历史标签保持不变。

### 2026.10.24-6 (2026-10-24)

- **修复**：weather 预报键名不一致导致预报永远为空（parse_weather_forecast 产出的 hourly/daily 合入 data 时未映射到 wf_hourly/wf_daily）
- **验证**：weather 实体实测输出 11 天每日 + 48 小时逐时预报（高低温/体感/降水概率/风/UV 齐全）

### 2026.10.24-5 (2026-10-24)

- **调试**：weather 实体增加预报条数诊断属性

### 2026.10.24-4 (2026-10-24)

- **修复**：weather 预报为空的问题——nearby 接口（150KB 大响应）在慢链路上偶发超时导致预报缺失；改为 nearby 与读数独立获取、失败显式记录日志并在下次刷新重试
- **修复**：HTML 回退整体覆盖已获取数据的 bug，改为仅补齐缺失的 AQI/污染物字段（天气/预报不再被回退数据冲掉）
- **重构**：coordinator 创建上移至集成级 setup，消除 sensor/weather 平台并发加载时 weather 实体偶发丢失的竞态
- **优化**：AQI 读数缺失但天气/预报可用时不再整体判失败

### 2026.10.24-3 (2026-10-24)

- **新增**：weather 平台——每个地点额外提供一个标准 HA 天气实体（当前天气 + 48 小时逐时预报 + 11 天每日预报，含高低温/体感温度/降水概率/风速风向/UV），数据来自站点 weather_forecast 段
- **优化**：天气状况在 weather 实体中映射为 HA 标准 condition（sunny/partly-cloudy/rainy 等），夜间自动使用 clear-night

### 2026.10.24 (2026-10-24)

- **规则**：版本号从 SemVer 切换为日期版本（见上）
- **加固**：device_class 与单位常量改为按名动态获取（`getattr` + 等值字符串回退）——HA 未来移除任何枚举成员时传感器优雅降级，不再出现整个平台加载失败
- **修复**：HA 2026.10 移除 `SensorDeviceClass.CARBON_MONOXIDE` 导致平台加载失败（v3.0.3 已修，本版为通用加固）

### v3.0.3 (2026-10-24)

- **修复**：`SensorDeviceClass.CARBON_MONOXIDE` 已被 HA 2026.10 移除，CO 传感器不再声明 device_class

### v3.0.2 (2026-10-24)

- **优化**：旧条目坐标解析失败后退避 1 小时；解析成功后持久化进配置条目（一次性 reload 永久生效）；搜索接口超时 10s → 20s

### v3.0.1 (2026-10-24)

- **修复**：兼容 HA 2026.7+ 常量（`UnitOfDensity.MICROGRAMS_PER_CUBIC_METER` / `UV_INDEX`），最低 HA 版本提升至 2026.7.0
- **修复**：迁移函数改为新版 HA 规范（不再向 `async_update_entry` 传 version，返回 True 后由 HA 自动提升版本）
- **修复**：消除事件循环内导入平台模块的阻塞调用警告（`__init__.py` 预导入 sensor 平台）
- **新增**：诊断支持（集成页面 → 下载诊断，导出配置与最新解析结果，便于远程排障）
- **优化**：scan_interval 非法值防御

### v3.0.0 (2026-10-24)

**数据源重构**：优先使用站点 JSON 数据接口，接口异常时自动回退页面解析。

- **新增**：5 天 AQI 预报（AQI 传感器属性）
- **新增**：首要污染物传感器
- **新增**：24 小时 AQI 趋势传感器（上升/下降/持平，附均值/峰值/变化量）
- **新增**：体感温度、天气状况传感器
- **新增**：各污染物等级属性（由站点按所选 AQI 标准计算，非中国标准下的等级不再错误套用中国分级）
- **新增**：选项中可直接切换 AQI 标准，无需删除重加
- **修复**：update_time 时区错误——站点原始时间为 UTC，此前误标为 UTC+8 导致显示偏差 8 小时
- **修复**：解析失败时 update_time 不再回退为"当前时间"，避免掩盖数据过期
- **优化**：花粉数值直接来自结构化数据（含等级），欧洲花粉监测点全覆盖
- **优化**：O3/NO2/SO2/CO/UV 使用标准 device_class，支持长期统计
- **优化**：刷新间隔最小值 1 → 5 分钟
- **工程**：新增单元测试（12 项，真实站点响应快照作回归夹具）、GitHub Actions CI（测试 + hassfest + HACS 校验）、LICENSE 文件

> 升级提示：O3/NO2/SO2/CO/UV 的单位与 device_class 有调整，个别实体的历史统计可能提示单位变更，属预期行为；如有需要删除受影响实体让其重建即可。旧配置条目首次刷新时会自动补全地点坐标，无需重新添加。

### v2.6.3 (2026-05-07)
- **优化**：`curWeatherData` 解析前增加 `null` 检查，避免骨架页时遍历整个页面
- **优化**：`update_time` 正则简化，避免过度匹配
- **修复**：`all_none` 健康警告排除 `update_time`，使警告在所有数据为空时正确触发

### v2.6.2 (2026-05-07)
- **修复**：移除 `hacs.json` 中的 `zip_release` 配置，修复 HACS 安装报错 `NoneType object has no attribute 'endswith'`

### v2.6.1 (2026-05-06)
- **修复**：`hacs.json` 中 `zip_release` 类型错误（字符串→布尔值）

### v2.6.0 (2026-05-06)
- **优化**：移除未使用的 `import asyncio`
- **修复**：`POLLEN_KEYS` 中补充缺失的 `pollen_total`
- **优化**：简化 `update_time` 冗余判断
- **优化**：合并花粉赋值重复逻辑（3处→1处）
- **文档**：README 补充 v2.5.1/v2.5.2/v2.5.3 更新日志
- **配置**：`hacs.json` 添加 `zip_release`

### v2.5.3 (2026-05-05)
- **修复**：HACS 商店图标不显示（`brand/icon.png` 需在仓库根目录）

### v2.5.2 (2026-05-05)
- **修复**：无效/过期 place_id 导致所有传感器无数据（新增骨架页检测）

### v2.5.1 (2026-05-01)
- **修复**：`dt` 变量未初始化导致 NameError
- **修复**：迁移函数无条件写库（添加早期返回）
- **优化**：变量 `_q` 重命名为 `_QUOTE_RE`
- **优化**：提取 `_build_search_options()` 方法减少重复代码
- **优化**：搜索结果上限 20→50

### v2.5.0 (2026-04-29)
- **修复**：`ConfigFlow.VERSION` 类型错误（字符串→整数），符合 HA 官方规范
- **修复**：迁移函数改为 HA 标准 `async_migrate_entry`，彻底解决 `Migration handler not found` 警告
- **修复**：搜索关键词中文 URL 编码，避免请求失败
- **修复**：update_time 时区处理，统一使用 UTC+8 时区信息
- **新增**：同一地点不可重复添加（unique_id 去重）
- **优化**：POLLEN_KEYS 提取为模块级常量，减少重复创建
- **清理**：删除 `__pycache__/`、`.backup_redundant/`，新增 `.gitignore`

### v2.4.5 (2026-04-30)
- **修复**：选项里找不到"刷新间隔"设置
- manifest.json 添加 `"options_flow": true`

### v2.4.4 (2026-04-29)
- **修复**：版本迁移错误 `Migration handler not found`
- 添加版本迁移函数 `_migrate_entry`

### v2.4.3 (2026-04-29)
- **清理**：删除 locations.json（44MB，代码无引用）
- 集成大小从 44MB 精简至 23KB

### v2.4.2 (2026-04-29)
- **清理**：删除根目录冗余文件（icon.png/logo.png、__pycache__/、info.md、test_url_bypass.py）
- 更新 README.md

### v2.4.1 (2026-04-29)
- **修复**：Logo/Icon 图片加载，按 HA 2026.3 Brands Proxy API 规范
- 新增 `brand/` 目录

### v2.4.0 (2026-04-29)
- **重构**：简化添加条目流程，删除 6 级层级浏览，只保留搜索
- 新增 `strings.json` + `translations/zh-Hans.json`，UI 全面汉化
- 代码精简：`config_flow.py` 从 431 行减至 164 行（-62%）

### v2.3.9
- 修复：层级浏览数据访问使用错误的 key 名称 (n/c/r/d/s)

### v2.3.8
- 修复：icon 配置路径

## License

MIT
