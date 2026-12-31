# Multi-source Surge Rules

所有规则的定时更新由 `.github/workflows/update-rules.yml` 统一安排在每天北京时间 00:17，按顺序拉取、合并、去重、校验后一次提交。GitHub Actions 的定时任务可能延迟，实际完成时间以运行记录为准。

手动更新建议选择 `Update All Surge Rules`。旧的 Apple Intelligence、CN Additional、DouYin、WeChat、XiaoHongShu、Twitter 和 Telegram 手动入口仍保留，但都调用同一套完整规则更新流程，不再单独生成和提交部分规则。规则和来源快照一起校验、提交；任一更新步骤失败，本次不会提交已生成的部分结果。抖音和小红书原有的 PR 检查仍保留。

规则更新使用目标分支的写入并发组，任务取得执行资格后再检出分支最新内容，避免同时运行的更新互相竞争推送。使用 `queue: max`，允许最多 100 个任务等待，避免新触发的任务替换已经等待的更新。

所有可独立引用的分流规则均统一存放在 `Rule/`。`.list` 与 `.txt` 对 Surge 的匹配行为没有差别；本目录统一使用 `.list`，仅用于保持链接和命名一致。

选源和核对时按 `SukkaW`、`blackmatrix7`、`Rabbit-Spec`、`ConnersHua`、`Loyalsoldier`、`Yuu518` 的顺序检查。SukkaW 优先用于存在同等分类的原生 Surge 规则，blackmatrix7 负责细分类基线，其余四个来源补充和交叉核对。这里的顺序只用于选择和核对来源，不是运行时的主备切换：同一分类接入的各来源取并集后统一去重，不按来源裁决条目归属，任一必需来源异常时整批不发布。各分类的接入方式不同，见下方「上游状态与优先级」中的分类来源表。六个来源均没有对应分类或覆盖明确不足时，才使用其他持续维护的来源。

目标是轻量、精准并避免漏匹配。先按分类边界筛选可靠来源，再做不改变已选规则语义覆盖的去重、父子域压缩和 CIDR 合并；有意排除的共享依赖与冗余压缩不是同一回事。小红书、抖音、微信和 Apple Intelligence 使用各自已核对过的专用来源。Soul 和 Web3 保留人工确认内容，不盲目合并宽泛的加密货币或云服务规则。

`Proxy.list` 是代理服务专项，合并 blackmatrix7、Rabbit-Spec、ConnersHua 和 Yuu518 的代理分类，Loyalsoldier 用于交叉核对。宽泛的境外域名覆盖由 `NonCN.list` 负责，两者按推荐顺序一起订阅即可。

`Alibaba.list` 是阿里巴巴完整总集，重点覆盖淘宝、支付宝、闲鱼，并包含天猫、1688、菜鸟、钉钉、优酷、高德、阿里云及共享 CDN。按六个固定来源合并，完整保留支付宝专用分类和已有闲鱼实机端点，已接入每日统一更新。来源与覆盖检查见 [Alibaba-Sources.md](Alibaba-Sources.md)。该总集包含共享云/CDN 与海外 IP，托管其上的第三方网站也可能命中。放在 China、CN-Additional、GEOIP 和 FINAL 等兜底规则之前；如已有闲鱼或其他细分类使用不同策略，将它们放在 Alibaba 之前。下例使用直连，可将 `DIRECT` 改成自己的策略名。

```ini
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/Alibaba.list,DIRECT,extended-matching,no-resolve
```

`XianYu.list` 是闲鱼专用规则，保留 blackmatrix7 的专用基线，并用 Rabbit-Spec、Loyalsoldier、Yuu518 交叉核对官网、登录、图片视频和聊天依赖，同时保留用户 iPhone 应用隐私报告中确认的精确端点。共享依赖使用精确端点，不导入整个 Alibaba、阿里云 IP 段或共享 CDN 后缀。已接入统一每日更新，来源失败或覆盖确认异常时保留上一份有效规则。来源证据、共享边界和待实机核对项见 [XianYu-Sources.md](XianYu-Sources.md)。需要单独分流时放在 China、Alibaba、淘宝及兜底规则之前；下例使用直连，也可以将 `DIRECT` 改为自己的策略名。

