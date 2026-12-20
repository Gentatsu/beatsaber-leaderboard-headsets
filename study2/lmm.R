#!/usr/bin/env Rscript
# Study 1's mixed model and sandwich SE on simulated files. `Rscript lmm.R analysis.R STUDY1_OUT DIR all|best ...`
a <- commandArgs(TRUE)
src <- readLines(a[1])
commandArgs <- function(...) a[2]
eval(parse(text = src[seq_len(grep("^# -+ primary -+", src)[1] - 1)]), globalenv())
GROUPS <- "s"
for (kind in a[-(1:3)]) for (f in list.files(a[3], sprintf("^%s\\.", kind), full.names = TRUE)) {
  d <- fread(f)
  d[, `:=`(pid = factor(pid), month = factor(month), g = "s", k = pmax(-7, pmin(7, k)))]
  m <- try(run_mm(d, REF_MAIN, POST, "acc", "m")$sm$theta, silent = TRUE)
  p <- try({ q <- run_mm(d, -3, POST, "acc", "p"); pretrend(q$fit, q$V, d, "p", "acc") }, silent = TRUE)
  if (!inherits(m, "try-error") && !inherits(p, "try-error"))
    cat(sprintf("RES,%s,%s,%d,%.4f,%.4f,%.4f,%.4f\n", basename(a[3]), kind, m$players, m$est, m$se, p$p, p$max_abs_lead))
}
