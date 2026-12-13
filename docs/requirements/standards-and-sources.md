# Standards, sources and glossary

Lists taken unchanged from the overview document (v1.0, 2026-12-12), in Chinese. Marks such as "§5.1"
refer to sections of that document. Nothing here has been checked against the original texts.
**Check each standard against its current official text before relying on it.**

## Standards

| 类别 | 标准/文件 | 与本原型的关系 |
|---|---|---|
| 机电分类与架构 | **MH/T 5009-2016** 民用运输机场航站楼楼宇自控系统工程设计规范 | §5.1 六类系统分类、四层架构、点位表、数据存储年限、消防第一优先级 |
| 信息集成 | **MH/T 5018-2016** 民用运输机场信息集成系统工程设计规范 | AODB/IMF 对接、1 年运行数据、服务总线与接口监控 |
| 离港/航显/时钟/广播/布线/安防 | MH/T 5003-2016、5015-2016、5019-2016、5020-2016、5021-2016、5017-2017 | IT 域接口与 SLO 设计参照 |
| 行李处理 | MH/T 6123.1/.2/.3-2021（带式输送机/分流器/转盘）、MH/T 1076.2-2023（行李全流程跟踪数据交换接口） | BHS 场景设备与数据接口 |
| 助航灯光 | MH/T 5083-2024 维护规程、MH/T 5079-2024 规划设计指南、AC-137-CA-2025-06 监控系统检测规范、MH/T 6127-2022 跑道状态灯控制处理系统 | AGL 场景巡检规则与安全约束 |
| 登机桥 | MH/T 6028-2016 旅客登机桥（含控制系统实时监控、运行数据记录、安全联锁要求） | BBMS 点位与只读边界 |
| 安全等级保护 | MH/T 0025 民用航空信息系统安全等级保护管理规范 | 权限/日志/审计 |
| 政策与场景 | 《关于推动"人工智能+民航"高质量发展的实施意见》(2025-12，2027/2030 目标)、《民航人工智能应用场景参考指引》42 项场景、《智慧民航建设路线图》、智慧民航数据治理"7+1"体系 | 场景优先级与合规叙事 |

> 说明：上述标准号与实施日期来自公开检索结果，用于原型设计的语义对齐与边界声明；**正式工程实施前应以民航局/标准发布机构现行有效文本为准**。

Points that affect the requirements:

- MH/T 5009-2016: keep operating data for 3 years and logs for 1 year; fire protection has first
  priority over building control. The prototype keeps data for a shorter time.
- MH/T 5018-2016: the airport database keeps operating data for at least 1 year.
- MH/T 0025: security grading of information systems. The prototype has roles and a complete action
  record, but does not claim to meet the standard.
- Data governance series "7+1": data quality and origin are recorded; compliance is not claimed.

## Reference figures

Results reported by other organisations. They are not goals of the prototype.

| Subject | Figure |
|---|---|
| One airport's monitored core systems | 119 core assets, more than 1,000 monitored items |
| Core systems under management after modernisation | 70%, with more than 500 person-days of inspection saved a year |
| Server inspection by script with normal ranges | One person checks more than 100 servers in an hour, about 9 times faster |
| Upgrade of 1,000 servers | 25 hours instead of 250 |
| Alerts per incident | From 100 to 5; at least 70% fewer notifications |
| Time to recover | 50% shorter |
| Simple faults recovered automatically | 60–80% |
| Repeated faults | At least 40% fewer |

## Knowledge base sources

### Main library, operations (`ima_kb_pBO4xaq4`)