```ini
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/XianYu.list,DIRECT,extended-matching,no-resolve
```

`Apple.list` 是完整 Apple 服务总集，使用 SukkaW、blackmatrix7、Rabbit-Spec、ConnersHua、Loyalsoldier 和 Yuu518 合并生成，同时合入 blackmatrix7 的 iCloud 专项规则，防止总集与专项分类不同步时丢失覆盖。`iCloud.list` 是独立的 iCloud 专项规则，按同一来源顺序汇总；从 Apple 总集中只提取包含 iCloud、CloudKit 或 me.com 标识的条目，并合入 SukkaW 的 Private Relay 端点。blackmatrix7 的专用 iCloud 集合保留其标注的依赖域名，其他来源的 Apple 通用域名不会混入 iCloud 集合。两份规则可分别使用；若都订阅，需要把 iCloud 规则放在 Apple 总集之前，避免 Apple 总集先匹配。

两份规则都额外收录 iCloud 借用的 Google Cloud 存储传输端点 `content-storage-upload.googleapis.com` 与 `content-storage-download.googleapis.com`（如 `gcs-us-00003.content-storage-upload.googleapis.com`），iCloud 照片、iCloud 云盘、备份及 iMessage 附件的上传下载会走这些主机，证书由 Apple 签发。上游来源尚未收录，作为已复核补充项随每日更新保留。`Google.list` 与 `NonCN.list` 含 `DOMAIN-SUFFIX,googleapis.com`，需把 iCloud/Apple 规则放在它们之前，否则这部分流量会被 Google 或代理策略先匹配。

`GlobalMedia.list` 生成时使用 AIGC 白名单筛选前的候选规则及多厂商 AI 集合中的其他 AI 服务条目进行排除，尽量避免 AI 连接被媒体策略匹配；仍建议按专项优先的顺序引用。同时去掉 blackmatrix7 媒体集合里整片的公共云与 CDN 后缀（`amazonaws.com`、`cloudfront.net`、`akamaized.net`、`firebaseio.com`、`llnwd.net`、`bootstrapcdn.com`）以及整个 AWS 区域或服务级端点（如 `us-west-2.amazonaws.com`），否则所有托管在这些平台上的网站和 App 都会被当成流媒体；各流媒体自己的具体主机（如 `abematv.akamaized.net`、具体的 CloudFront 分发）保留。`Netflix.list` 同样不收整个 `us-west-2.amazonaws.com`；`GlobalMedia.list` 不收各类网站共用的 Optimizely 测试脚本与日志主机和 Braze 营销推送后缀；两份都不收通用的 Cookie 同意弹窗后缀（`onetrust.com`、`cookielaw.org`）；`Proxy.list` 与 `Telegram_All.list` 一样，不收多家网络共用的 `91.108.0.0/16`，只保留其中的 Telegram 网段。`Netflix.list` 与 `GlobalMedia.list` 还去掉仅由 blackmatrix7 收录的 30 段亚马逊 EC2 大网段，以及 Akamai、亚马逊、新加坡 StarHub、香港 HKT 的 4 段整片网络（均为 /12 至 /17），范围内 /18 及更细的网段仍保留。Netflix 等服务的接口也可能使用这些地址，域名可识别且被保留规则覆盖的连接仍由域名规则匹配，识别不出域名的纯 IP 连接会落到后面的规则。

`WeChat.list` 把上游写成 `DOMAIN-KEYWORD,101.91.5` 这类 IP 前缀关键词转换为对应的 `/24` `IP-CIDR`，避免子串误匹配（如 101.91.50-59 段）并减少关键词扫描。`soulapp.list` 不再使用宽泛的 `soul` 关键词，改为 `soulapp` 关键词加明确域名，避免误匹配 `mahjongsoul.com`、`soul-plus.net` 等无关域名。

`AIGC.list` 是主要 AI 规则集，按严格白名单发布 OpenAI（ChatGPT、Sora、API、Prism）、Anthropic Claude 和 Google Gemini 本体（网页、App、Gemini API、AI Studio、NotebookLM）的核心域名、明确的专属主机及按现行边界筛选的 IP。每轮生成先将 `OpenAI.list` 和 `Claude.list` 并入候选，再由 `allow_aigc` 筛选，**并不完整包含这两份独立规则**。专属后缀保留；白名单中的精确主机即使来源写成后缀也按 DOMAIN 输出。

