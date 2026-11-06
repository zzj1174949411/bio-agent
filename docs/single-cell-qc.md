# 单细胞计数质控

工作台可以讨论单细胞、ATAC-seq、蛋白组等数据的分析思路。实际运行取决于当前安装里可用的工具。内置统计流程是双组 bulk DESeq2。单细胞计数质控可以通过这个本地 MCP 工具运行。

## 准备输入

选一个已经生成计数的 10x Gene Expression MEX 目录，例如 Cell Ranger 的 `filtered_feature_bc_matrix`。目录内需要 `matrix.mtx`、`features.tsv`、`barcodes.tsv`，每项也可用对应的 `.gz`。矩阵行是基因、列是条形码，数值是未归一化的非负整数。混合抗体计数、归一化矩阵及 H5AD 需要单独入口。[10x 的矩阵格式](https://www.10xgenomics.com/support/software/cell-ranger/latest/analysis/outputs/cr-outputs-mex-matrices)

输入限额是 20,000 个条形码、100,000 个特征和 3,000,000 个稀疏条目。每个组件压缩前后均限制在 128 MiB。坐标、重复条目、矩阵维度和计数都会核对。

## 在工作台连接

1. 在仓库目录运行 `uv run python -c "import sys; print(sys.executable)"`，复制输出的 Python 路径。
2. 在“设置 → MCP”添加 stdio 服务，名称可填“单细胞质控”。执行程序填上一步的路径，工作目录填仓库的绝对路径。
3. 参数按下面三行分别填入。把尖括号部分换成本机路径。

   ```text
   <仓库绝对路径>/examples/mcp/single_cell_qc_server.py
   --counts-dir
   <计数目录绝对路径>
   ```

4. 保存并连接。目录里应出现 `single_cell_counts_qc`。在聊天发送“用已连接的工具检查这个 10x 单细胞矩阵”，核对并批准调用卡。[MCP 配置说明](extensions.md)

工具只读取配置时选定的目录。聊天提供不了新的路径或命令。模型收到的是计数、检测基因数等汇总和输入哈希。线粒体比例按基因符号的 `MT-` 前缀估算，无法识别时返回空值。非空条形码用于线粒体比例的中位数，零计数条形码另计。需要确定过滤阈值、聚类、UMAP 或细胞注释时，应使用后续相应工具。[Scanpy 的 QC 指标说明](https://scanpy.readthedocs.io/en/stable/generated/scanpy.pp.calculate_qc_metrics.html)

## 公开数据验证

使用 10x 的 1k PBMC v3 官方 filtered feature-barcode 矩阵，保留其中的原始 UMI 计数。原归档 SHA-256 为 `9beae9e7852b2514b4449ecdc5d5a762445289dcfbe5ddb70a44866380b673ce`。读到 1,222 个条形码、33,538 个特征、9,235,144 个 UMI。每个条形码计数中位数为 6,628，检测基因数中位数为 1,919，非空条形码的线粒体比例中位数为 10.29%。使用 SciPy 独立复算核对全部指标。[10x 研究与矩阵下载](https://www.10xgenomics.com/datasets/1-k-pbm-cs-from-a-healthy-donor-v-3-chemistry-3-standard-3-0-0)
