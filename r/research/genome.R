# Read decompressed bytes in bounded blocks, including when the payload is BGZF.
scan_vcf <- function(handle_line) {
  connection <- open_maybe_gzip("variants.vcf", "rb")
  on.exit(close(connection))
  pending <- ""
  total <- 0
  repeat {
    bytes <- readBin(connection, "raw", n = 65536L)
    if (!length(bytes)) break
    total <- total + length(bytes)
    if (total > 128 * 1024^2) fail("RESEARCH_VCF_LIMIT")
    if (any(bytes == as.raw(0L))) fail("RESEARCH_VCF_INVALID")
    block <- paste0(pending, rawToChar(bytes))
    # A terminal newline is meaningful; keep its empty tail when splitting.
    parts <- strsplit(paste0(block, "x"), "\n", fixed = TRUE, useBytes = TRUE)[[1L]]
    pending <- substr(parts[length(parts)], 1L, nchar(parts[length(parts)], type = "bytes") - 1L)
    if (nchar(pending, type = "bytes") > 1024^2) fail("RESEARCH_VCF_LIMIT")
    for (line in head(parts, -1L)) handle_line(sub("\r$", "", line, useBytes = TRUE))
  }
  if (nzchar(pending)) handle_line(sub("\r$", "", pending, useBytes = TRUE))
}
tally_vcf <- function(tally, key, maximum) {
  count <- tally[[key]]
  if (is.null(count) && length(tally) >= maximum) fail("RESEARCH_VCF_LIMIT")
  tally[[key]] <- if (is.null(count)) 1L else count + 1L
}
vcf_count_table <- function(tally, name) {
  keys <- sort(ls(tally, all.names = TRUE), method = "radix")
  totals <- unlist(mget(keys, envir = tally), use.names = FALSE)
  stats::setNames(data.frame(keys, records = as.integer(totals)), c(name, "records"))
}
vcf_genotypes <- function(fields, gt_index, max_allele) {
  genotypes <- vapply(strsplit(fields, ":", fixed = TRUE), function(tokens) {
    if (length(tokens) < gt_index) "." else tokens[[gt_index]]
  }, character(1L))
  if (any(!grepl("^(\\.|[0-9]+)([/|](\\.|[0-9]+))*$", genotypes))) {
    fail("RESEARCH_VCF_INVALID")
  }
  alleles <- strsplit(genotypes, "[/|]")
  numeric_alleles <- suppressWarnings(as.numeric(unlist(alleles, use.names = FALSE)))
  if (any(numeric_alleles > max_allele, na.rm = TRUE)) fail("RESEARCH_VCF_INVALID")
  vapply(alleles, function(allele) any(allele == "."), logical(1L))
}
run_genome <- function(plan) {
  progress_step("qc")
  types <- new.env(hash = TRUE, parent = emptyenv())
  contigs <- new.env(hash = TRUE, parent = emptyenv())
  filters <- new.env(hash = TRUE, parent = emptyenv())
  samples <- character()
  missing <- integer()
  seen_format <- FALSE
  seen_header <- FALSE
  input <- retained <- transitions <- transversions <- gt_sites <- 0L
  handle_line <- function(line) {
    if (nchar(line, type = "bytes") > 1024^2) fail("RESEARCH_VCF_LIMIT")
    if (!seen_format) {
      if (!grepl("^##fileformat=VCFv4\\.[0-9]+$", line)) fail("RESEARCH_VCF_INVALID")
      seen_format <<- TRUE
      return(invisible(NULL))
    }
    if (!seen_header && startsWith(line, "##")) return(invisible(NULL))
    fields <- strsplit(line, "\t", fixed = TRUE, useBytes = TRUE)[[1L]]
    if (!seen_header) {
      vcf_names <- c("#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO")
      if (length(fields) < 8L || !identical(fields[1:8], vcf_names) ||
          length(fields) == 9L || (length(fields) > 9L && fields[9L] != "FORMAT")) {
        fail("RESEARCH_VCF_INVALID")
      }
      if (length(fields) > 5009L) fail("RESEARCH_VCF_LIMIT")
      if (length(fields) > 9L) samples <<- fields[-seq_len(9L)]
      if (any(!nzchar(samples)) || anyDuplicated(samples)) fail("RESEARCH_VCF_INVALID")
      missing <<- integer(length(samples))
      seen_header <<- TRUE
      return(invisible(NULL))
    }
    expected <- if (length(samples)) 9L + length(samples) else 8L
    if (length(fields) != expected || any(!nzchar(fields)) || startsWith(line, "#") ||
        !grepl("^[1-9][0-9]*$", fields[2L]) || !grepl("^[ACGTNacgtn]+$", fields[4L])) {
      fail("RESEARCH_VCF_INVALID")
    }
    input <<- input + 1L
    if (input > 1000000L || as.double(input) * length(samples) > 10000000) {
      fail("RESEARCH_VCF_LIMIT")
    }
    filter <- fields[7L]
    tally_vcf(filters, filter, 1024L)
    if (plan$pass_only && filter != "PASS") return(invisible(NULL))
    retained <<- retained + 1L
    tally_vcf(contigs, fields[1L], 10000L)
    ref <- toupper(fields[4L])
    alt <- strsplit(toupper(fields[5L]), ",", fixed = TRUE)[[1L]]
    if (!length(alt) || any(!nzchar(alt)) || endsWith(fields[5L], ",")) {
      fail("RESEARCH_VCF_INVALID")
    }
    type <- if (length(alt) > 1L) "multiallelic" else if (alt == ".") {
      "no_alt"
    } else if (!grepl("^[ACGTN]+$", alt)) {
      "symbolic_or_breakend"
    } else if (grepl("^[ACGT]$", ref) && grepl("^[ACGT]$", alt) && ref != alt) {
      if (paste0(ref, alt) %in% c("AG", "GA", "CT", "TC")) transitions <<- transitions + 1L else
        transversions <<- transversions + 1L
      "SNV"
    } else if (nchar(ref) != nchar(alt)) "indel" else if (nchar(ref) > 1L && ref != alt) {
      "MNV"
    } else "other"
    tally_vcf(types, type, 10L)
    if (length(samples)) {
      keys <- strsplit(fields[9L], ":", fixed = TRUE)[[1L]]
      gt <- match("GT", keys)
      if (!is.na(gt)) {
        gt_sites <<- gt_sites + 1L
        missing <<- missing + vcf_genotypes(fields[-seq_len(9L)], gt,
                                             if (identical(alt, ".")) 0L else length(alt))
      }
    }
    invisible(NULL)
  }
  scan_vcf(handle_line)
  if (input == 0L) fail("RESEARCH_VCF_INVALID")
  progress_step("export")
  variant_types <- vcf_count_table(types, "type")
  chromosomes <- vcf_count_table(contigs, "contig")
  filter_counts <- vcf_count_table(filters, "filter")
  save_table(variant_types, "variant_types.csv")
  save_table(chromosomes, "contigs.csv")
  save_table(filter_counts, "filters.csv")
  save_table(data.frame(sample_id = samples, gt_records = rep(gt_sites, length(samples)),
                        missing = missing, call_rate = if (gt_sites > 0L) {
                          (gt_sites - missing) / gt_sites
                        } else rep(NA_real_, length(samples))), "sample_qc.csv")
  plot_file("variants.png", function() {
    graphics::par(mfrow = c(1, 2), mar = c(9, 4, 3, 1))
    if (nrow(variant_types)) {
      graphics::barplot(variant_types$records, names.arg = variant_types$type, las = 2,
                        cex.names = 0.7, ylab = "Retained records", main = "Variant types")
    } else {
      graphics::plot.new()
      graphics::title("No retained records")
    }
    common <- head(filter_counts[order(-filter_counts$records), , drop = FALSE], 10L)
    graphics::barplot(common$records, names.arg = substr(common$filter, 1L, 26L),
                      las = 2, cex.names = 0.7, ylab = "Input records", main = "FILTER values")
  })
  list(method = "Descriptive QC of existing VCF calls", input_records = input,
       retained_records = retained, samples = length(samples), gt_records = gt_sites,
       pass_only = plan$pass_only, transitions = transitions, transversions = transversions,
       ti_tv = if (transversions == 0L) NA_real_ else transitions / transversions,
       qc_policy = paste(
         "FILTER uses all input records; remaining summaries use retained records.",
         "PASS-only excludes dot (filters not applied) and named failures.",
         "Ti/Tv uses biallelic A/C/G/T SNVs; multiallelic and symbolic calls are separate.",
         "Sample denominators include retained sites with FORMAT/GT;",
         "phased and unphased calls are counted, any missing allele makes the call missing.",
         "A sites-only VCF has no per-sample rows."
       ))
}