- 候选来源：Yuu518 openai、anthropic、google-gemini、google-deepmind；V2Fly openai、anthropic、google-deepmind（递归展开 include，排除 `@cn`）；ConnersHua `GenAI/Google.list`。
- 多厂商候选来源：SukkaW `non_ip/ai.conf`、Rabbit-Spec、ConnersHua、Yuu518、dler-io 的 AI 分类，先经过厂商筛选，再执行最终白名单。
- IP 来源：SukkaW `ip/ai.conf` 中的 CIDR 以及 Anthropic 的已核实 IP/ASN（AS399358、160.79.104.0/21、2607:6bc0::/32）。本次审核所取 SukkaW 网段标注来自 OpenAI Voice JSON；现行生成逻辑尚未直接核对官方 JSON，未来来源范围变化仍需审核。

Stripe、Intercom、Sentry、Auth0、Statsig 等共享 SaaS 的宽泛后缀及关键词不是 AIGC 的保证覆盖范围；Vertex AI、Gemini Code Assist、Gemini Enterprise、Jules、Flow、Opal、Antigravity 等其他 Google AI 产品有意不纳入该白名单，相关主机由后续的 Google 等规则承接。具体策略取决于实际域名、规则顺序及 IP 匹配，并非所有未被 AIGC 匹配的依赖都一定走代理或同一个出口。OpenAI [官方网络指南](https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps) 是网络放行清单，不等于必须将每个共享服务分到 AI 策略。

生成时保留白名单内的精确域名、专属后缀、指定通配规则及 IP，并进行父子域压缩与 CIDR 合并；`DOMAIN-KEYWORD`、`URL-REGEX` 和白名单外的域名不会发布。部分上游正则转成较宽的 DOMAIN-WILDCARD 候选，不能称为完全等价；AIGC 现有 Azure WebSocket 通配还有待实机复核。国内 AI 分类不并入。统一出口时优先使用 AIGC，需额外覆盖或独立分流时按具体服务和连接记录选择专项规则。

`Claude.list` 与 `OpenAI.list` 保留独立订阅和每日更新；有独立策略需求时放在 AIGC 和 Proxy 前。Claude 专项每日合并 blackmatrix7、ConnersHua 和 Yuu518 的 Anthropic 分类，以 blackmatrix7 加已发布规则为基线。已核对的厂商域名和精确服务端点在候选规则中保留；上游新增的 DOMAIN 或 DOMAIN-SUFFIX 中，任一域名标签包含 claude 或 anthropic 的条目（如 `claude-code.mintlify.app`）也自动并入。未命中这些条件的共享 SaaS 后缀和宽泛关键词不并入 Claude；AIGC 另按自身白名单筛选，并非完整包含 Claude。OpenAI 专项的匹配范围与 AIGC 不同，不能将二者视为等价替代。适用于 Surge iOS。`OpenAI.list` 不收录 AS20473（Vultr 整网）。

`AIGC.list`、`GlobalMedia.list` 和 `ChinaCIDR.list` 在分类相符时优先使用 SukkaW，再按分类补充 blackmatrix7、Rabbit-Spec、ConnersHua 和 Yuu518。YouTube、Netflix、ChinaMedia、China 等更细分类不使用 SukkaW 的宽泛集合硬凑，改由 blackmatrix7 建立分类边界，其他固定来源补充。China 以域名为主，ChinaCIDR 专门合并并压缩中国 IPv4、IPv6 网段。

生成时按输入格式保留 Surge 的规则类型语义；blackmatrix7 的 `China_Domain.list` 是 DOMAIN-SET，无前导点的主机保持精确匹配，有前导点才按后缀匹配。`DOMAIN-SUFFIX` 会移除它完整覆盖的精确域名和子级后缀，CIDR 会移除已被大网段完整覆盖的小网段；这些压缩不会放宽原有匹配范围。不同分类规则集之间允许保留相同规则，避免破坏独立订阅和策略顺序。每次更新都会检查来源数量、规则格式、CIDR、ASN、层级重复、逻辑规则内部覆盖、文件头计数以及输出数量变化，校验通过后才写入文件。

