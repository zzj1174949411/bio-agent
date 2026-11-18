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
