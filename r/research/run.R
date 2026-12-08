# This fixed entrypoint consumes only server-created files in its attempt directory.
fail <- function(code) stop(code, call. = FALSE)
progress_step <- function(step) {
  if (!file.exists("progress-plan.json")) return(invisible(NULL))
  planned <- jsonlite::fromJSON("progress-plan.json")
  events <- if (file.exists("progress.jsonl")) readLines("progress.jsonl", warn = FALSE) else character()
  if (length(events) && identical(jsonlite::fromJSON(tail(events, 1L))$step, step)) {
    return(invisible(NULL))
  }
  next_index <- length(events) + 1L
  if (next_index > length(planned) || !identical(planned[[next_index]], step)) {
    fail("RESEARCH_PROGRESS_INVALID")
  }
  event <- list(step = step, at = format(Sys.time(), "%Y-%m-%dT%H:%M:%OS6Z", tz = "UTC"))
  cat(paste0(jsonlite::toJSON(event, auto_unbox = TRUE), "\n"),
      file = "progress.jsonl", append = TRUE)
}
package <- function(name) {
  if (!requireNamespace(name, quietly = TRUE)) fail("RESEARCH_PACKAGE_MISSING")
  as.character(utils::packageVersion(name))
}
table_file <- function(name) {
  header <- readLines(name, n = 1L, warn = FALSE)
  if (!length(header)) fail("RESEARCH_INPUT_INVALID")
  delim <- if (grepl("\t", header, fixed = TRUE)) "\t" else ","
  value <- utils::read.table(name, header = TRUE, sep = delim, check.names = FALSE,
                            stringsAsFactors = FALSE, quote = "\"",
                            comment.char = "", colClasses = "character", row.names = NULL)
  if (!nrow(value) || anyDuplicated(names(value))) fail("RESEARCH_INPUT_INVALID")
  value
}
save_table <- function(value, path) {
  utils::write.csv(value, path, row.names = FALSE, na = "")
}
plot_file <- function(name, draw) {
  grDevices::png(name, width = 1200, height = 900, res = 150)
  tryCatch(draw(), finally = grDevices::dev.off())
}
plot_pca <- function(expression, condition, file, title) {
  if (!any(apply(expression, 1L, stats::var) > 0)) fail("RESEARCH_NO_VARIATION")
  scores <- stats::prcomp(t(expression), rank. = 2)$x[, 1:2, drop = FALSE]
  colors <- as.integer(condition)
  plot_file(file, function() {
    graphics::plot(scores, col = colors, pch = 19, main = title)
    graphics::legend("topright", legend = levels(condition), col = seq_along(levels(condition)),
                     pch = 19, bty = "n")
  })
  data.frame(sample_id = rownames(scores), plot_group = condition, scores)
}
read_sets <- function() {
  rows <- readLines("gene_sets.gmt", n = 10001L, warn = FALSE)
  if (!length(rows) || length(rows) > 10000L) fail("RESEARCH_GMT_INVALID")
  columns <- strsplit(rows, "\t", fixed = TRUE)
  if (any(lengths(columns) < 3L)) fail("RESEARCH_GMT_INVALID")
  names <- vapply(columns, function(x) trimws(x[[1L]]), character(1L))
  if (any(!nzchar(names)) || anyDuplicated(names)) fail("RESEARCH_GMT_INVALID")
  sets <- lapply(columns, function(x) unique(trimws(x[-c(1L, 2L)])))
  stats::setNames(sets, names)
}
number_column <- function(df, name) {
  if (!name %in% names(df)) fail("RESEARCH_INPUT_INVALID")
  text <- df[[name]]
  value <- suppressWarnings(as.numeric(text))
  if (any(is.na(value) & !is.na(text) & nzchar(text) & text != "NA")) {
    fail("RESEARCH_INPUT_INVALID")
  }
  value
}
run_pathways <- function(results, alpha, standalone = FALSE) {
  if (standalone) progress_step("qc")
  if (!"feature_id" %in% names(results)) fail("RESEARCH_INPUT_INVALID")
  genes <- results$feature_id
  fold <- number_column(results, "log2FoldChange")
  adjusted <- number_column(results, "padj")
  if (anyNA(genes) || any(!nzchar(genes)) || anyDuplicated(genes) ||
      any(is.infinite(fold)) || any(is.infinite(adjusted)) ||
      any(adjusted < 0 | adjusted > 1, na.rm = TRUE)) fail("RESEARCH_INPUT_INVALID")
  eligible <- is.finite(fold) & is.finite(adjusted)
  universe <- genes[eligible]
  sets <- lapply(read_sets(), intersect, y = universe)
  sets <- sets[lengths(sets) >= 3L]
  if (!length(sets)) fail("RESEARCH_NO_MATCHING_GENE_SETS")
  progress_step("pathways")
  results_by_direction <- lapply(c("up", "down"), function(direction) {
    query <- genes[eligible & adjusted <= alpha & if (direction == "up") fold > 0 else fold < 0]
    size <- lengths(sets)
    hits <- lengths(lapply(sets, intersect, y = query))
    p <- stats::phyper(hits - 1L, size, length(universe) - size, length(query),
                      lower.tail = FALSE)
    data.frame(pathway = names(sets), direction = direction, pathway_size = size,
               universe = length(universe), query_size = length(query), overlap = hits,
               pvalue = p, padj = stats::p.adjust(p, method = "BH"),
               genes = vapply(sets, function(x) paste(intersect(x, query), collapse = ";"),
                              character(1L)), row.names = NULL)
  })
  output <- do.call(rbind, results_by_direction)
  output <- output[order(output$padj, -output$overlap, output$pathway), , drop = FALSE]
  if (standalone) progress_step("export")
  save_table(output, "pathways.csv")
  top <- utils::head(output, 12L)
  plot_file("pathways.png", function() {
    graphics::par(mar = c(9, 4, 3, 1))
    graphics::barplot(-log10(pmax(top$padj, .Machine$double.xmin)),
                      names.arg = substr(paste(top$pathway, top$direction), 1L, 26L), las = 2,
                      ylab = "-log10(FDR)", main = "Gene set over-representation")
  })
  list(universe = length(universe), pathways = length(sets),
       pathway_hits = sum(output$padj <= alpha))
}
count_inputs <- function(factor) {
  raw <- table_file("counts.txt")
  metadata <- table_file("metadata.txt")
  if (!all(c("sample_id", factor) %in% names(metadata))) {
    fail("RESEARCH_INPUT_INVALID")
  }
  genes <- raw[[1L]]
  ids <- names(raw)[-1L]
  if (length(ids) < 4L || nrow(raw) > 80000L || length(ids) > 200L ||
      anyNA(genes) || any(!nzchar(genes)) || anyDuplicated(genes) ||
      anyNA(metadata$sample_id) || anyDuplicated(metadata$sample_id) ||
      !setequal(ids, metadata$sample_id)) fail("RESEARCH_INPUT_INVALID")
  counts <- vapply(raw[-1L], function(x) suppressWarnings(as.numeric(x)), numeric(nrow(raw)))
  if (any(!is.finite(counts)) || any(counts < 0) || any(counts != floor(counts)) ||
      any(counts > .Machine$integer.max) || any(colSums(counts) == 0)) {
    fail("RESEARCH_COUNTS_REQUIRED")
  }
  rownames(counts) <- genes
  list(counts = counts, metadata = metadata[match(ids, metadata$sample_id), , drop = FALSE])
}
batch_factor <- function(metadata, column) {
  if (!column %in% names(metadata)) fail("RESEARCH_BATCH_MISSING")
  values <- metadata[[column]]
  if (anyNA(values) || any(!nzchar(values))) fail("RESEARCH_BATCH_MISSING")
  batch <- base::factor(values)
  if (nlevels(batch) < 2L) fail("RESEARCH_BATCH_MISSING")
  batch
}
check_design <- function(design) {
  if (qr(design)$rank != ncol(design) || nrow(design) <= ncol(design)) {
    fail("RESEARCH_CONFOUNDED_DESIGN")
  }
}
batch_outputs <- function(expression, batch, contrast, colors, track = FALSE) {
  corrected <- limma::removeBatchEffect(expression, batch = batch, design = contrast)
  if (track) progress_step("export")
  save_table(data.frame(feature_id = rownames(corrected), corrected, check.names = FALSE),
             "batch_corrected_logcpm.csv")
  save_table(plot_pca(corrected, colors, "pca_batch_corrected.png", "Batch-adjusted PCA"),
             "pca_batch_corrected.csv")
}
run_batch <- function(plan) {
  versions <- list(edgeR = package("edgeR"), limma = package("limma"))
  input <- count_inputs(plan$factor)
  progress_step("qc")
  counts <- input$counts
  batch <- batch_factor(input$metadata, plan$batch)
  if (is.null(plan$factor)) {
    contrast <- matrix(1, nrow = length(batch))
    check_design(stats::model.matrix(~batch))
  } else {
    group <- base::factor(input$metadata[[plan$factor]])
    if (anyNA(group) || any(!nzchar(as.character(group))) || nlevels(group) < 2L) {
      fail("RESEARCH_INPUT_INVALID")
    }
    contrast <- stats::model.matrix(~group)
    check_design(stats::model.matrix(~batch + group))
  }
  retained <- rowSums(counts) > 0
  if (sum(retained) < 3L) fail("RESEARCH_TOO_FEW_GENES")
  progress_step("normalize")
  dge <- edgeR::normLibSizes(edgeR::DGEList(counts = counts[retained, , drop = FALSE]))
  expression <- edgeR::cpm(dge, log = TRUE, prior.count = 2)
  save_table(plot_pca(expression, batch, "pca.png", "TMM log-CPM PCA by batch"), "pca.csv")
  progress_step("batch")
  batch_outputs(expression, batch, contrast, batch, track = TRUE)
  list(method = "limma batch correction", samples = ncol(counts), input_genes = nrow(counts),
       retained_genes = sum(retained), batch = plan$batch, batches = nlevels(batch),
       preserved_group = if (is.null(plan$factor)) NA_character_ else plan$factor,
       normalization = "TMM", software = versions)
}
run_bulk <- function(plan) {
  versions <- list(edgeR = package("edgeR"), limma = package("limma"),
                   statmod = package("statmod"))
  input <- count_inputs(plan$factor)
  progress_step("qc")
  counts <- input$counts
  metadata <- input$metadata
  condition <- base::factor(metadata[[plan$factor]], levels = c(plan$denominator, plan$numerator))
  if (anyNA(condition) || min(table(condition)) < 2L) fail("RESEARCH_TWO_GROUPS_REQUIRED")
  contrast <- stats::model.matrix(~condition)
  batch <- NULL
  design <- contrast
  if (!is.null(plan$batch)) {
    batch <- batch_factor(metadata, plan$batch)
    design <- stats::model.matrix(~batch + condition)
  }
  check_design(design)

  progress_step("normalize")
  dge <- edgeR::DGEList(counts = counts, group = condition)
  keep <- edgeR::filterByExpr(dge, design = design)
  if (sum(keep) < 3L) fail("RESEARCH_TOO_FEW_GENES")
  dge <- edgeR::normLibSizes(dge[keep, , keep.lib.sizes = FALSE], method = "TMM")
  log_expression <- edgeR::cpm(dge, log = TRUE, prior.count = 2)
  coefficient <- ncol(design)
  progress_step("fit")
  if (plan$kind == "edger") {
    dge <- edgeR::estimateDisp(dge, design, robust = TRUE)
    fit <- edgeR::glmQLFit(dge, design, robust = TRUE)
    tested <- edgeR::glmQLFTest(fit, coef = coefficient)
    table <- edgeR::topTags(tested, n = Inf, sort.by = "none")$table
    bulk_result <- data.frame(
      feature_id = rownames(table), log2FoldChange = table$logFC,
      log_abundance = table$logCPM, statistic = table$F,
      pvalue = table$PValue, padj = table$FDR
    )
  } else {
    voom <- limma::voom(dge, design, plot = FALSE)
    fit <- limma::eBayes(limma::lmFit(voom, design), robust = TRUE)
    table <- limma::topTable(fit, coef = coefficient, number = Inf, sort.by = "none")
    bulk_result <- data.frame(
      feature_id = rownames(table), log2FoldChange = table$logFC,
      log_abundance = table$AveExpr, statistic = table$t,
      pvalue = table$P.Value, padj = table$adj.P.Val
    )
  }
  bulk_result <- bulk_result[order(bulk_result$padj, bulk_result$feature_id), , drop = FALSE]
  progress_step("export")
  save_table(bulk_result, "differential.csv")
  save_table(bulk_result[!is.na(bulk_result$padj) & bulk_result$padj <= plan$alpha, ],
             "significant.csv")
  save_table(plot_pca(log_expression, condition, "pca.png", "TMM log-CPM PCA"), "pca.csv")
  if (!is.null(batch)) batch_outputs(log_expression, batch, contrast, condition)
  plot_file("volcano.png", function() {
    graphics::plot(bulk_result$log2FoldChange,
                   -log10(pmax(bulk_result$pvalue, .Machine$double.xmin)),
                   col = ifelse(bulk_result$padj <= plan$alpha, "firebrick", "grey55"),
                   pch = 16, cex = 0.5, xlab = "log2 fold change",
                   ylab = "-log10(p value)", main = plan$kind)
  })
  summary <- list(
    method = plan$kind, comparison = paste(plan$numerator, "relative to", plan$denominator),
    batch = if (is.null(plan$batch)) NA_character_ else plan$batch,
    alpha = plan$alpha, samples = ncol(counts),
    input_genes = nrow(counts), tested_genes = nrow(bulk_result),
    normalization = "TMM", filtering = "filterByExpr",
    significant = sum(bulk_result$padj <= plan$alpha, na.rm = TRUE),
    significant_up = sum(bulk_result$padj <= plan$alpha & bulk_result$log2FoldChange > 0,
                         na.rm = TRUE),
    significant_down = sum(bulk_result$padj <= plan$alpha & bulk_result$log2FoldChange < 0,
                           na.rm = TRUE),
    software = versions
  )
  if (file.exists("gene_sets.gmt")) {
    summary$enrichment <- run_pathways(bulk_result, plan$alpha)
  }
  summary
}
open_maybe_gzip <- function(name, mode = "rt") {
  signature <- readBin(name, "raw", n = 2L)
  if (identical(signature, as.raw(c(31, 139)))) gzfile(name, mode) else file(name, mode)
}
read_mex <- function() {
  connection <- open_maybe_gzip("matrix.mtx")
  on.exit(close(connection))
  banner <- readLines(connection, n = 1L)
  if (!length(banner) ||
      !grepl("^%%MatrixMarket matrix coordinate (integer|real) general$", banner)) {
    fail("RESEARCH_MEX_INVALID")
  }
  dimensions <- character()
  for (i in seq_len(100L)) {
    dimensions <- readLines(connection, n = 1L)
    if (!length(dimensions) || !startsWith(dimensions, "%")) break
  }
  limits <- suppressWarnings(as.numeric(strsplit(trimws(dimensions), "\\s+")[[1L]]))
  if (length(limits) != 3L || any(!is.finite(limits)) || any(limits <= 0) ||
      any(limits != floor(limits)) ||
      limits[1L] > 65000 || limits[2L] > 12000 || limits[3L] > 15000000) {
    fail("RESEARCH_MEX_LIMIT")
  }
  read_lines <- function(name, maximum) {
    channel <- open_maybe_gzip(name)
    on.exit(close(channel))
    readLines(channel, n = maximum + 1L, warn = FALSE)
  }
  features <- strsplit(read_lines("features.tsv", limits[1L]), "\t", fixed = TRUE)
  barcodes <- read_lines("barcodes.tsv", limits[2L])
  if (length(features) != limits[1L] || length(barcodes) != limits[2L] ||
      any(lengths(features) < 2L) || any(!nzchar(barcodes)) || anyDuplicated(barcodes)) {
    fail("RESEARCH_MEX_INVALID")
  }
  channel <- open_maybe_gzip("matrix.mtx")
  on.exit(close(channel), add = TRUE)
  counts <- methods::as(Matrix::readMM(channel), "CsparseMatrix")
  if (!identical(as.numeric(dim(counts)), limits[1:2]) ||
      any(!is.finite(counts@x)) || any(counts@x < 0) || any(counts@x != floor(counts@x))) {
    fail("RESEARCH_COUNTS_REQUIRED")
  }
  feature_id <- vapply(features, function(x) x[[1L]], character(1L))
  symbols <- vapply(features, function(x) x[[2L]], character(1L))
  feature_type <- vapply(features, function(x) if (length(x) >= 3L) x[[3L]] else
    "Gene Expression", character(1L))
  selected <- feature_type == "Gene Expression"
  if (sum(selected) < 10L || anyDuplicated(feature_id[selected]) ||
      any(!nzchar(feature_id[selected])) || any(!nzchar(symbols[selected]))) {
    fail("RESEARCH_MEX_INVALID")
  }
  counts <- counts[selected, , drop = FALSE]
  rownames(counts) <- make.unique(gsub("_", "-", symbols[selected], fixed = TRUE))
  colnames(counts) <- barcodes
  list(matrix = counts, ids = feature_id[selected], symbols = symbols[selected])
}
run_scrna <- function(plan) {
  versions <- list(Seurat = package("Seurat"), Matrix = package("Matrix"),
                   uwot = package("uwot"), igraph = package("igraph"))
  input <- read_mex()
  progress_step("qc")
  counts <- input$matrix
  totals <- Matrix::colSums(counts)
  genes <- Matrix::colSums(counts > 0)
  mito <- grepl("^MT-", input$symbols, ignore.case = TRUE)
  fraction <- if (any(mito)) 100 * Matrix::colSums(counts[mito, , drop = FALSE]) /
    pmax(totals, 1) else rep(NA_real_, length(totals))
  keep <- totals > 0 & genes >= plan$min_genes & (is.na(fraction) | fraction <= plan$max_mito_pct)
  if (sum(keep) < 30L) fail("RESEARCH_TOO_FEW_CELLS")
  qc <- data.frame(cell_id = colnames(counts), total = totals, genes = genes,
                   mito_pct = fraction, retained = keep)
  save_table(qc, "qc.csv")
  plot_file("qc.png", function() {
    graphics::par(mfrow = c(1, 2))
    graphics::hist(log10(totals + 1), main = "Library size", xlab = "log10 counts + 1")
    graphics::hist(genes, main = "Detected genes", xlab = "genes per cell")
  })
  progress_step("normalize")
  object <- Seurat::CreateSeuratObject(counts = counts[, keep, drop = FALSE])
  object <- Seurat::NormalizeData(object, verbose = FALSE)
  object <- Seurat::FindVariableFeatures(object, nfeatures = 2000L, verbose = FALSE)
  features <- Seurat::VariableFeatures(object)
  components <- min(25L, length(features) - 1L, sum(keep) - 1L)
  if (components < 3L) fail("RESEARCH_NO_VARIATION")
  progress_step("pca")
  object <- Seurat::ScaleData(object, features = features, verbose = FALSE)
  object <- Seurat::RunPCA(object, features = features, npcs = components,
                           seed.use = plan$seed, verbose = FALSE)
  progress_step("neighbors")
  object <- Seurat::FindNeighbors(object, dims = seq_len(components),
                                  k.param = 15L, verbose = FALSE)
  object <- Seurat::FindClusters(object, resolution = plan$resolution, algorithm = 1L,
                                 random.seed = plan$seed, verbose = FALSE)
  progress_step("umap")
  object <- Seurat::RunUMAP(object, dims = seq_len(components), seed.use = plan$seed,
                            n.neighbors = min(30L, sum(keep) - 1L), verbose = FALSE)
  embedding <- Seurat::Embeddings(object, "umap")
  cluster <- Seurat::Idents(object)
  labels <- data.frame(cell_id = names(cluster), cluster = as.character(cluster),
                       umap_1 = embedding[, 1L], umap_2 = embedding[, 2L])
  save_table(labels, "clusters.csv")
  save_table(data.frame(cell_id = names(cluster), Seurat::Embeddings(object, "pca")), "pca.csv")
  save_table(data.frame(feature_id = input$ids, symbol = input$symbols, row_name = rownames(counts),
                        highly_variable = rownames(counts) %in% features), "features.csv")
  plot_file("umap.png", function() {
    graphics::plot(embedding, col = as.integer(cluster), pch = 19, cex = 0.55,
                   xlab = "UMAP 1", ylab = "UMAP 2", main = "Single-cell clusters")
    graphics::legend("topright", legend = levels(cluster), col = seq_along(levels(cluster)),
                     pch = 19, bty = "n")
  })
  progress_step("markers")
  markers <- data.frame(gene = character(), cluster = character(), p_val_adj = numeric())
  if (length(levels(cluster)) > 1L) {
    hits <- Seurat::FindAllMarkers(object, test.use = "wilcox", only.pos = TRUE,
                                  min.pct = 0.1, logfc.threshold = 0.25,
                                  return.thresh = 1, verbose = FALSE)
    if (nrow(hits)) markers <- hits
  }
  save_table(markers, "markers.csv")
  if (file.exists("gene_sets.gmt")) {
    progress_step("annotations")
    signatures <- read_sets()
    normalized <- Seurat::GetAssayData(object, assay = "RNA", layer = "data")
    rows <- lapply(signatures, function(genes) {
      unique(rownames(counts)[input$ids %in% genes | input$symbols %in% genes])
    })
    rows <- rows[lengths(rows) >= 3L]
    if (!length(rows)) fail("RESEARCH_NO_MATCHING_GENE_SETS")
    annotation <- do.call(rbind, lapply(names(rows), function(label) {
      matched <- rows[[label]]
      scores <- Matrix::colMeans(normalized[matched, , drop = FALSE])
      group_means <- tapply(scores, cluster, mean)
      data.frame(cluster = names(group_means), reference_label = label,
                 matched_genes = length(matched), score = as.numeric(group_means))
    }))
    annotation <- annotation[order(annotation$cluster, -annotation$score,
                                    annotation$reference_label), , drop = FALSE]
    annotation$candidate <- !duplicated(annotation$cluster)
    save_table(annotation, "signature_scores.csv")
  }
  progress_step("export")
  saveRDS(object, "cells.rds")
  list(method = "Seurat", input_cells = ncol(counts), retained_cells = sum(keep),
       clusters = length(levels(cluster)), input_genes = nrow(counts), marker_rows = nrow(markers),
       min_genes = plan$min_genes, max_mito_pct = plan$max_mito_pct,
       mitochondrial_genes_found = sum(mito), resolution = plan$resolution,
       seed = plan$seed, software = versions)
}