```ini
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/Google.list,Google,extended-matching,no-resolve
```

`CN-Additional.list` 是例外：它使用纯域名集合格式，以 `.` 开头的条目匹配该域名及其子域名，必须通过 `DOMAIN-SET` 引用。不要将下面这一行改成 `RULE-SET`，也不要在同一配置中用两种类型引用同一个 URL。文件格式、原有链接和覆盖范围均保持不变。

```ini
DOMAIN-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/CN-Additional.list,DIRECT,extended-matching,update-interval=86400
```

格式依据：[Surge DOMAIN-SET 官方说明](https://manual.nssurge.com/rules/domain.html#domain-set-file-format)。跨规则集重复保留，以支持独立引用和不同策略；需要单独分流的细分类规则应放在可能覆盖它的总集之前。

## 去掉单 IP 的副本（NoSingleIP）

实测单 IP 规则较多时，Surge 的规则匹配耗时会明显增加（例：约 1.6ms 降到 1ms）。`Rule/NoSingleIP/` 为含单 IP 规则的规则集提供副本：只删除 `IP-CIDR` 的 `/32` 与 `IP-CIDR6` 的 `/128`，其余规则（更大的网段、IPv6 `/32` 这类大段、IP-ASN、域名与逻辑规则）原样保留，`RULE COUNT` 同步修正。副本在每日更新时由 `build_no_single_ip.py` 从原文件重新生成，原文件不受影响；原文件不再含单 IP 时副本会自动删除。

目前提供副本的有 AIGC、ChinaCIDR、ChinaMedia、Facebook、GlobalMedia、Netflix、OpenAI、Proxy、WeChat、soulapp，以 `Rule/NoSingleIP/` 目录实际内容为准；每份副本第一行注明删掉了多少条，条数见文件头 `RULE COUNT`。SafeW 的规则全部是单 IP，删完为空，不提供副本。

把原链接中的 `Rule/` 换成 `Rule/NoSingleIP/` 即可：

```ini
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/NoSingleIP/AIGC.list,AI,extended-matching,no-resolve
```

取舍：`no-resolve` 只是不主动触发未解析域名的 DNS 查询，目标为 IP 或已经解析的域名仍可能命中 IP 规则（见 [Surge 官方 IP 规则说明](https://manual.nssurge.com/rules/ip.html#no-resolve)）。删除单 IP 会真正减少 IP 覆盖，不保证无损。以 2026-12-27 审核的 SukkaW Voice 数据为例，AIGC 原版覆盖 859 个 IPv4 地址，NoSingleIP/AIGC 仅保留其中 12 个；语音可能受影响，需要语音时推荐原版。该数字为当日静态快照，并非通话成功率，随上游变化。WeChat 等含直接 IP 的连接和 ChinaCIDR 中少掉的 IP 可能由后续规则、GEOIP 或 FINAL 承接，实际结果由配置决定。

## DOMAIN-SET 副本（DomainSet）

`Rule/DomainSet/` 提供 `NonCN.list`、`China.list` 的 DOMAIN-SET 格式副本：`DOMAIN-SUFFIX,x` 写成 `.x`，`DOMAIN,x` 写成 `x`，由 `build_domain_set.py` 每日从原文件重新生成，仅保留 DOMAIN 与 DOMAIN-SUFFIX 的匹配语义。

**相同纯域名内容的两种格式，在此前测试中没有可测性能差异。** 若原版含关键字或通配规则，副本并不等价。Surge 会把 RULE-SET 里的 `DOMAIN` / `DOMAIN-SUFFIX` 同样编译成域名索引（超过 1000 条时使用磁盘数据库），官方手册对两者的区别只说纯域名列表用 DOMAIN-SET 更易维护。2026-12-04 在 Surge iOS 4048 上用同样内容交替测试：DOMAIN-SET 中位 0.535 ms，RULE-SET 中位 0.526 ms，分流结果一致。推荐直接用原文件的 RULE-SET，副本仅为已在使用的配置保留。

DOMAIN-SET 无法表达关键字与通配规则：China 里的 `DOMAIN-KEYWORD,sleep.pokemon` 和 `DOMAIN-WILDCARD,*-mihayo.akamaized.net` 不在副本中，文件头注明了被略去的规则。

## 推荐引用顺序

Surge 自上而下匹配，命中即停止，规则集之间存在有意保留的交叉，顺序决定结果。GitHub 的 Azure Actions/Copilot 与部分阿里云主机可能被 China 或 Alibaba 的共享后缀先匹配；需要 GitHub 独立分流时，把 GitHub 放在 Alibaba、China、CN-Additional 之前。新增的六个 Copilot WebSocket 精确主机来自 [GitHub 官方清单](https://docs.github.com/en/copilot/reference/copilot-allowlist-reference)，不引入整个 Azure 后缀。原则是：越专项越靠前，域名规则先于 IP 规则，宽泛的代理总集与 IP 规则放最后。`DIRECT` 以外的策略名（`AI`、`Media`、`Proxy`）换成自己的策略组；其他专项规则（如 XiaoHongShu、douyin、XianYu、Alibaba、Crypto、PayPal）按其用途放进对应段落。

```ini
# 1. Apple：下载与 iCloud 先于 Apple 总集，也先于含 googleapis.com 的 Google / NonCN
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/AppStore.list,DIRECT,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/AppleDownload.list,DIRECT,extended-matching
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/iCloud.list,DIRECT,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/AppleIntelligence.list,AI,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/Apple.list,DIRECT,extended-matching,no-resolve
# 2. AI：AIGC 按白名单发布核心 AI 服务；需要独立策略或额外覆盖时在 AIGC 前加 Claude.list / OpenAI.list
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/AIGC.list,AI,extended-matching,no-resolve
# 3. 流媒体与海外服务：TikTok 先于 China，避免国际版 CDN 被国内规则直连
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/YouTube.list,Media,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/Netflix.list,Media,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/TikTok.list,Media,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/GlobalMedia.list,Media,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/Telegram/Telegram_All.list,Proxy,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/Google.list,Proxy,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/GitHub.list,Proxy,extended-matching,no-resolve
# 4. 国内专项与国内总集（若订阅 Alibaba，将其放在 GitHub 及自身细分类之后、China 之前）
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/WeChat.list,DIRECT,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/China.list,DIRECT,extended-matching,no-resolve
DOMAIN-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/CN-Additional.list,DIRECT,extended-matching,update-interval=86400
# 5. 代理总集，最后才是 IP 类规则与兜底
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/Proxy.list,Proxy,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/NonCN.list,Proxy,extended-matching,no-resolve
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/ChinaCIDR.list,DIRECT,extended-matching,no-resolve
GEOIP,CN,DIRECT
FINAL,Proxy,dns-failed
```

示例将 `iCloud.list` 放在 `AppleIntelligence.list` 之前，因此 `gateway.icloud.com`、`mask.icloud.com`、`mask-h2.icloud.com`、`mask-api.icloud.com` 和 `mask.apple-dns.net` 这五个交叉主机会优先走 iCloud 的策略。若希望它们走 AI 出口，可以把 `AppleIntelligence.list` 提前到 `iCloud.list` 之前；这些主机也服务于 iCloud，调序会一并改变它们的出口。

示例中 iCloud 走 `DIRECT`。国区 iCloud 由云上贵州运营，不经过 Google；但在中国大陆使用非国区 Apple ID 时，iCloud 照片、云盘、备份与 iMessage 图片会经由 `content-storage-upload/download.googleapis.com` 传输，直连可能失败。遇到上传卡住或 iMessage 发图失败，把 `iCloud.list` 的策略改为代理，或在它前面单独为这两个域名指定代理：

```ini
DOMAIN-SUFFIX,content-storage-upload.googleapis.com,Proxy
DOMAIN-SUFFIX,content-storage-download.googleapis.com,Proxy
```

## 上游状态与优先级（2026-12-01 核对）

| 上游 | 状态 | 角色 |
|---|---|---|
| SukkaW | 每日更新 | 有同等分类时优先采用 |
| Yuu518（基于 v2fly） | 每日更新 | 各分类交叉补充，NonCN 主来源 |
| Rabbit-Spec | 2026-11-30 起每份文件按「来源分节」拼装（Matrix-io、手动维护、Loyalsoldier 转发等），多数分类条数变少 | 所有分类都跟随 Master 最新版，不钉版本，整份合并后统一去重、排序、压缩。China 和 Proxy 里转发的 Loyalsoldier 全量（约 11 万、2.7 万条）不并入，由独立的 `CN-Additional.list`（DOMAIN-SET）和 `NonCN.list` 承担宽泛分类，并与 Loyalsoldier 交叉核对；不宣称覆盖范围等价，也不直接全量并入 |
| Loyalsoldier | 每日更新 | 补充与国内集合对照 |
| ConnersHua | 正常维护 | 补充 |
| blackmatrix7 GitHub | 2026-10-27 起停更，作者转向 MagicRule | 保留为停更基线，不再视为主力（取并集，停更不会减少覆盖）。仍从 `master` 分支读取，没有锁定提交 |
| MagicRule | 2026-12-04 起目录地址返回 404，此前已改为网页验证并限流 | 不再使用；Kingsoft、GoogleVoice、OKX、Claude 直接读取 blackmatrix7 GitHub |

合并方式是取并集，再去掉上文说明的共享主机、网段和 ASN；停更的上游不会删减已有覆盖，只是不再带来新增。每次更新的 Actions 摘要会列出声明更新日期超过 30 天的上游文件，用来尽早发现整库停更。

各分类实际接入的来源（由 `audit_source_inventory.py` 的配置清单整理，2026-12-12）：

| 分类 | 方式 | 来源 |
|---|---|---|
| Bybit、N26 | 主源＋V2Fly 备用 | Yuu518、V2Fly |
| AppStore、Novel、One、SafeW、soulapp、web3 | 人工或实机维护 | — |
| CN-Additional | 单一来源 | static-file-global.353355.xyz |
| NonCN | 单一来源 | Yuu518（另补 Proxy 中未覆盖的域名） |
| AIGC | 合并候选并按白名单筛选 | SukkaW、Rabbit-Spec、ConnersHua、Yuu518、V2Fly、dler-io |
| AppleMusic、AppleTV、Claude、Cryptocurrency、OpenAI、PayPal | 取并集 | blackmatrix7、ConnersHua、Yuu518 |
| Binance、GitHub、Kingsoft、OKX | 取并集 | blackmatrix7、Yuu518 |
| China、ChinaMedia、Facebook | 取并集 | blackmatrix7、Rabbit-Spec、Yuu518 |
| ChinaCIDR、GlobalMedia | 取并集 | SukkaW、blackmatrix7、Rabbit-Spec、Yuu518 |
| Crypto、GoogleVoice | 取并集 | blackmatrix7、ConnersHua |
| Google | 取并集 | blackmatrix7、Rabbit-Spec、ConnersHua、Loyalsoldier、Yuu518 |
| Instagram、Netflix、TikTok、YouTube | 取并集 | blackmatrix7、Rabbit-Spec、ConnersHua、Yuu518 |
| Telegram_All | 取并集，排除多家网络共用的 `91.108.0.0/16`（原始镜像不变） | SukkaW、blackmatrix7、Rabbit-Spec、ConnersHua、Loyalsoldier、Yuu518 |
| AppleIntelligence | 取并集＋保留实机证据 | SukkaW、blackmatrix7、ConnersHua、Yuu518 |
| douyin、Twitter | 取并集＋保留实机证据 | blackmatrix7、Yuu518 |
| WeChat | 取并集＋保留实机证据 | blackmatrix7、ConnersHua |
| XiaoHongShu | 取并集＋保留实机证据 | blackmatrix7、Yuu518、wresource、bgpeer、dl123100 |
| Alibaba、Apple、AppleDownload、iCloud | 取并集＋范围检查 | SukkaW、blackmatrix7、Rabbit-Spec、ConnersHua、Loyalsoldier、Yuu518 |
| Proxy | 取并集＋范围检查 | blackmatrix7、Rabbit-Spec、ConnersHua、Loyalsoldier、Yuu518 |
| XianYu | 取并集＋范围检查 | blackmatrix7、Rabbit-Spec、Loyalsoldier、Yuu518 |

## 更新检查

MagicRule（bm7 的新入口）已无法自动拉取，相关代码已移除，原迁移核对记录保留在 `.github/magicrule-review.json`。

后续可按覆盖、分类准确性和稳定性自主替换或补充其他上游；SukkaW 仍为优先来源。无法确认可删除的覆盖保留，来源变更须记录证据并检查独立订阅。每次自动更新在拉取前校验已提交规则，拉取后校验全部输出并执行跨文件覆盖审计，最后一次提交规则和快照。来源失败、清单不一致或数量异常时不发布部分结果。纯 IP 网段的来源（如 ChinaCIDR 的各上游）按覆盖的地址范围判断是否异常，上游合并或拆分网段只改变行数，不会误报。

## CN 与 NonCN

`China.list` 是国内服务域名分类，`ChinaCIDR.list` 是中国 IP 网段；`CN-Additional.list` 保持 DOMAIN-SET 格式。三者都保留现有来源、独立订阅及每日更新。2026-12-27 的已归档 Loyalsoldier 国内数据有 108,094 项；CN-Additional 单独未直接覆盖其中 97,238 项，China 与 CN-Additional 合并后未直接覆盖 94,412 项（按本次审核基准的域名规则语义比较）。差集只用于归属复核，不代表都应该直连，不自动导入，也不添加整个 .cn 后缀。CN 补充来源若出现异常行会停止本次发布，缺少快照时仍检查相对已提交输出的数量变化。

新增 `NonCN.list`，来自 Yuu518 的 `geolocation-!cn` Surge 域名分类，接入同一每日更新流程。它不是 CN 列表或中国 IP 的数学补集，也不意味着名单中每个域名都只能在境外访问。与国内服务、Apple、iCloud 及共享云分类存在交叉；本次审阅的交叉数量与例子见 `.github/non-cn-overlap-review.json`，不自动删除交叉项，以便保持各集合可独立订阅。

上面的示例先放局域网、自定义例外和服务专项，再让国内直连规则优先于 `Proxy`、`NonCN` 等宽泛的代理规则。这是示例的出口取舍，不是所有配置都应采用的顺序。例如 `windows.net` 同时在 `China.list` 和 `NonCN.list` 中：若没有更早的专项规则命中，普通 Azure Blob 主机会按两份列表中排在前面的一份选出口。已有配置应按实际流量和期望出口处理交叉域名，不必整组换序。NonCN 可选订阅如下，Proxy 替换为自己的策略组名：

```ini
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/NonCN.list,Proxy,extended-matching,no-resolve
```

NonCN 还会并入 `Proxy.list` 中上游未覆盖的 `DOMAIN` / `DOMAIN-SUFFIX`（已被 `China.list` 完全覆盖的补充项跳过）；这不删除上游已有交叉，也不保证与独立订阅 Proxy 完全等价。文件头 `# SUPPLEMENT` 注明并入数量。NonCN 拉取前校验旧文件；上游的 DOMAIN-REGEX 仅对可安全展开的有限形式作展开，对已有后缀覆盖及未解决项记录审核结果，其余条目严格按 DOMAIN/DOMAIN-SUFFIX 校验。2026-12-27 审核发现还有 89 条正则待复核，本批不转换。生成后检查规则格式、条数、去重、父子域覆盖和异常增减。上游失败或验证异常时保留已提交文件，完整更新流程不发布部分结果。

## Apple 下载

`AppleDownload.list` 只分流 iPhone、iPad 的 App 安装包及移动系统更新下载主机。商店页面、地区检测、账号、购买、下载调度、更新检测、媒体、图片、开发者工具及其他资源专用端点不纳入。放在 Apple 总集及兜底规则之前，推荐 DIRECT。已接入现有每日更新。固件 CDN 可能同时提供其他系统资源，域名规则无法按文件类型完全隔离，详见 [AppleDownload-Sources.md](AppleDownload-Sources.md)。

```ini
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/AppleDownload.list,DIRECT,extended-matching
```


## 自动发布前的内容审查

Actions 摘要中的 `Route delta vs previous` 只提示，不改变发布条件。日更将生成结果与本次检出的 HEAD 比较（不是 PR 基分支比较），逐对检查 NonCN 与 China、CN-Additional、Novel 新出现或扩大的普通域名交集。`expanded` 标出哪侧扩大了覆盖；`exact` 只匹配该主机，`suffix` 含子域。同一范围在直连文件之间移动也可能提示。交叉不一定是错误，实际出口还取决于规则顺序、前置专项和运行环境。

另按文件提示新增的单标签或选定公共服务后缀、关键词、通配、ASN 和大网段（IPv4 /17 或更大，IPv6 /32 或更大）。按规范化规则差集统计，不分析拆分网段或所有等价写法；未列入观察名单的共享平台可能漏报。只检查前后版本都存在的原始文件，不重复扫描派生副本。公共后缀按整值比较，不自动包含更具体的子后缀。发布后这些条目成为下次比较的旧版本，不会持续提醒。最多显示 40 组，每组至多 5 个样本，长行截断。`Incomplete` 或 `unavailable` 表示检查不完整，不代表没有风险。

规则更新使用 `.github/rule-review-policy.json` 中固定的审阅提交作基准。日常自动更新只写规则和来源条数快照，固定审阅基准由完成差集复核的维护任务更新。每次分别检查新增、删除两侧，因此条数相同的整批替换也会触发检查。单次变化阈值为前次条数的 10% 与 10 条取较大值，累计变化阈值为固定基准条数的 20% 与 20 条取较大值，超过阈值时停止发布并保留已提交版本。

Apple 与 GlobalMedia 的共享新增单独检查。相对固定基准新增共享规则达到 10 条时停止发布；其中出现新的 SukkaW 拦截域名交叉时，即使只有 1 条也进入分类复核。Apple、GlobalMedia、AppleDownload 和 iCloud 各自新增的拦截交叉也会停止发布。其他服务中的统计、风控等交叉会写入报告，由维护任务结合服务用途核对。已核实的 Rabbit-Spec 排除条目只作用于指定输入，其他来源仍可贡献同一条规则。

每次统一更新生成 Actions 摘要和 `rule-review-update` 附件，保留 14 天。附件包含实际下载原文、URL、内容哈希、时间、失败记录、来源清单、规则在来源中的出现记录、分类交叉、补充来源差集以及候选补丁。下载成功、语法通过和分类核实分别记录。出现记录用于追溯，CIDR 压缩、精确范围筛选及人工条目仍需查看生成逻辑。失败的可选补充比较会显示不可用；必需来源或发布审查失败时，当前在线文件继续可用。

多源按分类边界接入。CN-Additional 保留单一活动源，并与国内多源集合做语义比较；NonCN 与 Loyalsoldier 做相关数据比较；Bybit、N26 每次额外核对 V2Fly，保留原主源和备用逻辑。Novel、One、SafeW、Soul 和 Web3 按人工或实机证据维护。Rabbit 转发、Loyalsoldier/V2Fly 相关数据、Yuu 尚未证实的血缘都会标注在来源清单中。Proxy 的 Rabbit-Spec 输入与其他分类一样跟随 Master，去掉其中转发的 Loyalsoldier 全量后再合并。新增可靠同分类来源时，先检查精确域名与后缀语义、差集、共享云范围及现有覆盖，再接入合并。

遇到审查失败，先看该次附件的差集及原文，修正异常来源或核实有效新增，重新运行验证。确认内容后再更新固定基准。排查时应保留阈值和基准的审阅记录。

## App Store 安装包下载分流

`AppStore.list` 只匹配 iPhone、iPad 的 App 安装包下载主机及其专用 CDN 别名，使用两条精确域名规则。应用重新下载和更新若走同一主机也会命中。规则不包含商店页面、搜索、地区检测、购买、登录、下载调度、固件、系统更新、Mac App Store 或共享的 `apps.mzstatic.com`。

如果还订阅了范围更宽的 `AppleDownload.list`，把下载专项放在它和 Apple 总集之前。以下示例沿用下载直连的策略，也可只给这些安装包主机指定其他策略。

```ini
RULE-SET,https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/AppStore.list,DIRECT,no-resolve
```

Surge 根据目标主机匹配，不能判断你是否刚按下下载按钮。下载流量如使用未收录的共享 CDN，将按后续规则处理。来源范围见 [AppleDownload-Sources.md](AppleDownload-Sources.md)。
