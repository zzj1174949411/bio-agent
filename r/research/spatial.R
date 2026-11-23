read_positions <- function() {
  columns <- c("barcode", "in_tissue", "array_row", "array_col",
               "pxl_row_in_fullres", "pxl_col_in_fullres")
  lines <- readLines("positions.csv", n = 20002L, warn = FALSE)
  if (!length(lines) || length(lines) > 20001L) fail("RESEARCH_POSITIONS_INVALID")
  lines[1L] <- sub("^\ufeff", "", lines[1L])
  header <- grepl('^"?barcode"?,', lines[1L])
  positions <- utils::read.csv(text = lines, header = header, check.names = FALSE,
                               colClasses = "character", comment.char = "", row.names = NULL)
  if (!header && ncol(positions) == length(columns)) names(positions) <- columns
  if (!nrow(positions) || nrow(positions) > 20000L || anyDuplicated(names(positions)) ||
      !setequal(names(positions), columns)) fail("RESEARCH_POSITIONS_INVALID")
  for (column in columns[-1L]) {
    value <- suppressWarnings(as.numeric(positions[[column]]))
    if (any(!is.finite(value) | value < 0 | value != floor(value))) {
      fail("RESEARCH_POSITIONS_INVALID")
    }
    positions[[column]] <- value
  }
  if (anyNA(positions$barcode) || any(!nzchar(positions$barcode)) ||
      anyDuplicated(positions$barcode) || any(!positions$in_tissue %in% c(0, 1)) ||
      anyDuplicated(positions[c("array_row", "array_col")]) ||
      anyDuplicated(positions[c("pxl_row_in_fullres", "pxl_col_in_fullres")])) {
    fail("RESEARCH_POSITIONS_INVALID")
  }
  positions
}
spatial_plot <- function(spots, colors, title) {
  y <- spots$pxl_row_in_fullres
  graphics::plot(spots$pxl_col_in_fullres, y, ylim = rev(range(y)), asp = 1,
                 col = colors, pch = 16, cex = 0.7, main = title,
                 xlab = "Image column (px)", ylab = "Image row (px)")
}
spatial_gradient <- function(values, palette) {
  limits <- range(values)
  if (diff(limits) == 0) return(rep(palette[1L], length(values)))
  palette[1L + floor((length(palette) - 1L) * (values - limits[1L]) / diff(limits))]
}
spatial_gene <- function(plan, input, normalized, spots) {
  row <- which(input$ids == plan$gene)
  if (!length(row)) row <- which(input$symbols == plan$gene)
  if (length(row) != 1L) fail("RESEARCH_SPATIAL_GENE_INVALID")
  values <- as.numeric(normalized[row, ])
  coordinates <- as.matrix(spots[c("pxl_col_in_fullres", "pxl_row_in_fullres")])
  neighbors <- RANN::nn2(coordinates, k = 7L)$nn.idx[, -1L, drop = FALSE]
  n <- nrow(spots)
  weights <- Matrix::sparseMatrix(i = rep(seq_len(n), times = ncol(neighbors)),
                                 j = as.vector(neighbors), x = 1, dims = c(n, n))
  weights <- (weights + Matrix::t(weights)) > 0
  centered <- values - mean(values)
  ss <- sum(centered^2)
  statistic <- if (ss == 0) NA_real_ else
    n / sum(weights) * sum(centered * as.numeric(weights %*% centered)) / ss
  save_table(data.frame(barcode = spots$barcode, feature_id = input$ids[row],
                        symbol = input$symbols[row], log_normalized = values),
             "gene_expression.csv")
  palette <- grDevices::hcl.colors(64L, "Viridis")
  plot_file("spatial_gene.png", function() {
    spatial_plot(spots, spatial_gradient(values, palette), paste("Expression:", input$symbols[row]))
    labels <- format(signif(seq(min(values), max(values), length.out = 4), 3), trim = TRUE)
    graphics::legend("topright", legend = labels, col = palette[c(1L, 22L, 43L, 64L)],
                     pch = 16, title = "Log-normalized", bty = "n")
  })
  list(gene = plan$gene, gene_id = input$ids[row], morans_i = statistic,
       morans_i_method = paste(
         "Descriptive global Moran's I on retained spots.",
         "Binary symmetric union of 6 nearest image-pixel neighbors, no self-edges.",
         "Undefined for constant expression; no significance test."
       ))
}
run_spatial <- function(plan) {
  versions <- list(Matrix = package("Matrix"), irlba = package("irlba"))
  input <- read_mex()
  progress_step("qc")
  counts <- input$matrix
  positions <- read_positions()
  aligned <- match(colnames(counts), positions$barcode)
  if (anyNA(aligned)) fail("RESEARCH_POSITIONS_INVALID")
  spots <- positions[aligned, , drop = FALSE]
  spots$detected_genes <- Matrix::colSums(counts > 0)
  spots$total_counts <- Matrix::colSums(counts)
  spots$retained <- spots$in_tissue == 1 & spots$detected_genes >= plan$min_genes
  if (sum(spots$retained) < 30L) fail("RESEARCH_TOO_FEW_SPOTS")

  retained <- spots[spots$retained, , drop = FALSE]
  selected <- counts[, spots$retained, drop = FALSE]
  progress_step("normalize")
  normalized <- selected %*% Matrix::Diagonal(x = 10000 / retained$total_counts)
  normalized@x <- log1p(normalized@x)
  squares <- normalized
  squares@x <- squares@x^2
  variance <- Matrix::rowMeans(squares) - Matrix::rowMeans(normalized)^2
  variable <- which(variance > 1e-10)
  variable <- head(variable[order(-variance[variable], input$ids[variable])], 500L)
  if (length(variable) < 3L) fail("RESEARCH_NO_VARIATION")
  components <- min(10L, length(variable) - 1L, nrow(retained) - 1L)
  progress_step("pca")
  scores <- irlba::prcomp_irlba(
    Matrix::t(normalized[variable, , drop = FALSE]), n = components
  )$x
  groups <- min(as.integer(round(2 + 5 * plan$resolution)), nrow(unique(scores)))
  if (groups < 2L) fail("RESEARCH_NO_VARIATION")
  progress_step("cluster")
  domains <- stats::kmeans(scores, centers = groups, nstart = 10L, iter.max = 100L)$cluster
  spots$domain <- NA_integer_
  spots$domain[spots$retained] <- domains
  progress_step("export")
  save_table(spots, "spots.csv")
  save_table(data.frame(barcode = retained$barcode, scores), "pca.csv")

  palette <- grDevices::hcl.colors(groups, "Dark 3")
  plot_file("spatial_domains.png", function() {
    spatial_plot(retained, palette[domains], "Exploratory expression domains")
    graphics::legend("topright", legend = seq_len(groups), col = palette,
                     pch = 16, title = "Domain", bty = "n")
  })
  plot_file("spatial_qc.png", function() {
    graphics::par(mfrow = c(1, 2))
    spatial_plot(spots, c("grey70", "firebrick", "steelblue")[
      1L + spots$in_tissue + as.integer(spots$retained)], "Spot QC")
    graphics::legend("topright", legend = c("Off tissue", "Filtered", "Retained"),
                     col = c("grey70", "firebrick", "steelblue"), pch = 16, bty = "n")
    graphics::hist(spots$detected_genes[spots$in_tissue == 1], main = "In-tissue spots",
                   xlab = "Detected genes", col = "steelblue")
    graphics::abline(v = plan$min_genes, col = "firebrick", lwd = 2)
  })
  summary <- list(
    method = "Visium spot QC and exploratory expression domains", input_spots = nrow(spots),
    in_tissue_spots = sum(spots$in_tissue), retained_spots = nrow(retained), domains = groups,
    min_genes = plan$min_genes, pca_features = length(variable), pca_components = components,
    domain_method = paste(
      "One section; barcode join requires one position per matrix spot.",
      "In-tissue spots passing the detected genes threshold; log1p counts per 10,000.",
      "Centered PCA on up to 500 highest-variance genes, up to 10 PCs.",
      "K-means on expression PCs, without spatial constraints;",
      "k = round(2 + 5 * resolution), capped by the number of distinct PC score rows."
    ), software = versions
  )
  if (!is.null(plan$gene)) {
    progress_step("spatial_gene")
    summary$software$RANN <- package("RANN")
    summary <- c(summary, spatial_gene(plan, input, normalized, retained))
  }
  summary
}
