# Task47.3 聊天排队状态误报

## 现场依据

只读data/workbench.sqlite：最近3条原chat4509消息分别4–7ms开始，2.6–4.8秒完成，均COMPLETED；当前无QUEUED/RUNNING。仅记录id/状态/时间及事件类型，未导出消息内容或模型配置。后端Store._change_turn发turn.started，ChatWorkspace却只接input/terminal/run事件；因此submit返回QUEUED后，在实际RUNNING期间仍显示排队。

## 最小修复与红绿

仅将turn.started加入既有事件处理分支，调用api.turn读取权威当前状态。保留requestVersion防迟到submit QUEUED覆盖先到RUNNING；不直接把历史started当现在RUNNING，防旧聊天回放复活任务。后端、调度、API、模型行为均不变。

新增3个组件测试先全部失败，再最小1行修复后17组件测试通过。迟到POST Queue及历史Completed读取也通过。新增1280/390浏览器验证Mock请求QUEUED→started/RUNNING→completed及composer解锁；原GEO搜索恢复/导入审批保持。

## 本轮验证

- `npm test -- --run`：44 files /155 passed /6.66s；typecheck通过。
- 隔离构建data/queue-fix-20261118/dist共13文件，含Task63已发布UI，原shared dist未写。
- 定向浏览器5 passed/5.3s；完整浏览器59 passed /5原环境skip /46.9s。跳过真实hybrid/knowledge/wiki和public-matrix两尺寸，所有模型用Mock，不宣称新真实模型调用。
- 第一次沙箱定向测试已输出3失败但工具会话停滞，重跑受控本地环境同样3失败；随后旧会话中止，不当成功。最终测试为本轮新执行结果。
- 全仓Ruff尝试发现并发63.1新增test_model_connections.py第144行E501，保留其文件未修改；本任务无Python修改，不将他人lint失败归为通过。mypy141 source files通过；63.1后续自有E501已修复并独立全仓Ruff通过。
- 原renv SHA256仍A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。screenshots/为既有浏览器输出，留在未跟踪状态，不提交。

跨聊天发送协调初被自动审批拒绝（缺用户直接授权），没有绕过。用户随后在本聊天明确选择允许交接并协调上线，才发送两聊天协调。等待63.1 d777d36独立提交/发布后对方明确释放Git/current-state/静态窗口，未并发暂存或修改dist。mypy141通过；后续精确门禁/部署结果见补记。未写用户DB、未发送真实消息或启动R。


## 发布与现场验收

实现独立commit9a4f251，6文件适用pre-commit --files通过、cached检查通过；单次commit禁重复auto-hook避免stash原renv，实际门禁未跳过。63.1 d777d36先完成后端上线并明确释放窗口后，备份shared dist至ignored data/queue-fix-20261118/live/dist-before，先copy hash assets再原子替换HTML，保留旧assets，13产物本地及实际HTTP逐项SHA256一致。Agent HTML SHA256 `7f9d7bb0bbc20f63343bb55b78fcfd288ebc50f17354ac718e1e52324451c11a`，agent-BPzdPv3I.js；health200，uvicorn41636/launcher62264创建时间不变，无后端重启。

对实际8000新版静态执行同样两个宽窄屏生命周期用例，API全部被route fixture拦截，2 passed/2.6s。明确这是线上静态+Mock API状态验收，不是真实生成调用。另新Chrome headless直接只读打开原chat4509，1280/390都无.turn-status/资源错误、输入框可用、历史消息可见，阻断外网和所有非GET/HEAD请求，写请求0/外网0。首轮项目和chat同名“1”导致定位歧义并退出；限定project-title/project-chats后两尺寸通过，不是应用故障，不修改实际数据。证据live/{deployment.json,original-chat-evidence.json,original-1280.png,original-390.png}。

本次没向用户聊天发消息、取消任务、调用模型/R或改数据库；仅旧有记录GET。用户之后如真实容量满仍应看到排队；本修复只消除运行期间因漏started事件造成的过期标签。原renv/screenshot未提交，63.1/63/GEO等功能保留。
