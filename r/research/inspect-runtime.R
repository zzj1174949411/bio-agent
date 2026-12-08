cat("R", as.character(getRversion()), sep = "\t")
cat("\n")
packages <- utils::installed.packages(noCache = TRUE)
packages <- packages[!duplicated(packages[, "Package"]), , drop = FALSE]
utils::write.table(packages[, c("Package", "Version"), drop = FALSE], sep = "\t",
                   row.names = FALSE, col.names = FALSE, quote = FALSE)
