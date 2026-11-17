# Task34.1 GEO 故障与验证记录

开发worktree agent/bio-agent-mvp，起点7dc8b35；并发保留88ade5d/Task62与原renv改动。本次不发布、不操作现场数据库、不调用真实模型。

## 根因与修复

实际系统DNS为eutils.ncbi.nlm.nih.gov→198.18.0.38，安全transport正确拒绝Fake-IP，search错误映射为INVALID。只对固定NCBI域名的198.18/15响应启用固定Cloudflare HTTPS DNS（向该DNS提供商发送NCBI域名，不包含研究问题/文件/Key），保留TLS验证/公网IP校验/IP绑定；禁重定向、16KiB和10秒限制，支持现有代理。其他非公网解析仍拒绝。DNS失败不会退回连接Fake-IP。

宽查询实际超过100条原来报OVER_LIMIT，现在保留最多100项并分页，最后一页retmax不超过剩余额度，UI明确上限。整句被强制精确短语已改逐关键词AND；筛选字段仍为短语。截图原长句真实返回NO_RESULTS（不是能保证有结果），UI明确建议简短关键词。真实lung cancer获得10个GSE候选及下一页10。返回HOST_REJECTED对应网络提示；失败搜索不再显示重复选择结果的澄清框，保留聊天重试机制。

## 本轮证据

- 新回归先失败：Fake-IP/HTTPS DNS 2项、错误码1项、宽查询/短语2项、前端2项；ChatWorkspace最初fixture缺knowledgeBases导致异常，修正fixture后确认失败是仍显示澄清卡片，再改实现。
- 定向Python：`uv run --offline pytest tests/unit/geo/test_geo_search.py tests/unit/geo/test_geo_search_service.py tests/integration/test_geo_transport.py -q -p no:cacheprovider`：31 passed / 2.89s。
- 前端GEO/ChatWorkspace：24 passed；typecheck和独立Vite构建成功（data/geo-fix-20261117/dist，含并发Task62未提交源码，不作为可发布最终构建）。
- Ruff定向通过；mypy 138 source files通过。
- Chrome `npm exec playwright test -- e2e/geo-search.spec.ts`：1 passed / 4.1s（本地route fixture，不称真实模型/网络浏览器全流程，也未额外声明窄屏验收）。
- GEO API + fixture R e2e组合：8 passed / 1 failed（2秒轮询未等到VALIDATING结束）；隔离仍失败，因此仅本测试将2秒循环改为基于monotonic的20秒有界等待并输出最终状态；首次20秒仍曾在SEARCHING超时，不归为通过。加faulthandler重跑显示后台解析已完成、主线程等待已有验证子进程，最终1 passed / 38.20s。保留这些间歇失败，不称全套稳定。
- 首次扩展整个unit/geo集合在沙箱出现两项失败及停滞，主动中断，未记通过；本次最终结论以定向集合和真实验收为准，不宣称全仓全绿。

## 真实公网与R分层

1. 新目录重下载GSE60450 counts：513592 bytes，SHA256 `906b6ec4c33e95ca0ba454a3e0d07ad74e9cb7528ee38b89a9b122f5674a5f0d`，与历史一致。
2. 原验收脚本新下载SOFT报SOURCE_CHANGED，正确阻止继续。当前SOFT SHA256 `214b6bd9cec568fbc3228b762b0cd51a87ef7be3e58f5641e9eee6c082989e63`；历史SHA256 `35a1950322dccaa555d13108492ab5b981cef51b7cd2d8de59658d2051cd4549`。差异是platform样本成员更新；确定性解析后的GSE samples及title与历史完全相同。原脚本/历史基准未改。
3. ignored副本明确更新当前SOFT pin及ROOT位置，执行`uv run --offline python data/geo-fix-20261117/verify_current_public_matrix.py --download --cache data/geo-fix-20261117/cache --output data/geo-fix-20261117/current-network-acceptance`退出0。GEO search/source/download/mapping completed；批准前0次R，批准后GEO与单矩阵各1次真实R，两者一致。run c97b7f0d-4b79-4a34-98b4-4760acbafa10，geo_run 3852e60f-ecfd-42f3-ba4b-b84340b1c9b3。
4. 原哈希固定缓存单独执行原脚本到cached-r-acceptance退出0，真实R1次；不把这一步称联网下载。
5. 都为Mock Planner，20047结果行，上2794/下2953，结果SHA256 `8127103408e0512880265c06e2d1f599326890ff1eaedc2693f67ca541fd319f`；产物/报告/图/hash由原脚本断言。QC WARN包括每组仅2重复与3887 padj NA。不能宣称真实模型自然语言聊天全链路验收、任意GEO支持或正式科学结论。

证据：ignored data/geo-fix-20261117/{cache,metadata-comparison.json,verify_current_public_matrix.py,current-network-acceptance,cached-r-acceptance,dist}。由统筹等待Task62后统一备份/构建/发布，再亲验现场；本聊天不重启8000或覆盖shared dist。

额外纳入文件：tests/e2e/test_geo_search_workflow.py，仅等待期限及失败状态诊断；没有改变最终业务断言。真实数据脚本不依赖这个测试helper，已独立成功。

最终串行定向provider/service/transport/API：39 passed / 10.40s；pre-commit --files全部适用hooks通过，无stash其他在途文件。Git cached差异检查/精确提交见Git。
