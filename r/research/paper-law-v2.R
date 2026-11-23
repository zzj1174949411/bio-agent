# Fixed implementation of Law et al. v2, beginning at deposited gene counts.
law_distribution <- function(expression, file, title, colors, type) {
  if (type == "density") {
    curves <- lapply(seq_len(ncol(expression)), function(i) stats::density(expression[, i]))
    plot_file(file, function() {
      graphics::plot(curves[[1L]], col = colors[1L], lwd = 2, ylim = c(0, .21),
                     main = title, xlab = "Log-CPM")
      graphics::abline(v = 0, lty = 3)
      for (i in seq_along(curves)[-1L]) graphics::lines(curves[[i]], col = colors[i], lwd = 2)
      graphics::legend("topright", colnames(expression), col = colors, lty = 1, bty = "n", cex = .65)
    })
    return(do.call(rbind, lapply(seq_along(curves), function(i) {
      data.frame(sample = colnames(expression)[i], log_cpm = curves[[i]]$x,
                 density = curves[[i]]$y)
    })))
  }
  plot_file(file, function() {
    graphics::par(mar = c(7, 4, 3, 1))
    graphics::boxplot(expression, col = colors, las = 2, main = title, ylab = "Log-CPM")
  })
  quantiles <- t(apply(expression, 2L, stats::quantile, probs = seq(0, 1, .25)))
  data.frame(sample = colnames(expression), quantiles, check.names = FALSE)
}
law_mds_margin <- function(coordinates, labels) {
  distances <- as.matrix(stats::dist(coordinates))
  within <- outer(labels, labels, "==")
  mean(distances[!within]) / mean(distances[within & upper.tri(distances)])
}
law_mds <- function(expression, metadata, static) {
  fit <- limma::plotMDS(expression, top = 500L, gene.selection = "pairwise", plot = FALSE)
  values <- fit$eigen.values
  positive <- values > 0
  variance <- numeric(length(values))
  variance[positive] <- values[positive] / sum(values[positive])
  coordinates <- sweep(fit$eigen.vectors, 2L, sqrt(pmax(values, 0)), "*")
  colnames(coordinates) <- paste0("dim", seq_len(ncol(coordinates)))
  dimensions <- data.frame(dimension = seq_along(values), eigenvalue = values, proportion = variance)
  sample_scores <- data.frame(metadata, coordinates, check.names = FALSE)
  if (!static) {
    save_table(sample_scores, "mds-coordinates.csv")
    save_table(dimensions, "mds-dimensions.csv")
    return(list(scores = sample_scores, dimensions = dimensions))
  }
  save_table(sample_scores, "mds-static-coordinates.csv")
  draw <- function(dims, labels, colors, file, title) {
    plot_file(file, function() {
      axis_label <- sprintf("Leading logFC dim %s (%.1f%%)", dims, 100 * variance[dims])
      x <- coordinates[, dims[1L]]
      y <- coordinates[, dims[2L]]
      graphics::plot(x, y, type = "n", xlab = axis_label[1L], ylab = axis_label[2L], main = title,
                     xlim = extendrange(x, f = .13), ylim = extendrange(y, f = .13))
      graphics::text(x, y, labels = labels, col = colors[as.integer(labels)])
    })
  }
  draw(1:2, metadata$group, RColorBrewer::brewer.pal(3L, "Set1"), "figure-3a.png", "3A - Cell groups")
  draw(3:4, metadata$lane, RColorBrewer::brewer.pal(3L, "Set2"), "figure-3b.png", "3B - Sequencing lanes")
  list(scores = sample_scores, dimensions = dimensions,
       group_margin = law_mds_margin(coordinates[, 1:2], metadata$group),
       lane_margin = law_mds_margin(coordinates[, 3L, drop = FALSE], metadata$lane))
}
law_fit <- function(counts, metadata, annotation) {
  progress_step("figure4")
  design <- stats::model.matrix(~0 + group + lane, data = metadata)
  colnames(design) <- sub("^group", "", colnames(design))
  contrasts <- limma::makeContrasts(BasalvsLP = Basal - LP, BasalvsML = Basal - ML,
                                    LPvsML = LP - ML, levels = design)
  save_table(data.frame(sample = metadata$sample_id, design), "design.csv")
  save_table(data.frame(term = rownames(contrasts), contrasts), "contrasts.csv")
  # New limma defaults to an adaptive span; the paper used a fixed 0.5.
  voom <- plot_file("figure-4a.png", function() limma::voom(
    counts, design, span = .5, adaptive.span = FALSE, plot = TRUE, save.plot = TRUE))
  fit <- limma::contrasts.fit(limma::lmFit(voom, design), contrasts)
  ebayes <- limma::eBayes(fit)
  treat <- limma::treat(fit, lfc = 1)
  decisions <- limma::decideTests(treat, method = "separate", adjust.method = "BH", p.value = .05)
  bayes_calls <- limma::decideTests(ebayes, method = "separate", adjust.method = "BH", p.value = .05)
  plot_file("figure-4b.png", function() limma::plotSA(ebayes))
  progress_step("figure5")
  plot_file("figure-5.png", function() limma::vennDiagram(decisions[, 1:2],
            circle.col = c("turquoise", "salmon")))
  overlap <- c(sum(decisions[, 1L] != 0 & decisions[, 2L] == 0),
               sum(decisions[, 1L] == 0 & decisions[, 2L] != 0),
               sum(decisions[, 1L] != 0 & decisions[, 2L] != 0),
               sum(decisions[, 1L] == 0 & decisions[, 2L] == 0))
  save_table(data.frame(region = c("BasalvsLP only", "BasalvsML only", "Both", "Neither"),
                        genes = overlap), "venn.csv")
  save_table(data.frame(feature_id = rownames(voom$E), voom$E), "voom-expression.csv")
  save_table(data.frame(feature_id = rownames(voom$E), setNames(as.data.frame(voom$weights),
                        colnames(voom$E))), "voom-weights.csv")
  save_table(data.frame(log_mean_count = voom$voom.xy$x, sqrt_sd = voom$voom.xy$y),
             "voom-trend-observations.csv")
  save_table(data.frame(log_mean_count = voom$voom.line$x, sqrt_sd = voom$voom.line$y),
             "voom-trend-fit.csv")
  save_table(data.frame(feature_id = rownames(voom$E), log_cpm = ebayes$Amean,
                        log2_sigma = log2(ebayes$sigma)), "residual-variance.csv")
  stats_table <- do.call(rbind, lapply(seq_len(ncol(contrasts)), function(i) {
    ordered <- limma::topTreat(treat, coef = i, n = Inf, sort.by = "p")
    id <- rownames(ordered)
    data.frame(feature_id = id, symbol = annotation$symbol[match(id, annotation$feature_id)],
               chromosome = annotation$chromosome[match(id, annotation$feature_id)],
               contrast = colnames(contrasts)[i], logFC = ordered$logFC,
               AveExpr = ordered$AveExpr, t = ordered$t, PValue = ordered$P.Value,
               FDR = ordered$adj.P.Val, decision = as.integer(decisions[id, i]),
               ebayes_t = ebayes$t[id, i], ebayes_pvalue = ebayes$p.value[id, i],
               ebayes_fdr = stats::p.adjust(ebayes$p.value[, i], "BH")[match(id, rownames(ebayes))])
  }))
  call_summary <- data.frame(
    decision = rep(c("down", "unchanged", "up"), 2),
    test = rep(c("eBayes", "TREAT"), each = 3L),
    rbind(unclass(summary(bayes_calls)), unclass(summary(decisions)))
  )
  save_table(stats_table, "differential.csv")
  save_table(call_summary, "de-summary.csv")
  list(voom = voom, ebayes = ebayes, treat = treat, design = design, contrasts = contrasts,
       decisions = decisions, de = stats_table, overlap = overlap,
       ebayes_n = as.vector(summary(bayes_calls)), treat_n = as.vector(summary(decisions)))
}
law_md <- function(model, counts, metadata) {
  all <- model$de[model$de$contrast == "BasalvsLP", ]
  sample_values <- edgeR::cpm(counts$counts, log = TRUE, prior.count = .25)
  selected <- all[match(c("12759", "74148", "76779"), all$feature_id), , drop = FALSE]
  clu <- sample_values["12759", ]
  save_table(data.frame(feature_id = rownames(sample_values), sample_values), "md-expression.csv")
  save_table(selected, "figure-6-table.csv")
  plot_file("figure-6a.png", function() {
    limma::plotMD(model$treat, column = 1L, status = model$decisions[, 1L],
                  main = "6A - Basal vs LP (Entrez 12759 selected)")
    graphics::points(selected$AveExpr[1L], selected$logFC[1L], pch = 21, cex = 1.6, lwd = 1.7)
    graphics::text(selected$AveExpr[1L], selected$logFC[1L], "Clu", pos = 2L)
  })
  # Sample order and grouping follow the linked paper plot.
  group <- factor(metadata$group, levels = c("LP", "ML", "Basal"))
  plot_file("figure-6b.png", function() {
    graphics::plot(jitter(as.integer(group), amount = .11), clu, xaxt = "n", xlim = c(.6, 3.4),
                   pch = 19, col = c("#377eb8", "#4daf4a", "#e41a1c")[as.integer(group)],
                   main = "6B - Clu (12759)", xlab = "Group", ylab = "Sample log-CPM")
    graphics::axis(1L, 1:3, levels(group))
  })
  plot_file("figure-6c.png", function() {
    graphics::plot.new()
    graphics::title("6C - Annotation search: Clu")
    rows <- rbind(c("Entrez ID", "Symbol", "Chromosome", "log-CPM", "logFC", "BH FDR"),
                  cbind(selected$feature_id, selected$symbol, selected$chromosome,
                        sprintf("%.2f", selected$AveExpr), sprintf("%.6f", selected$logFC),
                        format(selected$FDR, scientific = TRUE, digits = 4)))
    for (i in seq_len(nrow(rows))) {
      graphics::text(seq(.07, .91, length.out = ncol(rows)), .92 - i * .15,
                     rows[i, ], font = if (i == 1L) 2L else 1L, cex = .8)
    }
  })
  positions <- match(all$feature_id, rownames(sample_values))
  list(rows = all[c("feature_id", "symbol", "chromosome", "AveExpr", "logFC", "PValue",
                   "FDR", "decision")],
       expression = unname(sample_values[positions, , drop = FALSE]), selected = selected,
       raw_counts = unname(counts$counts[positions, , drop = FALSE]), clu = unname(clu))
}
law_heatmap <- function(model, metadata, annotation) {
  ranked <- model$de$feature_id[model$de$contrast == "BasalvsLP"][1:100]
  ordered <- rownames(model$voom$E) %in% ranked
  matrix <- model$voom$E[ordered, , drop = FALSE]
  symbols <- annotation$symbol[match(rownames(matrix), annotation$feature_id)]
  symbols[is.na(symbols) | symbols == ""] <- rownames(matrix)[is.na(symbols) | symbols == ""]
  grDevices::png("figure-7.png", width = 1500, height = 1600, res = 150)
  heatmap <- tryCatch(gplots::heatmap.2(
    matrix, scale = "row", labRow = symbols, labCol = metadata$group, trace = "none",
    density.info = "none", col = gplots::colorpanel(1000L, "blue", "white", "red"),
    margins = c(8, 9), lhei = c(2, 10), dendrogram = "column", cexRow = .54,
    main = "7 - Basal vs LP (top 100 TREAT genes)"
  ), finally = grDevices::dev.off())
  z <- t(scale(t(matrix)))
  save_table(data.frame(feature_id = rownames(matrix)[heatmap$rowInd],
                        symbol = symbols[heatmap$rowInd], z[heatmap$rowInd, heatmap$colInd]),
             "heatmap-zscores.csv")
  unname(as.character(metadata$group[heatmap$colInd]))
}
law_camera <- function(model) {
  # The import route verifies the exact WEHI file hash. No source code is loaded.
  source <- new.env(parent = emptyenv())
  if (!identical(load("paper_gene_sets.rdata", envir = source), "Mm.c2") ||
      !is.list(source$Mm.c2) || length(source$Mm.c2) > 10000L ||
      anyDuplicated(names(source$Mm.c2)) ||
      !all(vapply(source$Mm.c2, is.atomic, logical(1L)))) {
    fail("RESEARCH_PAPER_GENE_SETS_INVALID")
  }
  sets <- limma::ids2indices(source$Mm.c2, rownames(model$voom$E))
  contrasts <- colnames(model$contrasts)
  tests <- lapply(seq_along(contrasts), function(i) {
    tested <- limma::camera(model$voom, sets, model$design, contrast = model$contrasts[, i],
                            inter.gene.cor = .01)
    data.frame(contrast = contrasts[i], gene_set = rownames(tested), tested)
  })
  table <- do.call(rbind, tests)
  save_table(table, "camera.csv")
  up <- "LIM_MAMMARY_LUMINAL_MATURE_UP"
  down <- "LIM_MAMMARY_LUMINAL_MATURE_DN"
  statistic <- model$ebayes$t[, 3L]
  plot_file("figure-8.png", function() limma::barcodeplot(
    statistic, index = sets[[up]], index2 = sets[[down]], main = "8 - LP vs ML"))
  ordinal <- order(statistic, decreasing = TRUE)
  save_table(data.frame(feature_id = names(statistic)[ordinal], statistic = statistic[ordinal],
                        mature_up = ordinal %in% sets[[up]], mature_down = ordinal %in% sets[[down]]),
             "barcode-statistics.csv")
  list(top_sets = vapply(tests, function(test) test$gene_set[1L], character(1L)),
       top_pvalues = vapply(tests, function(test) test$PValue[1L], numeric(1L)),
       test_sizes = c(length(sets[[up]]), length(sets[[down]])),
       directions = tests[[3L]]$Direction[match(c(up, down), tests[[3L]]$gene_set)],
       barcode_range = unname(range(statistic)))
}
run_paper_law <- function() {
  versions <- setNames(lapply(c("edgeR", "limma", "gplots", "RColorBrewer"), package),
                      c("edgeR", "limma", "gplots", "RColorBrewer"))
  input <- count_inputs("group")
  progress_step("qc")
  metadata <- input$metadata
  metadata$group <- factor(metadata$group, levels = c("Basal", "LP", "ML"))
  metadata$lane <- factor(metadata$lane, levels = c("L004", "L006", "L008"))
  if (ncol(input$counts) != 9L || nrow(input$counts) != 27179L ||
      anyNA(metadata$group) || anyNA(metadata$lane)) fail("RESEARCH_PAPER_INPUT_INVALID")
  annotation <- table_file("paper_annotations.tsv")
  if (!all(c("feature_id", "symbol", "chromosome") %in% names(annotation)) ||
      anyDuplicated(annotation$feature_id)) fail("RESEARCH_PAPER_INPUT_INVALID")

  progress_step("figure1")
  dge <- edgeR::DGEList(input$counts)
  library_sizes <- unname(dge$samples$lib.size)
  raw <- edgeR::cpm(dge, log = TRUE, prior.count = .25)
  keep <- rowSums(edgeR::cpm(dge) > 1) >= 3L
  clean <- dge[keep, , keep.lib.sizes = FALSE]
  filtered <- edgeR::cpm(clean, log = TRUE, prior.count = .25)
  colors <- RColorBrewer::brewer.pal(9L, "Paired")
  raw_density <- law_distribution(raw, "figure-1a.png", "1A - Raw data", colors, "density")
  filtered_density <- law_distribution(filtered, "figure-1b.png", "1B - Filtered data", colors, "density")
  save_table(raw_density, "raw-density.csv")
  save_table(filtered_density, "filtered-density.csv")

  progress_step("figure2")
  altered <- clean
  altered$counts[, 1L] <- ceiling(altered$counts[, 1L] * .05)
  altered$counts[, 2L] <- altered$counts[, 2L] * 5
  before <- law_distribution(edgeR::cpm(altered, log = TRUE, prior.count = .25),
                            "figure-2a.png", "2A - Before TMM", colors, "box")
  altered <- edgeR::normLibSizes(altered, method = "TMM")
  after <- law_distribution(edgeR::cpm(altered, log = TRUE, prior.count = .25),
                           "figure-2b.png", "2B - After TMM", colors, "box")
  save_table(data.frame(stage = rep(c("before", "after"), each = 9L), rbind(before, after)),
             "normalization-boxplots.csv")

  progress_step("figure3")
  dge_tmm <- edgeR::normLibSizes(clean, method = "TMM")
  save_table(data.frame(metadata, raw_library_size = library_sizes,
                        filtered_library_size = dge_tmm$samples$lib.size,
                        tmm = dge_tmm$samples$norm.factors,
                        example_tmm = altered$samples$norm.factors), "samples.csv")
  static_mds <- law_mds(edgeR::cpm(dge_tmm, log = TRUE, prior.count = .25), metadata, TRUE)
  # The PDF and the separately hosted Glimma data use different prior counts.
  mds <- law_mds(edgeR::cpm(dge_tmm, log = TRUE, prior.count = 2), metadata, FALSE)
  model <- law_fit(dge_tmm, metadata, annotation)
  progress_step("figure6")
  md <- law_md(model, dge_tmm, metadata)
  progress_step("figure7")
  heatmap_groups <- law_heatmap(model, metadata, annotation)
  progress_step("figure8")
  camera <- law_camera(model)
  progress_step("export")
  jsonlite::write_json(list(
    mds = mds, mds_static = static_mds$scores,
    md = list(rows = md$rows, expression = md$expression, raw_counts = md$raw_counts,
              samples = metadata)
  ), "paper-view-data.json", auto_unbox = TRUE, digits = 10, na = "null")
  save_table(annotation, "historical-annotations.csv")
  list(
    method = "Law et al. v2: RNAseq123 at deposited gene counts",
    samples = ncol(input$counts), input_genes = nrow(input$counts),
    all_zero_genes = sum(rowSums(input$counts) == 0), retained_genes = sum(keep),
    annotation_rows_before_dedup = sum(as.integer(annotation$mappings)),
    multi_chromosome_genes = sum(as.integer(annotation$mappings) > 1L),
    library_sizes = library_sizes, tmm = dge_tmm$samples$norm.factors,
    example_tmm = altered$samples$norm.factors,
    raw_peak_x = raw_density$log_cpm[which.max(raw_density$density)],
    filtered_peak_x = filtered_density$log_cpm[which.max(filtered_density$density)],
    pre_tmm_range = diff(range(apply(edgeR::cpm(clean, log = TRUE, prior.count = .25),
                                    2L, stats::median))),
    example_before_range = diff(range(before[["50%"]])),
    example_after_range = diff(range(after[["50%"]])),
    mds_group_margin = static_mds$group_margin, mds_lane_margin = static_mds$lane_margin,
    voom_weights_xkr4 = unname(model$voom$weights[1L, ]),
    residual_trend_sd = stats::sd(stats::lowess(model$ebayes$Amean, log2(model$ebayes$sigma))$y),
    ebayes_counts = model$ebayes_n, treat_counts = model$treat_n, venn = model$overlap,
    clu = c(md$selected$AveExpr[1L], md$selected$logFC[1L], md$selected$FDR[1L]),
    clu_sample_log_cpm = md$clu, figure_6_symbols = md$selected$symbol,
    heatmap_groups = heatmap_groups, camera_top_sets = camera$top_sets,
    camera_top_pvalues = camera$top_pvalues,
    barcode_set_sizes = camera$test_sizes, barcode_directions = camera$directions,
    barcode_range = camera$barcode_range, software = versions
  )
}
