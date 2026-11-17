# Task34.1 补修：历史 GEO 搜索恢复

## 统筹静态发布与原聊天现场验收（2026-11-17）

统筹核对独立提交d5d6267及git show --check，原renv哈希未变。独立运行同步器和ChatWorkspace两个测试文件20 passed/1.83s；14构建文件逐项SHA256与deployment-manifest一致。旧frontend/dist完整备份至ignored data/geo-restore-20261117/live/dist-before，先复制依赖再复制HTML，不删旧assets；发布后14文件逐项再次核验。Agent HTML SHA256 AB4E3796BA4F2C3D809223CF18ADA4E4CF965B1D3B166373C69594E267762E1A，agent-Dop0LUr1.js。只写静态，不停止/重启服务、取消待输入、改用户DB或发送模型/统计请求，后端PID53764保持。

实际Chrome新开原chat4509ba8d-75d1-4a46-8cb4-98e9581bd12e，再连续reload两次；每次均等待真实消息和搜索加载完成后观察，当前查询lung cancer normal tissue transcriptome、10/60个候选恢复，无“无法核验当前对话资源”或“无法读取当前 GEO 搜索”。只滚动到结果卡片展示证据，没有点击下一页/检查文件/取消搜索或提交消息。

两次刷新对应服务日志窗口仅2次当前69ce2b9a-a283-4c73-a8cd-d54a07712bff搜索GET，均200；旧da692/585279搜索GET0，整个窗口POST/PATCH/DELETE0。真实原聊天页已保留给用户，截图original-chat-restored.jpg已目视。证据目录data/geo-restore-20261117/live包含deployed-manifest.json、browser-evidence.json、search-reads.log、log-start-line.txt及截图。此次没有重新发起GEO公网搜索或真实模型/R，验收的是现有真实搜索的历史恢复；原34.1公网/R及失败限制保持原记录。

基于e70e63d/96c1e05，原34.1独立补修。全源码/Git窗口由统筹释放，本聊天仅改9个列明文件。没有修改client/backend/API、用户DB或8000/shared dist，没有调用真实模型/R/公网GEO。原renv SHA256仍A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。

## 已证实根因

只读取消前备份：chat4509的pointer列及record均585279；da692事件先seq370/374/375，585279后seq395/399/400；当前用户新搜索69ce事件414/418/419及pointer也正确。旧搜索记录保留，但双向关联API只接受当前pointer，这是正确安全边界。旧前端从seq0回放每条geo.search.updated，并直接GET payload.id；因此被替换的旧id正确404，safe将其泛化为“无法核验当前对话资源”。异步旧成功还可覆盖前端内存，未证明DB错误。create先发布QUEUED再set_geo_search也会短暂先事件后绑定。

## 实现

新geoSearchSync复用已有api.conversations(project_id)完整分页读取当前chat，事件只触发刷新，不采用事件payload.id。generation丢弃旧读取的成功/失败，dispose阻止卸载后更新，同一微任务批次合并刷新；初次恢复、搜索事件、关联后input.required/轮次变化、焦点重返与分页/选择/取消成功都重新核验。旧请求404仅允许再读pointer一次，确已替换才刷新，当前pointer同id真实404仍报错；不吞任意404，不放宽谱系。

GEO读取错误单独保存，成功核验只清这项，不清模型/运行错误。原其他资源safe行为不改。本补修不保证任意第三方网络或所有资源故障永不发生，目标是删除历史搜索被当作当前资源的确定性误报。

## 红绿与验证

- 首轮ChatWorkspace旧A/currentB测试真实失败：仍调用A；新同步器测试因模块不存在失败。
- 同步器6项：历史通知合并、迟到旧成功/失败、404替换重查、当前真实404、卸载后不回写。
- 组件新增3项：历史A/B只请求B；QUEUED先绑定/后input.required正常恢复；当前真实404显示且焦点后成功清除。原11项保留。两项最初断言“没有任何role=alert”误把正常NO_RESULTS提示当连接错误，修正为针对GEO读取错误，不改生产逻辑迁就测试。
- `npm test -- --run`：44 files / 149 passed / 10.08s。`npm run typecheck`通过。
- 独立Vite build通过，data/geo-restore-20261117/dist，最终agent-Dop0LUr1.js；源码没有后续生产变更。
- 首轮新增手机浏览器fixture忘展开“项目与对话”，定向和首次完整集合各1失败（不是业务错误）；加入实际导航步骤后定向3 passed/4.9s。最终`npm exec playwright test`：57 passed / 5原环境skip /36.8s。跳过真实hybrid/knowledge/wiki和public-matrix两尺寸，不称真实模型或R验收。
- 新浏览器1280/390：连续提交两次Mock搜索，再重载原chat两次，旧搜索GET计数始终0，只展示第二次查询，无连接banner；两截图已目视。原geo-search fixture现把searchRequested写入返回conversation，模拟真实已关联pointer，原下载/映射/审批测试通过。
- `uv run --offline ruff check .`通过（原不可读目录ACL warning），`uv run --offline mypy src`138 source files通过。纯前端未重跑Python/R计算测试。
- 当前任务`git diff --check`通过；全工作区diff check发现原renv空白，未修改或暂存用户文件。pre-commit --files和cached检查收尾记录见Git。

## 交付

精确文件见补修计划，9个文件独立提交。只静态部署即可，不需重启53764/launcher28836或结束用户WAITING_USER。统筹负责备份原dist、按manifest逐文件校验后静态发布，再原chat刷新/切换恢复只读亲验；本聊天停止写入等待现场结果。

产物：ignored data/geo-restore-20261117/{dist,browser/restore-1280.png,browser/restore-390.png,deployment-manifest.json}。保留此前SOURCE_CHANGED、间歇测试等待失败和Mock Planner限制，不能用本次前端测试代替真实LLM/统计质量验收。
