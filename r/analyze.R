# Shipment delay summary.
# Usage: Rscript r/analyze.R .demo-output/shipments.csv

args <- commandArgs(trailingOnly = TRUE)
path <- if (length(args) >= 1) args[[1]] else ".demo-output/shipments.csv"
if (!file.exists(path)) {
  stop(paste("missing", path, "- run python -m ontology_pipeline_ops demo first"))
}

rows <- read.csv(path, stringsAsFactors = FALSE)
cat("shipments:", nrow(rows), "\n")
if ("hours_late" %in% names(rows)) {
  late <- as.numeric(rows$hours_late)
  cat("late count:", sum(late > 0, na.rm = TRUE), "\n")
  cat("mean hours late:", round(mean(late, na.rm = TRUE), 2), "\n")
}
if ("hub" %in% names(rows) && "hours_late" %in% names(rows)) {
  print(tapply(as.numeric(rows$hours_late), rows$hub, mean, na.rm = TRUE))
}
