#!/usr/bin/env Rscript
# Study 1's primary mixed model, unchanged, on one OUT_DIR. `Rscript validate.R analysis.R OUT_DIR`
a <- commandArgs(TRUE)
src <- readLines(a[1])
commandArgs <- function(...) a[2]
eval(parse(text = src[seq_len(grep("^# -+ primary -+", src)[1] - 1)]), globalenv())
dacc <- d_all[first == 1 & end == 1 & !is.na(acc)]
m <- run_mm(dacc, REF_MAIN, POST, "acc", "main")
p <- run_mm(dacc, -3, POST, "acc", "pre")
cat("rows", nrow(dacc), "players", uniqueN(dacc$pid), "\n")
print(m$sm$theta[group == H1])
print(pretrend(p$fit, p$V, dacc, "acc", "acc")[group == H1])
print(as.data.frame(VarCorr(m$fit)))