**智能运维系列（10 篇，本综述 §1–§4 的主干依据）**
`运维_知识体系_系列01智能运维知识体系与平台架构` · `运维_可观测性_系列02指标日志链路统一事件` · `运维_数据平台_系列03智能运维数据平台设计` · `运维_知识图谱_系列04CMDB动态拓扑故障影响` · `运维_AIOps算法_系列05动态阈值异常检测根因排序` · `运维_故障诊断_系列06根因分析告警关联拓扑推理` · `运维_大模型运维_系列07大模型RAG问答智能诊断` · `运维_运维Agent_系列08智能运维Agent多Agent协同` · `运维_自动化运维_系列09自动化与自愈体系闭环` · `运维_自治运维_系列10自治平台架构闭环自治`

**体系与方法（6 篇）**
`运维_建设方案_十五五期间AI智能运维建设方案`、`运维_智能运维综述_10篇讲完智能运维硬仗才刚开始`、`运维_知识框架_12本书搭起运维4层知识框架`、`运维_根因分析_设备故障模式知识库智能根因`、`运维_智能排障_Flashcat灭火图让AI准确排障`、`运维_自动化实践_从CMDB到Jenkins自动化执行`

**开源软件（11+ 篇，选型对照）**
`运维_可观测平台_SigNoz日志指标链路追踪一体化`、`运维_监控系统_免Agent指标日志统一告警监控`、`运维_监控系统_开源一体化监控替代Zabbix Grafana`、`运维_自动化平台_Rundeck开源Runbook标准化`、`运维_运维平台_一站式自动化运维平台开源`、`运维_运维平台_企业级平台支持OpenClaw开源`、`运维_运维Agent_开源项目帮查故障根因`、`运维_AIOps工具_告警降噪到智能体值班选型`、`运维_安全运营_御枢AegisOps`×2、`运维_开源项目_2026值得看的5个开源运维项目`、`运维_开源软件_DataBuff开源可观测平台`、`运维_开源软件_Flowise低代码运维AI助手`、`运维_开源软件_gzzAI运维工作台开源`、`软件_平台_开源工业物联网全协议接入`

**智能体（5 篇）**
`运维_告警分析_多Agent协同告警分析解决方案`、`运维_数字专家_STAROps七位数字专家亮相`、`运维_预测性维护_工业设备AI Agent范式转变`、`运维_智能体_RAGFlow加Dify运维问答智能体`、`运维_智能体_Weftrix智能体工坊一句话生成`

### Airport library (`ima_kb_n4iF91Jh`)

**智慧机场子夹**：`理论_智慧运维_智能运维助力智慧机场建设`、`理论_智慧运维_综合运维监控体系创新实践`、`理论_智慧运维_AI赋能机场系统运维`、`理论_智慧运维_自动化运维监控系统应用赋能`、`理论_智慧运维_民航局信息中心数字化智能运维实例`、`理论_数字孪生_航站楼智慧运维大模型`、`产品_智慧机场解决方案_十五五三层架构与五维特征`、`理论_数字底座_重庆机场技术方案研讨会`、`理论_数字孪生_透过镜像可观未来`

**机场运行管理子夹**：`产品_AI行李监测_AI视觉三超行李无感监测闭环`、`产品_客流分析系统_3D立体成像客流监测与动态调配`；**平安机场子夹**：`产品_天越系统_飞行数据译码与安全态势管控`

## Public sources

