run_proteomics <- function(plan) {
  version <- package("limma")
  raw <- table_file("abundances.txt")
  metadata <- table_file("metadata.txt")
  progress_step("qc")
  if (names(raw)[1L] != "protein_id" || !all(c("sample_id", plan$factor) %in% names(metadata))) {
    fail("RESEARCH_INPUT_INVALID")
  }
  proteins <- raw[[1L]]
  ids <- names(raw)[-1L]
  if (length(ids) < 4L || length(ids) > 200L || nrow(raw) < 3L || nrow(raw) > 80000L ||
      anyNA(proteins) || any(!nzchar(trimws(proteins))) || anyDuplicated(proteins) ||
      anyNA(metadata$sample_id) || anyDuplicated(metadata$sample_id) ||
      !setequal(ids, metadata$sample_id)) fail("RESEARCH_INPUT_INVALID")
  raw[-1L] <- lapply(raw[-1L], trimws)
  abundance <- vapply(ids, function(id) number_column(raw, id), numeric(nrow(raw)))
  if (any(is.infinite(abundance) | abundance < 0, na.rm = TRUE)) fail("RESEARCH_INPUT_INVALID")
  dimnames(abundance) <- list(proteins, ids)
  metadata <- metadata[match(ids, metadata$sample_id), , drop = FALSE]
  condition <- base::factor(metadata[[plan$factor]], levels = c(plan$denominator, plan$numerator))
  if (anyNA(condition) || min(table(condition)) < 2L) fail("RESEARCH_TWO_GROUPS_REQUIRED")
  missing <- is.na(abundance) | abundance == 0
  keep <- rowSums(missing) == 0L
  if (sum(keep) < 3L) fail("RESEARCH_TOO_FEW_PROTEINS")
  qc <- data.frame(sample_id = ids, group = condition,
                   missing = colSums(missing), missing_fraction = colMeans(missing))
  save_table(qc, "missingness.csv")
  plot_file("missingness.png", function() {
    graphics::par(mar = c(8, 4, 3, 1))
    graphics::barplot(100 * qc$missing_fraction, names.arg = ids, ylim = c(0, 100),
                      col = as.integer(condition) + 1L, ylab = "Missing abundance (%)",
                      las = 2, cex.names = min(1, 25 / length(ids)), main = "Sample missingness")
  })
  progress_step("normalize")
  expression <- log2(abundance[keep, , drop = FALSE])
  if (plan$normalization == "median") {
    medians <- apply(expression, 2L, stats::median)
    expression <- sweep(expression, 2L, medians - stats::median(medians), "-")
  }
  design <- stats::model.matrix(~condition)
  check_design(design)
  progress_step("fit")
  fit <- limma::eBayes(limma::lmFit(expression, design))
  table <- limma::topTable(fit, coef = 2L, number = Inf, sort.by = "none")
  result <- data.frame(feature_id = rownames(table), log2FoldChange = table$logFC,
                       log_abundance = table$AveExpr, statistic = table$t,
                       pvalue = table$P.Value, padj = table$adj.P.Val)
  result <- result[order(result$padj, result$feature_id), , drop = FALSE]
  significant <- is.finite(result$padj) & result$padj <= plan$alpha
  progress_step("export")
  save_table(result, "differential.csv")
  save_table(result[significant, , drop = FALSE], "significant.csv")
  save_table(plot_pca(expression, condition, "pca.png", "Log2 abundance PCA"), "pca.csv")
  plot_file("volcano.png", function() {
    graphics::plot(result$log2FoldChange, -log10(pmax(result$pvalue, .Machine$double.xmin)),
                   col = ifelse(significant, "firebrick", "grey55"), pch = 16, cex = 0.5,
                   xlab = "log2 fold change", ylab = "-log10(p value)", main = "limma")
  })
  list(method = "limma moderated two-group t test",
       comparison = paste(plan$numerator, "relative to", plan$denominator),
       samples = length(ids), alpha = plan$alpha, input_proteins = length(proteins),
       tested_proteins = sum(keep), excluded_proteins = sum(!keep),
       significant = sum(significant),
       normalization = if (plan$normalization == "median") {
         "Log2, per-sample median alignment to the median of sample medians (complete proteins)"
       } else "Log2, no between-sample normalization",
       missingness_policy = paste(
         "Zeros, blanks and NA are missing; sample rates use all input proteins.",
         "Only proteins observed in every sample enter normalization, PCA and differential tests.",
         "No imputation; BH adjustment across tested proteins."
       ), software = list(limma = version))
}