tryCatch({
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) != 1L || basename(args[[1L]]) != "parameters.json") {
    fail("RESEARCH_INPUT_INVALID")
  }
  package("jsonlite")
  plan <- jsonlite::fromJSON(args[[1L]])
  modules <- c(spatial = "spatial.R", proteomics = "proteomics.R", genome = "genome.R",
               paper = "paper-law-v2.R")
  if (plan$kind %in% names(modules)) {
    entry <- sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE))
    stopifnot(length(entry) == 1L)
    source(file.path(dirname(entry), modules[[plan$kind]]), local = TRUE)
  }
  set.seed(plan$seed)
  progress_step("load")
  summary <- switch(plan$kind,
                    edger = run_bulk(plan),
                    "limma-voom" = run_bulk(plan),
                    batch = run_batch(plan),
                    pathway = c(list(method = "hypergeometric ORA", alpha = plan$alpha),
                                run_pathways(table_file("statistics.txt"), plan$alpha,
                                             standalone = TRUE)),
                    scrna = run_scrna(plan),
                    spatial = run_spatial(plan),
                    proteomics = run_proteomics(plan),
                    genome = run_genome(plan),
                    paper = if (identical(plan$paper_id, "law-rnaseq123-v2")) run_paper_law() else
                      fail("RESEARCH_PAPER_UNKNOWN"),
                    fail("RESEARCH_INPUT_INVALID"))
  progress_step("environment")
  summary$R <- paste(R.version$major, R.version$minor, sep = ".")
  jsonlite::write_json(summary, "analysis_summary.json", auto_unbox = TRUE, pretty = TRUE,
                       na = "null")
  writeLines(capture.output(utils::sessionInfo()), "session_info.txt")
}, error = function(error) {
  message_text <- conditionMessage(error)
  if (grepl("^RESEARCH_[A-Z_]+$", message_text)) cat(message_text, "\n", file = stderr())
  else cat("RESEARCH_R_FAILED\n", message_text, "\n", file = stderr())
  quit(save = "no", status = 1L)
})