| 主题 | 来源 |
|---|---|
| AIOps 全栈选型与分层架构 | 腾讯云开发者社区《企业级AIOps智能运维全栈技术选型与落地实践》 https://cloud.tencent.com/developer/article/2708646 |
| 数据层/算法层/应用层三层、CMDB 三阶进化 | 百度智能云《智能运维转型实战：AIOps技术体系与自动化运维落地路径》 https://cloud.baidu.com/article/6115316 |
| OTel 统一遥测 → RAG 推理 → 受控执行、三级信任阶梯、30/60/90 路线 | 《企业级统一可观测性技术架构：从 OpenTelemetry 遥测平面到 AIOps 闭环自愈》 https://cndevops.com/?p=251 |
| 开源/一体化/SaaS 监控平台对比、三阶段建设路径 | 嘉为蓝鲸《运维监控平台建设指南：2026年企业从开源到一体化的升级之路》 https://canway.net/blog/3161.html |
| MCP + A2A、故障复盘智能体、预防左移、复发率口径 | 腾讯云《故障复盘智能体解决方案(企业级·可落地)》 https://cloud.tencent.com/developer/article/2709401 ；《拒绝复盘流于形式：用AI认知闭环实现"复盘一次,全域免疫"》 https://cloud.tencent.com.cn/developer/article/2709385 |
| 应急辅助智能体分期、TOC 调度与安全基线 | 腾讯云《应急辅助智能体：立体运维体系的核心引擎架构》 https://cloud.tencent.com/developer/article/2709379 |
| 数字孪生早到行李存储系统（四层架构、5 张数据表、OPC UA/MQTT/Modbus） | 《数字孪生驱动下的机场早到行李存储系统智能运维设计与应用》 https://www.163.com/dy/article/L8T9P08U0530UFIR.html |
| BACnet/IP 统一架构、边缘网关、跨系统联动 | 《楼宇自控系统重构：从协议孤岛到BACnet/IP统一架构的实践路径》 https://blog.csdn.net/wutiantesi/article/details/163556004 |
| Modbus/BACnet/MQTT/OPC UA 选型决策树 | 《通信协议全景指南》 https://www.zhiyinghui.com.cn/blog-detail/id-290.html |
| AI+建筑设备监控（机理+LSTM、三层安全防护、边缘自主） | 《陕西交通枢纽·建筑设备监控系统结合AI节能算法》 https://www.toutiao.com/article/7703448688336585235 |
| 民航标准目录与设备规范 | 民航局民用机场专用设备信息管理系统 https://adeqpt.caac.gov.cn/sys-content/index/bzgfList.html ；民航工程建设标准化管理信息系统 https://sop.caac.gov.cn/caecs/Standard/Index |
| MH/T 5009-2016 六类系统与四层架构 | 《民用运输机场航站楼楼宇自控系统工程设计规范》 https://ebook.chinabuilding.com.cn/zbooklib/bookpdf/probation?SiteID=1&bookID=113097 |
| MH/T 5018-2016 AODB/IMF | 《民用运输机场信息集成系统工程设计规范》 https://mp.weixin.qq.com/s?__biz=MzU2NDM3NTM0Mg==&mid=2247485024&idx=4&sn=04af943883e4a92ee18a247db0565c42 |
| 助航灯光维护与巡检要求 | 《助航灯光系统》 https://baike.baidu.com/item/助航灯光系统/67304089 |
| 机场地面服务设备标准 V56 目录 | https://www.ebiaozhun.com/ccs/v56?page=2 |

## Glossary

| 缩写 | 含义 |
|---|---|
| AODB / IMF | 机场运行数据库 / 智能消息框架（MH/T 5018-2016） |
| IBMS / BEMS / ICMS / EPMS / EEMS / BBMS | 智能楼宇管理 / 建筑设备监控 / 智能照明 / 电力监控 / 电扶梯与步道 / 登机桥及桥载设备监控（MH/T 5009-2016） |
| BHS / AGL / BAS / DDC / PLC | 行李处理系统 / 助航灯光 / 楼宇自控 / 直接数字控制器 / 可编程逻辑控制器 |
| CI / CMDB | 配置项 / 配置管理数据库 |
| OTel / MCP / A2A | OpenTelemetry / Model Context Protocol / Agent-to-Agent 协议 |
| SLI / SLO / SLA / Error Budget | 服务水平指标 / 目标 / 协议 / 错误预算 |
| MTTD / MTTR / RCA / RAG | 平均发现时间 / 平均恢复时间 / 根因分析 / 检索增强生成 |
| Runbook / ITSM / FMEA | 标准处置剧本 / IT 服务管理 / 失效模式与影响分析 |
| Policy-as-Code / OPA | 策略即代码 / Open Policy Agent |
